"""Decoupled multi-seed synthetic fault injector (calibration-only channel selection)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from aiot_engine.contracts.schemas import SiteCapabilityManifest

FAULT_TYPES_BASE = ("spike", "freeze", "nonlinear_drift")
FAULT_TYPES_TMR = ("spike", "freeze", "nonlinear_drift", "tmr_common_mode")
SEVERITIES = ("borderline", "clear")


@dataclass(frozen=True)
class InjectedEvent:
    seed: int
    fault_type: str
    severity: str
    channel: str
    start_idx: int
    end_idx: int
    start_ts: str
    end_ts: str
    expected_category: str = "sensor_fault"


def select_eligible_channels_from_cal(
    df: pd.DataFrame,
    manifest: SiteCapabilityManifest,
) -> list[str]:
    """Select injectable channels strictly using calibration period (t <= calibration_end)."""
    cal_end = pd.Timestamp(manifest.calibration_end_timestamp)
    cal_df = df.loc[df.index <= cal_end]
    eligible: list[str] = []
    for ch in manifest.channel_names:
        if ch not in cal_df.columns:
            continue
        s = cal_df[ch].dropna()
        if len(s) >= 72 and float(s.std()) > 1e-6:
            eligible.append(ch)
    return eligible


def inject_faults_for_seed(
    df: pd.DataFrame,
    manifest: SiteCapabilityManifest,
    seed: int,
    severity: str = "clear",
    events_per_seed: int = 4,
    min_gap_hours: int = 48,
) -> tuple[pd.DataFrame, list[InjectedEvent]]:
    """Inject independent sensor faults strictly inside the post-calibration test segment."""
    if severity not in SEVERITIES:
        raise ValueError(f"Unsupported severity: {severity}")

    rng = np.random.default_rng(seed)
    cal_end = pd.Timestamp(manifest.calibration_end_timestamp)
    cal_df = df.loc[df.index <= cal_end]
    test_positions = np.where(df.index > cal_end)[0]
    if len(test_positions) < 60:
        return df.copy(), []

    eligible = select_eligible_channels_from_cal(df, manifest)
    if not eligible:
        return df.copy(), []

    # Calibration-only robust std per channel for severity scaling
    ch_std: dict[str, float] = {}
    for ch in eligible:
        s = cal_df[ch].dropna()
        ch_std[ch] = max(float(s.std()), manifest.scale_floor)

    fault_pool = FAULT_TYPES_TMR if manifest.has_tmr and manifest.tmr_groups else FAULT_TYPES_BASE
    out_df = df.copy()
    injected: list[InjectedEvent] = []

    min_pos = int(test_positions[0]) + 4
    max_pos = int(test_positions[-1]) - 50
    if max_pos <= min_pos:
        return out_df, []

    chosen_starts: list[int] = []
    attempts = 0
    while len(chosen_starts) < events_per_seed and attempts < 200:
        attempts += 1
        cand = int(rng.integers(min_pos, max_pos))
        if all(abs(cand - prev) >= min_gap_hours for prev in chosen_starts):
            chosen_starts.append(cand)
    chosen_starts.sort()

    for idx_k, start_pos in enumerate(chosen_starts):
        ftype = fault_pool[idx_k % len(fault_pool)]
        ch = eligible[int(rng.integers(0, len(eligible)))]
        sigma = ch_std[ch]
        sign = 1.0 if rng.random() >= 0.5 else -1.0

        if ftype == "spike":
            mult = 5.0 if severity == "borderline" else 10.0
            end_pos = start_pos + 3
            col_i = out_df.columns.get_loc(ch)
            out_df.iloc[start_pos : end_pos + 1, col_i] += sign * mult * sigma
        elif ftype == "freeze":
            dur = 18 if severity == "borderline" else 36
            end_pos = min(start_pos + dur, len(out_df) - 1)
            col_i = out_df.columns.get_loc(ch)
            anchor = out_df.iloc[start_pos, col_i]
            if np.isnan(anchor):
                anchor = float(cal_df[ch].median())
            out_df.iloc[start_pos : end_pos + 1, col_i] = anchor
        elif ftype == "nonlinear_drift":
            dur = 48
            mult = 3.0 if severity == "borderline" else 6.0
            end_pos = min(start_pos + dur, len(out_df) - 1)
            span = end_pos - start_pos + 1
            ramp = ((np.arange(span, dtype=np.float64) / max(span - 1, 1)) ** 2) * mult * sigma
            col_i = out_df.columns.get_loc(ch)
            out_df.iloc[start_pos : end_pos + 1, col_i] += sign * ramp
        elif ftype == "tmr_common_mode":
            # Inject opposite-sign simultaneous interference on 2 probes in first TMR group
            grp_name = next(iter(manifest.tmr_groups.keys()))
            members = manifest.tmr_groups[grp_name]
            mult = 4.0 if severity == "borderline" else 8.0
            end_pos = min(start_pos + 6, len(out_df) - 1)
            s_m = ch_std.get(members[0], 0.1)
            out_df.iloc[start_pos : end_pos + 1, out_df.columns.get_loc(members[1])] += mult * s_m
            out_df.iloc[start_pos : end_pos + 1, out_df.columns.get_loc(members[2])] -= mult * s_m
            ch = f"TMR:{grp_name}"
        else:
            continue

        injected.append(
            InjectedEvent(
                seed=seed,
                fault_type=ftype,
                severity=severity,
                channel=ch,
                start_idx=start_pos,
                end_idx=end_pos,
                start_ts=out_df.index[start_pos].isoformat(),
                end_ts=out_df.index[end_pos].isoformat(),
            )
        )

    return out_df, injected
