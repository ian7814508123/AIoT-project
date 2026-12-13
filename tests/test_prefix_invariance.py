"""Strict Prefix Invariance (Zero Future Leakage) CI tests."""

from __future__ import annotations

import numpy as np
import pandas as pd

from aiot_engine.causal_features.pipeline import compute_causal_features
from aiot_engine.contracts.schemas import SiteCapabilityManifest
from aiot_engine.decision.router import DecisionRouter
from aiot_engine.diagnosis.engine import DiagnosisEngine
from aiot_engine.trust.engine import run_trust_stage


def _run_frozen_pipeline(
    df: pd.DataFrame,
    manifest: SiteCapabilityManifest,
    frozen_engine: DiagnosisEngine,
) -> tuple[pd.DataFrame, list[dict]]:
    feats = compute_causal_features(df, manifest)
    trust_df, stage_a_events = run_trust_stage(df, feats, manifest)
    stage_b_events = frozen_engine.diagnose(df, trust_df)
    decisions = DecisionRouter(manifest).route(stage_a_events + stage_b_events)
    return trust_df, [d.model_dump() for d in decisions]


def test_prefix_invariance_under_future_corruption_and_truncation(
    tmr_df: pd.DataFrame,
    tmr_manifest: SiteCapabilityManifest,
) -> None:
    # Fit calibration strictly on t <= calibration_end_timestamp
    feats_full = compute_causal_features(tmr_df, tmr_manifest)
    trust_full, _ = run_trust_stage(tmr_df, feats_full, tmr_manifest)
    diag_engine = DiagnosisEngine(tmr_manifest)
    diag_engine.fit_calibration(tmr_df, trust_full)

    trust_base, dec_base = _run_frozen_pipeline(tmr_df, tmr_manifest, diag_engine)

    # Test multiple cutoff points strictly inside the post-calibration test segment
    for cutoff in (420, 480, 540):
        cutoff_ts = tmr_df.index[cutoff - 1].isoformat()

        # 1. Corrupt all future rows t > cutoff with extreme values
        corrupted = tmr_df.copy()
        for col in tmr_manifest.channel_names:
            corrupted.iloc[cutoff:, corrupted.columns.get_loc(col)] = 9999.0

        trust_corrupt, dec_corrupt = _run_frozen_pipeline(corrupted, tmr_manifest, diag_engine)

        # 2. Truncate all future rows t > cutoff
        truncated = tmr_df.iloc[:cutoff].copy()
        trust_trunc, dec_trunc = _run_frozen_pipeline(truncated, tmr_manifest, diag_engine)

        base_prefix_t = trust_base.loc[trust_base["timestamp"] <= cutoff_ts].reset_index(drop=True)
        corr_prefix_t = trust_corrupt.loc[trust_corrupt["timestamp"] <= cutoff_ts].reset_index(drop=True)
        trnc_prefix_t = trust_trunc.loc[trust_trunc["timestamp"] <= cutoff_ts].reset_index(drop=True)

        pd.testing.assert_frame_equal(base_prefix_t, corr_prefix_t, check_exact=False, rtol=1e-9, atol=1e-9)
        pd.testing.assert_frame_equal(base_prefix_t, trnc_prefix_t, check_exact=False, rtol=1e-9, atol=1e-9)

        base_prefix_d = [d for d in dec_base if d["timestamp"] <= cutoff_ts]
        corr_prefix_d = [d for d in dec_corrupt if d["timestamp"] <= cutoff_ts]
        trnc_prefix_d = [d for d in dec_trunc if d["timestamp"] <= cutoff_ts]

        assert base_prefix_d == corr_prefix_d
        assert base_prefix_d == trnc_prefix_d


def test_fit_calibration_does_not_access_post_calibration_data(
    tmr_df: pd.DataFrame,
    tmr_manifest: SiteCapabilityManifest,
) -> None:
    cal_end = pd.Timestamp(tmr_manifest.calibration_end_timestamp)

    feats1 = compute_causal_features(tmr_df, tmr_manifest)
    trust1, _ = run_trust_stage(tmr_df, feats1, tmr_manifest)
    eng1 = DiagnosisEngine(tmr_manifest)
    th1 = eng1.fit_calibration(tmr_df, trust1)

    corrupted = tmr_df.copy()
    future_mask = corrupted.index > cal_end
    for col in tmr_manifest.channel_names:
        corrupted.loc[future_mask, col] = np.nan

    feats2 = compute_causal_features(corrupted, tmr_manifest)
    trust2, _ = run_trust_stage(corrupted, feats2, tmr_manifest)
    eng2 = DiagnosisEngine(tmr_manifest)
    th2 = eng2.fit_calibration(corrupted, trust2)

    assert th1 == th2
