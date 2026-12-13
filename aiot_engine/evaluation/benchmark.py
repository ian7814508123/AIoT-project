"""Fair baseline & decoupled multi-seed benchmark runner calling production engines directly."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from aiot_engine.causal_features.pipeline import compute_causal_features
from aiot_engine.contracts.schemas import (
    DecisionRecord,
    SafetyRoute,
    SiteCapabilityManifest,
)
from aiot_engine.decision.router import DecisionRouter
from aiot_engine.diagnosis.engine import DiagnosisEngine, _count_hysteresis_cooldown_events
from aiot_engine.evaluation.injector import SEVERITIES, InjectedEvent, inject_faults_for_seed
from aiot_engine.trust.engine import run_trust_stage


def _t_ci_95(values: list[float]) -> dict[str, float]:
    arr = np.asarray([v for v in values if not np.isnan(v)], dtype=np.float64)
    if len(arr) == 0:
        return {"mean": float("nan"), "ci95_low": float("nan"), "ci95_high": float("nan"), "n": 0}
    mean = float(np.mean(arr))
    if len(arr) == 1:
        return {"mean": round(mean, 4), "ci95_low": round(mean, 4), "ci95_high": round(mean, 4), "n": 1}
    se = float(np.std(arr, ddof=1) / math.sqrt(len(arr)))
    t_crit = float(stats.t.ppf(0.975, df=len(arr) - 1))
    return {
        "mean": round(mean, 4),
        "ci95_low": round(mean - t_crit * se, 4),
        "ci95_high": round(mean + t_crit * se, 4),
        "n": int(len(arr)),
    }


class CausalSeasonalRolling3SigmaBaseline:
    """Fair baseline sharing the EXACT same causal preprocessing & weekly alarm budget."""

    def __init__(self, manifest: SiteCapabilityManifest, persist_hours: int = 3) -> None:
        self.manifest = manifest
        self.persist_hours = persist_hours
        self.threshold: float = 3.0

    def _compute_z_matrix(self, df: pd.DataFrame, features_df: pd.DataFrame) -> tuple[list[str], np.ndarray]:
        channels = [c for c in self.manifest.channel_names if c in df.columns]
        mats = []
        for ch in channels:
            r = features_df[f"{ch}__residual"].to_numpy(dtype=np.float64)
            s = features_df[f"{ch}__scale"].to_numpy(dtype=np.float64)
            w = features_df[f"{ch}__warming_up"].to_numpy(dtype=bool)
            with np.errstate(divide="ignore", invalid="ignore"):
                z = np.abs(r) / s
            z = np.where((~w) & np.isfinite(z), z, np.nan)
            mats.append(z)
        return channels, np.column_stack(mats) if mats else np.empty((len(df), 0))

    def fit_calibration(self, df: pd.DataFrame, features_df: pd.DataFrame) -> float:
        cal_end = pd.Timestamp(self.manifest.calibration_end_timestamp)
        cal_mask = df.index <= cal_end
        cal_df = df.loc[cal_mask]
        cal_feats = features_df.loc[cal_mask]
        _, z_arr = self._compute_z_matrix(cal_df, cal_feats)

        effective_days = max(1.0, len(cal_df) / 24.0)
        max_events = max(1, int(math.floor(self.manifest.alarm_budget_per_week * (effective_days / 7.0))))

        lo, hi = 2.0, 15.0
        best = hi
        for _ in range(18):
            mid = 0.5 * (lo + hi)
            cnt = _count_hysteresis_cooldown_events(
                z_arr, theta=mid, cooldown_hours=self.manifest.cooldown_hours
            )
            if cnt <= max_events:
                best = mid
                hi = mid
            else:
                lo = mid
        self.threshold = round(best, 4)
        return self.threshold

    def detect_events(self, df: pd.DataFrame, features_df: pd.DataFrame) -> list[tuple[pd.Timestamp, str]]:
        channels, z_arr = self._compute_z_matrix(df, features_df)
        detected: list[tuple[pd.Timestamp, str]] = []
        cooldown = self.manifest.cooldown_hours
        for j, ch in enumerate(channels):
            run = 0
            last_emit = -10**9
            for i in range(len(df)):
                z = z_arr[i, j]
                if not np.isnan(z) and z >= self.threshold:
                    run += 1
                else:
                    run = 0
                if run >= self.persist_hours and (i - last_emit) >= cooldown:
                    detected.append((df.index[i], ch))
                    last_emit = i
        return detected


def _score_detections(
    injected: list[InjectedEvent],
    detections: list[tuple[pd.Timestamp, str, bool]],  # (ts, device, is_isolated_sensor_fault)
    test_start_ts: pd.Timestamp,
    test_days: float,
) -> dict[str, float]:
    """Score Event Recall, Mean Detection Delay (h), Sensor Fault Isolation Rate, and FP/week."""
    matched_det_idxs: set[int] = set()
    recalled = 0
    isolated_ok = 0
    delays: list[float] = []

    for ev in injected:
        ev_start = pd.Timestamp(ev.start_ts)
        win_lo = ev_start - pd.Timedelta(hours=2)
        win_hi = pd.Timestamp(ev.end_ts) + pd.Timedelta(hours=24)

        best_match: tuple[float, int, bool] | None = None
        for idx, (d_ts, d_dev, is_iso) in enumerate(detections):
            if d_ts < win_lo or d_ts > win_hi:
                continue
            # Match channel name or TMR group
            if d_dev == ev.channel or ev.channel in d_dev or d_dev in ev.channel:
                delay_h = max(0.0, (d_ts - ev_start).total_seconds() / 3600.0)
                if best_match is None or delay_h < best_match[0]:
                    best_match = (delay_h, idx, is_iso)

        if best_match is not None:
            recalled += 1
            delays.append(best_match[0])
            matched_det_idxs.add(best_match[1])
            if best_match[2]:
                isolated_ok += 1

    # False positives: detections in test segment not matched to any injected event
    test_fp = sum(
        1
        for idx, (d_ts, _, _) in enumerate(detections)
        if d_ts > test_start_ts and idx not in matched_det_idxs
    )
    weeks = max(test_days / 7.0, 1e-6)
    recall = recalled / len(injected) if injected else float("nan")
    isolation_rate = isolated_ok / recalled if recalled > 0 else 0.0
    mean_delay = float(np.mean(delays)) if delays else float("nan")

    return {
        "event_recall": recall,
        "mean_detection_delay_h": mean_delay,
        "sensor_fault_isolation_rate": isolation_rate,
        "realized_fp_per_week": test_fp / weeks,
    }


def run_benchmark(
    df: pd.DataFrame,
    manifest: SiteCapabilityManifest,
    seeds: list[int] | None = None,
    severities: tuple[str, ...] = SEVERITIES,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Run decoupled multi-seed benchmark comparing production engine vs. fair baseline."""
    seed_list = seeds if seeds is not None else list(range(20))
    cal_end = pd.Timestamp(manifest.calibration_end_timestamp)
    test_df = df.loc[df.index > cal_end]
    test_days = max(1.0, len(test_df) / 24.0)

    # Fit both engines ONCE strictly on clean calibration period (t <= cal_end)
    base_feats = compute_causal_features(df, manifest)
    base_trust, _ = run_trust_stage(df, base_feats, manifest)

    prod_diag = DiagnosisEngine(manifest)
    prod_th = prod_diag.fit_calibration(df, base_trust)

    fair_base = CausalSeasonalRolling3SigmaBaseline(manifest, persist_hours=3)
    base_th = fair_base.fit_calibration(df, base_feats)

    results_by_sev: dict[str, Any] = {}
    for sev in severities:
        prod_runs: list[dict[str, float]] = []
        base_runs: list[dict[str, float]] = []

        for seed in seed_list:
            inj_df, injected = inject_faults_for_seed(df, manifest, seed=seed, severity=sev)
            if not injected:
                continue

            # Production engine (exact production classes, frozen calibration threshold)
            feats = compute_causal_features(inj_df, manifest)
            trust_df, stage_a_ev = run_trust_stage(inj_df, feats, manifest)
            stage_b_ev = prod_diag.diagnose(inj_df, trust_df)
            decisions: list[DecisionRecord] = DecisionRouter(manifest).route(stage_a_ev + stage_b_ev)

            prod_dets = [
                (
                    pd.Timestamp(d.timestamp),
                    d.device,
                    d.safety_route in (SafetyRoute.INFO_AUTO_DEGRADE, SafetyRoute.FALLBACK_SAFE),
                )
                for d in decisions
            ]
            prod_runs.append(_score_detections(injected, prod_dets, cal_end, test_days))

            # Fair baseline (cannot isolate sensor faults vs. process alerts -> is_isolated=False)
            b_events = fair_base.detect_events(inj_df, feats)
            base_dets = [(ts, ch, False) for ts, ch in b_events]
            base_runs.append(_score_detections(injected, base_dets, cal_end, test_days))

        def _agg(runs: list[dict[str, float]]) -> dict[str, Any]:
            return {
                metric: _t_ci_95([r[metric] for r in runs])
                for metric in (
                    "event_recall",
                    "mean_detection_delay_h",
                    "sensor_fault_isolation_rate",
                    "realized_fp_per_week",
                )
            }

        results_by_sev[sev] = {
            "production_engine": _agg(prod_runs),
            "fair_rolling_3sigma_baseline": _agg(base_runs),
        }

    summary: dict[str, Any] = {
        "site_id": manifest.site_id,
        "calibration_end_timestamp": manifest.calibration_end_timestamp,
        "alarm_budget_per_week": manifest.alarm_budget_per_week,
        "production_threshold_z": prod_th,
        "baseline_threshold_z": base_th,
        "seeds": seed_list,
        "test_days": round(test_days, 2),
        "results": results_by_sev,
    }

    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "eval_summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (output_dir / "eval_report.md").write_text(_format_eval_markdown(summary), encoding="utf-8")

    return summary


