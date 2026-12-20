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


def _t_ci_95(values: list[float]) -> dict[str, float | int | None]:
    arr = np.asarray(
        [v for v in values if v is not None and not (isinstance(v, float) and math.isnan(v))],
        dtype=np.float64,
    )
    if len(arr) == 0:
        return {"mean": None, "ci95_low": None, "ci95_high": None, "n": 0}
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
        self.calibration_saturated: bool = False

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
        cnt_at_best = _count_hysteresis_cooldown_events(
            z_arr, theta=best, cooldown_hours=self.manifest.cooldown_hours
        )
        self.threshold = round(best, 4)
        self.calibration_saturated = cnt_at_best > max_events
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
    detections: list[tuple[pd.Timestamp, str, str]],  # (ts, device, route_category)
    test_start_ts: pd.Timestamp,
    test_days: float,
    attribution_supported: bool = True,
) -> dict[str, float]:
    """Score Recall, Mean Delay, Fault Isolation, Process Preservation, and disaggregated FP/week."""
    matched_det_idxs: set[int] = set()
    recalled = 0
    sf_recalled = 0
    sf_isolated = 0
    pe_recalled = 0
    pe_preserved = 0
    delays: list[float] = []

    for ev in injected:
        ev_start = pd.Timestamp(ev.start_ts)
        win_lo = ev_start - pd.Timedelta(hours=2)
        win_hi = pd.Timestamp(ev.end_ts) + pd.Timedelta(hours=24)

        best_match: tuple[float, int, str] | None = None
        for idx, (d_ts, d_dev, route_cat) in enumerate(detections):
            if d_ts < win_lo or d_ts > win_hi:
                continue
            # Match channel name or TMR group
            if d_dev == ev.channel or ev.channel in d_dev or d_dev in ev.channel:
                delay_h = max(0.0, (d_ts - ev_start).total_seconds() / 3600.0)
                if best_match is None or delay_h < best_match[0]:
                    best_match = (delay_h, idx, route_cat)

        if best_match is not None:
            recalled += 1
            delays.append(best_match[0])
            matched_det_idxs.add(best_match[1])
            matched_route = best_match[2]
            if ev.expected_category == "process_event":
                pe_recalled += 1
                if matched_route == "process_alert":
                    pe_preserved += 1
            else:
                sf_recalled += 1
                if matched_route == "sensor_isolation":
                    sf_isolated += 1

    # Disaggregate unmatched test-period alerts: Stage A ops/isolation vs Stage B residual FP
    unmatched_test = [
        rc
        for idx, (d_ts, _, rc) in enumerate(detections)
        if d_ts > test_start_ts and idx not in matched_det_idxs
    ]
    test_fp_total = len(unmatched_test)
    test_stage_a = sum(1 for rc in unmatched_test if rc == "sensor_isolation")
    test_stage_b = sum(1 for rc in unmatched_test if rc in ("process_alert", "untyped"))

    weeks = max(test_days / 7.0, 1e-6)
    recall = recalled / len(injected) if injected else float("nan")
    mean_delay = float(np.mean(delays)) if delays else float("nan")

    if attribution_supported:
        isolation_rate = sf_isolated / sf_recalled if sf_recalled > 0 else float("nan")
        preservation_rate = pe_preserved / pe_recalled if pe_recalled > 0 else float("nan")
    else:
        isolation_rate = float("nan")
        preservation_rate = float("nan")

    return {
        "event_recall": recall,
        "mean_detection_delay_h": mean_delay,
        "sensor_fault_isolation_rate": isolation_rate,
        "process_event_preservation_rate": preservation_rate,
        "realized_fp_per_week": test_fp_total / weeks,
        "stage_a_alerts_per_week": test_stage_a / weeks,
        "stage_b_fp_per_week": test_stage_b / weeks,
    }


