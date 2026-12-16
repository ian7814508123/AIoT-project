"""Stage A TMR 2-of-3 auto-degradation, static offset, zero-MAD, and warmup tests."""

from __future__ import annotations

import numpy as np
import pandas as pd

from aiot_engine.causal_features.pipeline import compute_causal_features
from aiot_engine.contracts.schemas import EventType, SiteCapabilityManifest, SourceMode
from aiot_engine.diagnosis.engine import DiagnosisEngine
from aiot_engine.trust.engine import run_trust_stage


def test_tmr_static_factory_offset_is_not_false_killed(
    tmr_df: pd.DataFrame,
    tmr_manifest: SiteCapabilityManifest,
) -> None:
    # tmr_df already has DO3 shifted by +0.35 from day 1; relative-baseline TMR must NOT kill it.
    feats = compute_causal_features(tmr_df, tmr_manifest)
    _, events = run_trust_stage(tmr_df, feats, tmr_manifest)
    tmr_events = [e for e in events if e.event_type in (EventType.TMR_SINGLE_OUTLIER, EventType.TMR_MULTI_FAULT)]
    assert len(tmr_events) == 0


def test_tmr_zero_mad_scale_floor_prevents_collapse(
    tmr_df: pd.DataFrame,
    tmr_manifest: SiteCapabilityManifest,
) -> None:
    # Make all three DO probes quantized identically (MAD == 0) except tiny 1-LSB 0.01 jitter
    df = tmr_df.copy()
    df["DO1 即時值"] = 5.0
    df["DO2 即時值"] = 5.0
    df["DO3 即時值"] = 5.0
    df.iloc[300:, df.columns.get_loc("DO3 即時值")] = 5.01
    # Avoid freeze trigger by adding gentle diurnal variation identical across all 3
    wave = 0.5 * np.sin(2 * np.pi * np.arange(len(df)) / 24.0)
    df["DO1 即時值"] += wave
    df["DO2 即時值"] += wave
    df["DO3 即時值"] += wave

    feats = compute_causal_features(df, tmr_manifest)
    trust_df, events = run_trust_stage(df, feats, tmr_manifest)
    do_modes = trust_df.loc[trust_df["channel"] == "DO3 即時值", "source_mode"]
    assert (do_modes == SourceMode.UNTRUSTED_FALLBACK.value).sum() == 0
    assert not any(e.event_type == EventType.TMR_MULTI_FAULT for e in events)


def test_tmr_single_outlier_degrades_and_recovers_symmetrically(
    tmr_df: pd.DataFrame,
    tmr_manifest: SiteCapabilityManifest,
) -> None:
    df = tmr_df.copy()
    # Inject single-probe drop on DO3 for 6 hours (idx 350..355), then recover
    df.iloc[350:356, df.columns.get_loc("DO3 即時值")] = 0.0
    feats = compute_causal_features(df, tmr_manifest)
    trust_df, events = run_trust_stage(df, feats, tmr_manifest)

    do3_trace = trust_df.loc[trust_df["channel"] == "DO3 即時值"].reset_index(drop=True)
    # After P=3h (idx 352..355), should enter TMR_2OF3_DEGRADED
    assert do3_trace.loc[353, "source_mode"] == SourceMode.TMR_2OF3_DEGRADED.value
    # After 3h recovery (idx 359+), should symmetrically return to RAW
    assert do3_trace.loc[360, "source_mode"] == SourceMode.RAW.value
    assert any(e.event_type == EventType.TMR_SINGLE_OUTLIER for e in events)


def test_tmr_multi_probe_fault_escalates_to_untrusted_fallback(
    tmr_df: pd.DataFrame,
    tmr_manifest: SiteCapabilityManifest,
) -> None:
    df = tmr_df.copy()
    # Both DO2 and DO3 drop sharply in opposite directions -> must NOT auto-degrade
    df.iloc[350:356, df.columns.get_loc("DO2 即時值")] = 0.0
    df.iloc[350:356, df.columns.get_loc("DO3 即時值")] = 12.0
    feats = compute_causal_features(df, tmr_manifest)
    trust_df, events = run_trust_stage(df, feats, tmr_manifest)

    do1_trace = trust_df.loc[trust_df["channel"] == "DO1 即時值"].reset_index(drop=True)
    assert do1_trace.loc[353, "source_mode"] == SourceMode.UNTRUSTED_FALLBACK.value
    assert any(e.event_type == EventType.TMR_MULTI_FAULT for e in events)


def test_tmr_post_outage_multi_probe_consensus_is_not_silenced(
    tmr_df: pd.DataFrame,
    tmr_manifest: SiteCapabilityManifest,
) -> None:
    df = tmr_df.copy()
    # Simulate 4h outage across all 3 DO probes, then all 3 drop together by -2.5 mg/L on reconnect
    for c in ("DO1 即時值", "DO2 即時值", "DO3 即時值"):
        df.iloc[346:350, df.columns.get_loc(c)] = np.nan
        df.iloc[350:353, df.columns.get_loc(c)] -= 2.5

    feats = compute_causal_features(df, tmr_manifest)
    trust_df, _ = run_trust_stage(df, feats, tmr_manifest)
    # Multi-probe consensus drop must NOT be suppressed as WARMUP_COOLDOWN
    rec_rows = trust_df.loc[
        (trust_df["timestamp"] == df.index[350].isoformat())
        & (trust_df["channel"].isin(["DO1 即時值", "DO2 即時值", "DO3 即時值"]))
    ]
    assert not any("WARMUP_COOLDOWN" in str(fl) for fl in rec_rows["dq_flags"])


def test_tmr_calibration_excludes_secondary_channels(
    tmr_df: pd.DataFrame,
    tmr_manifest: SiteCapabilityManifest,
) -> None:
    df = tmr_df.copy()
    # Inject calibrated fluctuations during calibration period across all 3 DO probes
    for idx in (220, 260, 300):
        for c in ("DO1 即時值", "DO2 即時值", "DO3 即時值"):
            df.iloc[idx : idx + 3, df.columns.get_loc(c)] += 1.5

    feats = compute_causal_features(df, tmr_manifest)
    trust_df, _ = run_trust_stage(df, feats, tmr_manifest)

    d1 = DiagnosisEngine(tmr_manifest)
    th1 = d1.fit_calibration(df, trust_df)

    # Zeroing out secondary TMR channels' residuals must NOT change calibrated threshold
    trust_mod = trust_df.copy()
    sec_mask = trust_mod["channel"].isin(["DO2 即時值", "DO3 即時值", "pH2 即時值", "pH3 即時值"])
    trust_mod.loc[sec_mask, "residual"] = 0.0
    d2 = DiagnosisEngine(tmr_manifest)
    th2 = d2.fit_calibration(df, trust_mod)

    assert th1 == th2
    assert d1.calibration_saturated is False