def _format_eval_markdown(summary: dict[str, Any]) -> str:
    lines = [
        f"# Evaluation Report — `{summary['site_id']}`",
        "",
        f"- **Calibration End:** `{summary['calibration_end_timestamp']}`",
        f"- **Alarm Budget:** `{summary['alarm_budget_per_week']} / week`",
        f"- **Production Threshold (z):** `{summary['production_threshold_z']}` | **Fair Baseline Threshold (z):** `{summary['baseline_threshold_z']}`",
        f"- **Seeds:** `{len(summary['seeds'])}` (`{summary['seeds'][0]}..{summary['seeds'][-1]}`) | **Test Span:** `{summary['test_days']} days`",
        "",
        "| Severity | Engine | Event Recall (95% CI) | Mean Delay h (95% CI) | Sensor Fault Isolation Rate | Realized FP/week |",
        "| :--- | :--- | :---: | :---: | :---: | :---: |",
    ]
    for sev, block in summary["results"].items():
        for name, label in (
            ("production_engine", "Production Engine"),
            ("fair_rolling_3sigma_baseline", "Fair 3σ Baseline"),
        ):
            m = block[name]
            rec = m["event_recall"]
            dly = m["mean_detection_delay_h"]
            iso = m["sensor_fault_isolation_rate"]
            fp = m["realized_fp_per_week"]
            lines.append(
                f"| `{sev}` | {label} | {rec['mean']:.3f} [{rec['ci95_low']:.3f}, {rec['ci95_high']:.3f}] "
                f"| {dly['mean']:.2f} [{dly['ci95_low']:.2f}, {dly['ci95_high']:.2f}] "
                f"| {iso['mean']:.3f} | {fp['mean']:.2f} |"
            )
    lines.append("")
    return "\n".join(lines)
