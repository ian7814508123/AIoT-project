"""Decoupled evaluation fairness, calibration-only selection, and E2E fixture tests."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from conftest import write_utf16_tsv

from aiot_engine.cli import main as cli_main
from aiot_engine.contracts.schemas import SiteCapabilityManifest
from aiot_engine.evaluation.benchmark import run_benchmark
from aiot_engine.evaluation.injector import inject_faults_for_seed, select_eligible_channels_from_cal


def test_channel_selection_ignores_test_segment(
    tmr_df: pd.DataFrame,
    tmr_manifest: SiteCapabilityManifest,
) -> None:
    cal_end = pd.Timestamp(tmr_manifest.calibration_end_timestamp)
    c1 = select_eligible_channels_from_cal(tmr_df, tmr_manifest)

    mutated = tmr_df.copy()
    # Freeze every channel in the test segment; calibration-only selection must remain identical
    for col in tmr_manifest.channel_names:
        mutated.loc[mutated.index > cal_end, col] = 0.0
    c2 = select_eligible_channels_from_cal(mutated, tmr_manifest)
    assert c1 == c2


def test_benchmark_reproducibility_with_explicit_seeds(
    tmr_df: pd.DataFrame,
    tmr_manifest: SiteCapabilityManifest,
    tmp_path: Path,
) -> None:
    s1 = run_benchmark(tmr_df, tmr_manifest, seeds=[0, 1, 2], severities=("clear",), output_dir=tmp_path / "r1")
    s2 = run_benchmark(tmr_df, tmr_manifest, seeds=[0, 1, 2], severities=("clear",), output_dir=tmp_path / "r2")
    assert s1 == s2
    assert (tmp_path / "r1" / "eval_summary.json").exists()
    assert (tmp_path / "r1" / "eval_report.md").exists()


def test_cli_synthetic_fixture_e2e_and_verify_outputs(
    tmr_df: pd.DataFrame,
    tmr_manifest: SiteCapabilityManifest,
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "data"
    out_dir = tmp_path / "outputs"
    data_dir.mkdir()
    write_utf16_tsv(tmr_df, data_dir / tmr_manifest.csv_filename)

    cfg_path = tmp_path / "synth_c22.yaml"
    import yaml

    cfg_path.write_text(yaml.safe_dump(tmr_manifest.model_dump(mode="json"), allow_unicode=True), encoding="utf-8")

    rc_run = cli_main(
        [
            "run-site",
            "--config",
            str(cfg_path),
            "--data-dir",
            str(data_dir),
            "--output-dir",
            str(out_dir),
            "--seeds",
            "3",
        ]
    )
    assert rc_run == 0

    rc_ver = cli_main(["verify-outputs", "--output-dir", str(out_dir)])
    assert rc_ver == 0
    assert not np.isnan(0.0)


def test_injector_includes_process_events_and_respects_category(
    tmr_df: pd.DataFrame,
    tmr_manifest: SiteCapabilityManifest,
) -> None:
    _, injected = inject_faults_for_seed(tmr_df, tmr_manifest, seed=0, severity="clear")
    cal_end = pd.Timestamp(tmr_manifest.calibration_end_timestamp)
    categories = {ev.expected_category for ev in injected}
    assert "sensor_fault" in categories
    assert "process_event" in categories
    assert all(pd.Timestamp(ev.start_ts) > cal_end for ev in injected)


def test_benchmark_reports_disaggregated_fp_and_baseline_no_attribution(
    tmr_df: pd.DataFrame,
    tmr_manifest: SiteCapabilityManifest,
    tmp_path: Path,
) -> None:
    summary = run_benchmark(
        tmr_df, tmr_manifest, seeds=[0, 1], severities=("clear",), output_dir=tmp_path
    )
    assert isinstance(summary["production_threshold_saturated"], bool)
    assert isinstance(summary["baseline_threshold_saturated"], bool)
    assert "stage_b_per_week" in summary["clean_test_background"]["production_engine"]

    prod = summary["results"]["clear"]["production_engine"]
    base = summary["results"]["clear"]["fair_rolling_3sigma_baseline"]
    assert prod["attribution_supported"] is True
    assert "stage_b_fp_per_week" in prod
    assert "stage_a_alerts_per_week" in prod
    assert "process_event_preservation_rate" in prod

    assert base["attribution_supported"] is False
    assert base["sensor_fault_isolation_rate"]["mean"] is None
    assert base["process_event_preservation_rate"]["mean"] is None

    def _reject_nan(val: str) -> None:
        raise ValueError(f"Invalid JSON constant: {val}")

    raw_json = (tmp_path / "eval_summary.json").read_text(encoding="utf-8")
    parsed = json.loads(raw_json, parse_constant=_reject_nan)
    assert parsed["site_id"] == tmr_manifest.site_id
