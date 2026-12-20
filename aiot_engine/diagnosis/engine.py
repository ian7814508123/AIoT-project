"""Stage B: Causal residual diagnosis, explicit calibration, and domain function dispatch."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from aiot_engine.contracts.schemas import (
    ConfidenceTier,
    DiagnosisEvent,
    EventType,
    EvidenceSnapshot,
    PhysicsConfig,
    SiteCapabilityManifest,
    SourceMode,
    TrustState,
)


def benson_krause_do_sat_mg_l(temp_c: float, pressure_atm: float = 1.0) -> float:
    """Freshwater (0 ppt) Benson-Krause dissolved oxygen saturation concentration (mg/L)."""
    tk = temp_c + 273.15
    ln_c = (
        -139.34411
        + 1.575701e5 / tk
        - 6.642308e7 / (tk**2)
        + 1.243800e10 / (tk**3)
        - 8.621949e11 / (tk**4)
    )
    return math.exp(ln_c) * pressure_atm


def _count_hysteresis_cooldown_events(
    z_matrix: np.ndarray,
    theta: float,
    cooldown_hours: int,
    hysteresis_ratio: float = 0.7,
) -> int:
    """Count site-wide alarm events under dual-threshold hysteresis + cooldown merging."""
    n_rows, n_cols = z_matrix.shape
    low_th = theta * hysteresis_ratio
    total_events = 0
    for j in range(n_cols):
        active = False
        last_emit = -10**9
        for i in range(n_rows):
            z = z_matrix[i, j]
            if np.isnan(z):
                active = False
                continue
            if not active and z >= theta:
                active = True
                if i - last_emit >= cooldown_hours:
                    total_events += 1
                    last_emit = i
            elif active and z < low_th:
                active = False
    return total_events


class DiagnosisEngine:
    """Stage B engine: strictly causal residual diagnosis + physics/peer function dispatch."""

    def __init__(self, manifest: SiteCapabilityManifest) -> None:
        self.manifest = manifest
        self.threshold: float = 4.5
        self.used_fallback_threshold: bool = True
        self.calibration_saturated: bool = False
        self.effective_confidence_tier: ConfidenceTier = manifest.max_confidence_tier
        self._calibrated: bool = False

    def _tmr_secondary_channels(self) -> set[str]:
        """Return redundant secondary probe names in 3-probe TMR groups."""
        secondary: set[str] = set()
        if self.manifest.has_tmr:
            for members in self.manifest.tmr_groups.values():
                if len(members) == 3:
                    secondary.update(members[1:])
        return secondary

    def _build_trusted_z_matrix(
        self,
        df: pd.DataFrame,
        trust_df: pd.DataFrame,
    ) -> tuple[list[str], np.ndarray, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Pivot trust_df into aligned (n_time x n_channels) arrays for fast vectorized diagnosis."""
        channels = [c for c in self.manifest.channel_names if c in df.columns]
        ts_idx = [ts.isoformat() for ts in df.index]

        piv_state = trust_df.pivot(index="timestamp", columns="channel", values="trust_state").reindex(
            index=ts_idx, columns=channels
        )
        piv_mode = trust_df.pivot(index="timestamp", columns="channel", values="source_mode").reindex(
            index=ts_idx, columns=channels
        )
        piv_resid = trust_df.pivot(index="timestamp", columns="channel", values="residual").reindex(
            index=ts_idx, columns=channels
        )
        piv_scale = trust_df.pivot(index="timestamp", columns="channel", values="scale").reindex(
            index=ts_idx, columns=channels
        )

        allowed = piv_state.isin([TrustState.TRUSTED.value, TrustState.DEGRADED.value]).to_numpy()
        resid_arr = piv_resid.to_numpy(dtype=np.float64)
        scale_arr = piv_scale.to_numpy(dtype=np.float64)
        with np.errstate(divide="ignore", invalid="ignore"):
            z_arr = np.abs(resid_arr) / scale_arr
        z_arr = np.where(allowed & np.isfinite(z_arr), z_arr, np.nan)
        return channels, z_arr, piv_state, piv_mode, piv_resid, piv_scale

    def fit_calibration(self, df: pd.DataFrame, trust_df: pd.DataFrame) -> float:
        """Calibrate residual z-threshold strictly on timestamp <= calibration_end_timestamp."""
        cal_end = pd.Timestamp(self.manifest.calibration_end_timestamp)
        cal_mask = df.index <= cal_end
        cal_df = df.loc[cal_mask]
        cal_ts = set(ts.isoformat() for ts in cal_df.index)
        cal_trust = trust_df.loc[trust_df["timestamp"].isin(cal_ts)]

        channels, z_arr, piv_state, _, _, _ = self._build_trusted_z_matrix(cal_df, cal_trust)
        tmr_secondary = self._tmr_secondary_channels()
        keep_idxs = [j for j, ch in enumerate(channels) if ch not in tmr_secondary]
        z_arr_cal = z_arr[:, keep_idxs] if keep_idxs else np.empty((len(cal_df), 0))

        non_warm_hours = int(
            np.sum(np.any(piv_state.to_numpy() != TrustState.WARMING_UP.value, axis=1))
        )
        effective_days = non_warm_hours / 24.0

        if effective_days < float(self.manifest.min_calibration_days):
            self.threshold = 4.5
            self.used_fallback_threshold = True
            self.calibration_saturated = False
            self.effective_confidence_tier = ConfidenceTier.LOW_RELATIVE
            self._calibrated = True
            return self.threshold

        weeks = effective_days / 7.0
        max_events = max(1, int(math.floor(self.manifest.alarm_budget_per_week * weeks)))

        # 1D binary search for smallest threshold satisfying weekly alarm budget
        lo, hi = 2.0, 15.0
        best = hi
        for _ in range(18):
            mid = 0.5 * (lo + hi)
            cnt = _count_hysteresis_cooldown_events(
                z_arr_cal,
                theta=mid,
                cooldown_hours=self.manifest.cooldown_hours,
            )
            if cnt <= max_events:
                best = mid
                hi = mid
            else:
                lo = mid

        cnt_at_best = _count_hysteresis_cooldown_events(
            z_arr_cal,
            theta=best,
            cooldown_hours=self.manifest.cooldown_hours,
        )
        self.threshold = round(best, 4)
        self.used_fallback_threshold = False
        self.calibration_saturated = cnt_at_best > max_events
        self.effective_confidence_tier = self.manifest.max_confidence_tier
        self._calibrated = True
        return self.threshold

    def _run_physics_benson_krause(
        self,
        df: pd.DataFrame,
        piv_state: pd.DataFrame,
        cfg: PhysicsConfig,
    ) -> list[DiagnosisEvent]:
        events: list[DiagnosisEvent] = []
        if not all(c in df.columns for c in (cfg.do_channel, cfg.temp_channel, cfg.do_sat_channel)):
            return events

        ts_iso = [ts.isoformat() for ts in df.index]
        win_h = self.manifest.window_hours
        do_arr = df[cfg.do_channel].to_numpy(dtype=np.float64)
        temp_arr = df[cfg.temp_channel].to_numpy(dtype=np.float64)
        sat_arr = df[cfg.do_sat_channel].to_numpy(dtype=np.float64)

        ok_do = piv_state[cfg.do_channel].isin([TrustState.TRUSTED.value, TrustState.DEGRADED.value]).to_numpy()
        ok_t = piv_state[cfg.temp_channel].isin([TrustState.TRUSTED.value, TrustState.DEGRADED.value]).to_numpy()
        ok_s = piv_state[cfg.do_sat_channel].isin([TrustState.TRUSTED.value, TrustState.DEGRADED.value]).to_numpy()

        persist = 0
        for i in range(len(df)):
            if not (ok_do[i] and ok_t[i] and ok_s[i]):
                persist = 0
                continue
            if np.isnan(do_arr[i]) or np.isnan(temp_arr[i]) or np.isnan(sat_arr[i]):
                persist = 0
                continue
            if temp_arr[i] <= -5.0 or temp_arr[i] >= 50.0:
                persist = 0
                continue

            do_sat_theo = benson_krause_do_sat_mg_l(float(temp_arr[i]), cfg.pressure_atm)
            sat_pct_theo = 100.0 * float(do_arr[i]) / max(do_sat_theo, 1e-6)
            err_pct = abs(float(sat_arr[i]) - sat_pct_theo)
            if err_pct > cfg.rel_error_threshold_pct:
                persist += 1
            else:
                persist = 0

            if persist >= cfg.min_persist_hours:
                snap = EvidenceSnapshot(
                    timestamp=ts_iso[i],
                    window_start=ts_iso[max(0, i - win_h)],
                    window_end=ts_iso[max(0, i - 1)],
                    raw_readings={
                        cfg.do_channel: round(float(do_arr[i]), 4),
                        cfg.temp_channel: round(float(temp_arr[i]), 4),
                        cfg.do_sat_channel: round(float(sat_arr[i]), 4),
                    },
                    causal_baseline=round(sat_pct_theo, 4),
                    residual=round(float(sat_arr[i]) - sat_pct_theo, 4),
                    threshold_used=cfg.rel_error_threshold_pct,
                    corroboration_summary={
                        "physics_rule": cfg.rule_name,
                        "salinity_ppt_assumed": cfg.salinity_ppt,
                        "pressure_atm_assumed": cfg.pressure_atm,
                        "do_sat_theoretical_pct": round(sat_pct_theo, 2),
                        "abs_error_pct": round(err_pct, 2),
                        "persist_hours": persist,
                    },
                    policy_trace=["STAGE_B_PHYSICS_BENSON_KRAUSE_VIOLATION"],
                )
                events.append(
                    DiagnosisEvent(
                        timestamp=ts_iso[i],
                        site_id=self.manifest.site_id,
                        device=cfg.do_channel,
                        event_type=EventType.PHYSICS_VIOLATION,
                        source_mode=SourceMode.RAW,
                        confidence_tier=self.effective_confidence_tier,
                        summary=(
                            f"物理守恆違規（Benson-Krause）：實測 DO飽和度 {sat_arr[i]:.1f}% "
                            f"與理論值 {sat_pct_theo:.1f}% 偏差達 {err_pct:.1f}%（連續 {persist}h）"
                        ),
                        evidence_snapshot=snap,
                    )
                )
        return events

    def diagnose(
        self,
        df: pd.DataFrame,
        trust_df: pd.DataFrame,
        peer_dfs: dict[str, pd.DataFrame] | None = None,
    ) -> list[DiagnosisEvent]:
        """Run Stage B causal residual diagnosis + domain physics/peer dispatch."""
        if not self._calibrated:
            self.fit_calibration(df, trust_df)

        channels, z_arr, piv_state, piv_mode, piv_resid, piv_scale = self._build_trusted_z_matrix(
            df, trust_df
        )
        ts_iso = [ts.isoformat() for ts in df.index]
        win_h = self.manifest.window_hours

        piv_base = trust_df.pivot(index="timestamp", columns="channel", values="baseline").reindex(
            index=ts_iso, columns=channels
        )
        piv_raw = trust_df.pivot(index="timestamp", columns="channel", values="raw_value").reindex(
            index=ts_iso, columns=channels
        )

        # Group TMR channels so we diagnose per representative fused channel instead of triplicating
        tmr_secondary = self._tmr_secondary_channels()

        events: list[DiagnosisEvent] = []
        theta = self.threshold
        low_th = 0.7 * theta

        for j, ch in enumerate(channels):
            if ch in tmr_secondary:
                continue
            active = False
            for i in range(len(df)):
                z = z_arr[i, j]
                if np.isnan(z):
                    active = False
                    continue
                if not active and z >= theta:
                    active = True
                    mode_val = str(piv_mode.iloc[i, j])
                    src_mode = (
                        SourceMode(mode_val)
                        if mode_val in SourceMode._value2member_map_
                        else SourceMode.RAW
                    )
                    raw_v = piv_raw.iloc[i, j]
                    base_v = piv_base.iloc[i, j]
                    res_v = piv_resid.iloc[i, j]
                    scl_v = piv_scale.iloc[i, j]

                    corrob: dict[str, Any] = {
                        "z_score": round(float(z), 3),
                        "calibration_fallback": self.used_fallback_threshold,
                        "calibration_saturated": self.calibration_saturated,
                    }
                    # Optional spatial peer side-by-side comparison (audit only, no substitution)
                    if peer_dfs and self.manifest.spatial_peers:
                        peer_cmp: dict[str, Any] = {}
                        ts_key = df.index[i]
                        for sp in self.manifest.spatial_peers:
                            if ch in sp.channel_map and sp.peer_site_id in peer_dfs:
                                p_df = peer_dfs[sp.peer_site_id]
                                p_col = sp.channel_map[ch]
                                if ts_key in p_df.index and p_col in p_df.columns:
                                    pv = p_df.loc[ts_key, p_col]
                                    if pd.notna(pv):
                                        peer_cmp[sp.peer_site_id] = {
                                            "peer_channel": p_col,
                                            "peer_value": round(float(pv), 4),
                                            "diff": round(float(raw_v) - float(pv), 4),
                                        }
                        if peer_cmp:
                            corrob["spatial_peer_compare"] = peer_cmp

                    snap = EvidenceSnapshot(
                        timestamp=ts_iso[i],
                        window_start=ts_iso[max(0, i - win_h)],
                        window_end=ts_iso[max(0, i - 1)],
                        raw_readings={ch: None if pd.isna(raw_v) else round(float(raw_v), 4)},
                        causal_baseline=None if pd.isna(base_v) else round(float(base_v), 4),
                        residual=None if pd.isna(res_v) else round(float(res_v), 4),
                        scale_estimate=None if pd.isna(scl_v) else round(float(scl_v), 4),
                        threshold_used=theta,
                        corroboration_summary=corrob,
                        policy_trace=[
                            "STAGE_B_CAUSAL_RESIDUAL_ANOMALY",
                            f"CONFIDENCE_CAP_{self.effective_confidence_tier.value}",
                        ],
                    )
                    events.append(
                        DiagnosisEvent(
                            timestamp=ts_iso[i],
                            site_id=self.manifest.site_id,
                            device=ch,
                            event_type=EventType.RESIDUAL_ANOMALY,
                            source_mode=src_mode,
                            confidence_tier=self.effective_confidence_tier,
                            summary=(
                                f"通道 {ch} 因果殘差偏離達 {z:.2f}σ（門檻 {theta:.2f}σ），"
                                f"實測 {raw_v:.3f} vs 因果基準 {base_v:.3f}"
                            ),
                            evidence_snapshot=snap,
                        )
                    )
                elif active and z < low_th:
                    active = False

        if self.manifest.physics_config is not None:
            events.extend(self._run_physics_benson_krause(df, piv_state, self.manifest.physics_config))

        events.sort(key=lambda e: (e.timestamp, e.device, e.event_type.value))
        return events
