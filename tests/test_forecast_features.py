"""Unit, Prefix Invariance, and Online Replay tests for Phase 2 forecast features."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from aiot_engine.causal_features.forecast_features import (
    ForecastFeatureConfig,
    causal_hampel_filter,
    causal_short_gap_impute,
    compute_forecast_features,
    compute_step_forecast_features,
)
from aiot_engine.contracts.schemas import SiteCapabilityManifest


def test_forecast_feature_config_validation() -> None:
    with pytest.raises(ValueError, match="lags must be >= 1"):
        ForecastFeatureConfig(lags=(0, 1, 24))
    with pytest.raises(ValueError, match="max_gap_hours"):
        ForecastFeatureConfig(max_gap_hours=-1)
    with pytest.raises(ValueError, match="hampel_window"):
        ForecastFeatureConfig(hampel_window=1)
    with pytest.raises(ValueError, match="hampel_n_sigma"):
        ForecastFeatureConfig(hampel_n_sigma=0.0)


def test_causal_short_gap_impute_respects_max_gap() -> None:
    idx = pd.date_range("2026-06-01", periods=12, freq="1h", tz="Asia/Taipei")
    # Short gap of 2h at [2,3]; long gap of 5h at [6,7,8,9,10]
    vals = [10.0, 11.0, np.nan, np.nan, 14.0, 15.0, np.nan, np.nan, np.nan, np.nan, np.nan, 20.0]
    raw = pd.Series(vals, index=idx)

    imputed, is_imputed, long_gap = causal_short_gap_impute(raw, max_gap_hours=3)

    # Raw input is never mutated
    assert raw.isna().sum() == 7
    # Short gap filled with 11.0
    assert imputed.iloc[2] == 11.0
    assert imputed.iloc[3] == 11.0
    assert bool(is_imputed.iloc[2]) is True
    assert bool(is_imputed.iloc[3]) is True
    assert bool(long_gap.iloc[2]) is False
    # Long gap: first 3 filled, hours 4 and 5 stay NaN with forecast_suspended (long_gap=True)
    assert imputed.iloc[6] == 15.0
    assert imputed.iloc[7] == 15.0
    assert imputed.iloc[8] == 15.0
    assert pd.isna(imputed.iloc[9])
    assert pd.isna(imputed.iloc[10])
    assert bool(long_gap.iloc[9]) is True
    assert bool(long_gap.iloc[10]) is True


def test_causal_hampel_filter_clamps_spike_without_touching_raw() -> None:
    idx = pd.date_range("2026-06-01", periods=15, freq="1h", tz="Asia/Taipei")
    vals = [5.0, 5.1, 4.9, 5.0, 5.2, 4.8, 5.0, 50.0, 5.1, 4.9, np.nan, 5.0, 5.0, 5.1, 4.9]
    raw = pd.Series(vals, index=idx)

    filtered, clamped = causal_hampel_filter(raw, window=6, n_sigma=4.0, min_periods=3, scale_floor=0.05)

    assert raw.iloc[7] == 50.0
    assert bool(clamped.iloc[7]) is True
    assert filtered.iloc[7] < 6.0
    assert filtered.iloc[7] > 5.0
    # NaN stays NaN and is not marked clamped
    assert pd.isna(filtered.iloc[10])
    assert bool(clamped.iloc[10]) is False


def test_forecast_features_strict_prefix_and_contemporaneous_invariance(
    tmr_df: pd.DataFrame,
    tmr_manifest: SiteCapabilityManifest,
) -> None:
    channels = tmr_manifest.channel_names[:2]
    base_feats = compute_forecast_features(tmr_df, tmr_manifest, channels=channels)

    for cutoff in (220, 360, 480):
        # Corrupt timestamp `cutoff` ITSELF AND all future timestamps (> cutoff)
        corrupted = tmr_df.copy()
        for ch in channels:
            corrupted.iloc[cutoff:, corrupted.columns.get_loc(ch)] = 99999.0

        corr_feats = compute_forecast_features(corrupted, tmr_manifest, channels=channels)
        truncated = tmr_df.iloc[: cutoff + 1].copy()
        trunc_feats = compute_forecast_features(truncated, tmr_manifest, channels=channels)

        # Even row `cutoff` itself MUST be identical (depends strictly on <= cutoff - 1)
        pd.testing.assert_frame_equal(
            base_feats.iloc[: cutoff + 1],
            corr_feats.iloc[: cutoff + 1],
            check_exact=False,
            rtol=1e-9,
            atol=1e-9,
        )
        pd.testing.assert_frame_equal(
            base_feats.iloc[: cutoff + 1],
            trunc_feats.iloc[: cutoff + 1],
            check_exact=False,
            rtol=1e-9,
            atol=1e-9,
        )


def test_forecast_features_online_step_matches_batch(
    tmr_df: pd.DataFrame,
    tmr_manifest: SiteCapabilityManifest,
) -> None:
    channels = tmr_manifest.channel_names[:2]
    batch_feats = compute_forecast_features(tmr_df, tmr_manifest, channels=channels)

    for idx in (200, 350, 500):
        step = compute_step_forecast_features(tmr_df.iloc[:idx], tmr_df.iloc[idx], tmr_manifest, channels=channels)
        batch_row = batch_feats.iloc[idx].to_dict()

        assert set(step.keys()) == set(batch_row.keys())
        for k, v_batch in batch_row.items():
            v_step = step[k]
            if isinstance(v_batch, (bool, np.bool_)):
                assert bool(v_batch) == bool(v_step), f"Mismatch on {k} at idx={idx}"
            elif pd.isna(v_batch):
                assert pd.isna(v_step), f"Expected NaN on {k} at idx={idx}"
            else:
                assert np.isclose(float(v_batch), float(v_step), rtol=1e-9, atol=1e-9), (
                    f"Mismatch on {k} at idx={idx}: {v_batch} vs {v_step}"
                )


def test_forecast_features_diurnal_range_and_outage_suspension(
    tmr_df: pd.DataFrame,
    tmr_manifest: SiteCapabilityManifest,
) -> None:
    ch = tmr_manifest.channel_names[0]
    df_gap = tmr_df.copy()
    # Inject a 6-hour outage starting at idx 250
    df_gap.iloc[250:256, df_gap.columns.get_loc(ch)] = np.nan

    feats = compute_forecast_features(df_gap, tmr_manifest, channels=[ch])

    # Forecast at idx 255 sees lag1 = idx 254 (5th consecutive NaN > 3h limit) -> suspended
    assert bool(feats[f"{ch}__forecast_suspended"].iloc[255]) is True
    # Diurnal range over valid past 24h must be strictly non-negative
    valid_ranges = feats[f"{ch}__diurnal_range_24h"].dropna()
    assert len(valid_ranges) > 0
    assert (valid_ranges >= 0.0).all()