def _classify_decision_route(d: DecisionRecord) -> str:
    if d.safety_route in (SafetyRoute.INFO_AUTO_DEGRADE, SafetyRoute.FALLBACK_SAFE):
        return "sensor_isolation"
    return "process_alert"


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
    weeks = max(test_days / 7.0, 1e-6)

    # Fit both engines ONCE strictly on clean calibration period (t <= cal_end)
    base_feats = compute_causal_features(df, manifest)
    base_trust, base_stage_a_ev = run_trust_stage(df, base_feats, manifest)

    prod_diag = DiagnosisEngine(manifest)
    prod_th = prod_diag.fit_calibration(df, base_trust)

    fair_base = CausalSeasonalRolling3SigmaBaseline(manifest, persist_hours=3)
    base_th = fair_base.fit_calibration(df, base_feats)

    # Measure clean test-segment background alerts (no synthetic faults injected)
    clean_stage_b = prod_diag.diagnose(df, base_trust)
    clean_decisions = DecisionRouter(manifest).route(base_stage_a_ev + clean_stage_b)
    clean_test_decs = [d for d in clean_decisions if pd.Timestamp(d.timestamp) > cal_end]
    clean_stage_a_cnt = sum(1 for d in clean_test_decs if _classify_decision_route(d) == "sensor_isolation")
    clean_stage_b_cnt = sum(1 for d in clean_test_decs if _classify_decision_route(d) == "process_alert")

    clean_base_events = fair_base.detect_events(df, base_feats)
    clean_base_cnt = sum(1 for ts, _ in clean_base_events if ts > cal_end)

    clean_background = {
        "production_engine": {
            "total_per_week": round(len(clean_test_decs) / weeks, 4),
            "stage_a_per_week": round(clean_stage_a_cnt / weeks, 4),
            "stage_b_per_week": round(clean_stage_b_cnt / weeks, 4),
        },
        "fair_rolling_3sigma_baseline": {
            "total_per_week": round(clean_base_cnt / weeks, 4),
        },
    }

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
                    _classify_decision_route(d),
                )
                for d in decisions
            ]
            prod_runs.append(
                _score_detections(injected, prod_dets, cal_end, test_days, attribution_supported=True)
            )

            # Fair baseline (lacks sensor fault vs. process alert routing -> attribution_supported=False)
            b_events = fair_base.detect_events(inj_df, feats)
            base_dets = [(ts, ch, "untyped") for ts, ch in b_events]
            base_runs.append(
                _score_detections(injected, base_dets, cal_end, test_days, attribution_supported=False)
            )

        def _agg(runs: list[dict[str, float]], attr_supported: bool) -> dict[str, Any]:
            out: dict[str, Any] = {"attribution_supported": attr_supported}
            for metric in (
                "event_recall",
                "mean_detection_delay_h",
                "sensor_fault_isolation_rate",
                "process_event_preservation_rate",
                "realized_fp_per_week",
                "stage_a_alerts_per_week",
                "stage_b_fp_per_week",
            ):
                out[metric] = _t_ci_95([r[metric] for r in runs])
            return out

        results_by_sev[sev] = {
            "production_engine": _agg(prod_runs, True),
            "fair_rolling_3sigma_baseline": _agg(base_runs, False),
        }

    summary: dict[str, Any] = {
        "site_id": manifest.site_id,
        "calibration_end_timestamp": manifest.calibration_end_timestamp,
        "alarm_budget_per_week": manifest.alarm_budget_per_week,
        "production_threshold_z": prod_th,
        "production_threshold_saturated": prod_diag.calibration_saturated,
        "baseline_threshold_z": base_th,
        "baseline_threshold_saturated": fair_base.calibration_saturated,
        "seeds": seed_list,
        "test_days": round(test_days, 2),
        "clean_test_background": clean_background,
        "results": results_by_sev,
    }

    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "eval_summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
        )
        (output_dir / "eval_report.md").write_text(_format_eval_markdown(summary), encoding="utf-8")

    return summary


def _fmt_pct(val: float | None) -> str:
    return "N/A (不支援)" if val is None else f"{val:.3f}"


def _fmt_ci(block: dict[str, Any], fmt: str = ".3f") -> str:
    if block.get("mean") is None:
        return "—"
    m = format(block["mean"], fmt)
    lo = format(block["ci95_low"], fmt)
    hi = format(block["ci95_high"], fmt)
    return f"{m} [{lo}, {hi}]"


def _format_eval_markdown(summary: dict[str, Any]) -> str:
    prod_sat = " **(SATURATED)**" if summary.get("production_threshold_saturated") else ""
    base_sat = " **(SATURATED)**" if summary.get("baseline_threshold_saturated") else ""
    cbg = summary.get("clean_test_background", {})
    p_bg = cbg.get("production_engine", {})
    b_bg = cbg.get("fair_rolling_3sigma_baseline", {})

    lines = [
        f"# Evaluation Report — `{summary['site_id']}`",
        "",
        f"- **Calibration End:** `{summary['calibration_end_timestamp']}`",
        f"- **Alarm Budget:** `{summary['alarm_budget_per_week']} / week`",
        (
            f"- **Production Threshold (z):** `{summary['production_threshold_z']}`{prod_sat} | "
            f"**Fair Baseline Threshold (z):** `{summary['baseline_threshold_z']}`{base_sat}"
        ),
        (
            f"- **Clean Test Background (/week):** Prod Stage B `{p_bg.get('stage_b_per_week', 0.0):.2f}` "
            f"+ Stage A `{p_bg.get('stage_a_per_week', 0.0):.2f}` = `{p_bg.get('total_per_week', 0.0):.2f}` | "
            f"Fair Baseline `{b_bg.get('total_per_week', 0.0):.2f}`"
        ),
        f"- **Seeds:** `{len(summary['seeds'])}` (`{summary['seeds'][0]}..{summary['seeds'][-1]}`) | **Test Span:** `{summary['test_days']} days`",
        "",
        "| Severity | Engine | Event Recall (95% CI) | Mean Delay h (95% CI) | Sensor Fault Isolation | Process Event Preservation | Stage B FP/wk | Stage A Bg/wk | Total Unmatched/wk |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for sev, block in summary["results"].items():
        for name, label in (
            ("production_engine", "Production Engine"),
            ("fair_rolling_3sigma_baseline", "Fair 3σ Baseline"),
        ):
            m = block[name]
            attr_ok = m.get("attribution_supported", True)
            iso_str = _fmt_pct(m["sensor_fault_isolation_rate"]["mean"]) if attr_ok else "N/A (不支援)"
            pres_str = _fmt_pct(m["process_event_preservation_rate"]["mean"]) if attr_ok else "N/A (不支援)"
            sb_fp = m["stage_b_fp_per_week"]["mean"]
            sa_bg = m["stage_a_alerts_per_week"]["mean"]
            tot_fp = m["realized_fp_per_week"]["mean"]
            lines.append(
                f"| `{sev}` | {label} | {_fmt_ci(m['event_recall'], '.3f')} "
                f"| {_fmt_ci(m['mean_detection_delay_h'], '.2f')} "
                f"| {iso_str} | {pres_str} "
                f"| {sb_fp:.2f} | {sa_bg:.2f} | {tot_fp:.2f} |"
            )
    lines.append("")
    return "\n".join(lines)
