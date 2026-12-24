"""Strictly causal derived features for Phase 2 proactive forecasting.

Design guarantees:
1. Zero contemporaneous or future leakage: every feature row at timestamp `t`
   only depends on observations from `[t - W, t - 1]`.
2. Raw sensor streams are never mutated: bounded short-gap LOCF imputation
   and causal Hampel spike clamping only apply to derived forecasting features,
   leaving Stage A hard-fault detection untouched.
3. Explicit outage awareness: gaps longer than `max_gap_hours` (default 3h) are
   not imputed and raise `forecast_suspended = True`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from aiot_engine.causal_features.pipeline import MAD_NORMAL_SCALE
from aiot_engine.contracts.schemas import SiteCapabilityManifest

DEFAULT_LAGS: tuple[int, ...] = (1, 2, 3, 6, 12, 24, 48, 168)


@dataclass(frozen=True)
class ForecastFeatureConfig:
    """Configuration for strictly causal forecasting feature generation."""

    max_gap_hours: int = 3
    hampel_window: int = 6
    hampel_n_sigma: float = 4.0
    hampel_min_periods: int = 3
    lags: tuple[int, ...] = DEFAULT_LAGS

    def __post_init__(self) -> None:
        if self.max_gap_hours < 0:
            raise ValueError("max_gap_hours must be >= 0")
        if self.hampel_window < 2:
            raise ValueError("hampel_window must be >= 2")
        if self.hampel_n_sigma <= 0:
            raise ValueError("hampel_n_sigma must be > 0")
        if any(lag < 1 for lag in self.lags):
            raise ValueError("All forecast lags must be >= 1 to preserve strict causality")


def causal_short_gap_impute(
    series: pd.Series,
    max_gap_hours: int = 3,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Apply strictly forward LOCF up to `max_gap_hours` consecutive NaNs.

    Returns:
        imputed: Series with short gaps (<= max_gap_hours) forward-filled.
        is_imputed: Boolean mask where raw was NaN and filled by LOCF.
        long_gap_mask: Boolean mask where value remains NaN after bounded LOCF.
    """
    raw = series.astype("float64")
    if max_gap_hours == 0:
        imputed = raw.copy()
    else:
        imputed = raw.ffill(limit=max_gap_hours)

    raw_na = raw.isna()
    imp_na = imputed.isna()
    is_imputed = raw_na & (~imp_na)
    long_gap_mask = imp_na
    return (
        imputed,
        is_imputed.astype("bool"),
        long_gap_mask.astype("bool"),
    )


def causal_hampel_filter(
    series: pd.Series,
    window: int = 6,
    n_sigma: float = 4.0,
    min_periods: int = 3,
    scale_floor: float = 1e-3,
) -> tuple[pd.Series, pd.Series]:
    """Strictly causal Hampel winsorization using only `[t - window, t - 1]`.

    Single-point spikes deviating more than `n_sigma * MAD_scale` from the past
    window median are clamped to the boundary so forecasting regressions are not
    skewed. NaN entries remain NaN.
    """
    values = series.to_numpy(dtype=np.float64)
    n = len(values)
    filtered = values.copy()
    clamped = np.zeros(n, dtype=bool)
    if n <= 1:
        return (
            pd.Series(filtered, index=series.index, dtype="float64"),
            pd.Series(clamped, index=series.index, dtype="bool"),
        )

    # Shift right by 1 so window for index t contains strictly [t - window, t - 1]
    shifted = np.empty(n, dtype=np.float64)
    shifted[0] = np.nan
    shifted[1:] = values[:-1]

    padded = np.concatenate([np.full(window - 1, np.nan, dtype=np.float64), shifted])
    wins = sliding_window_view(padded, window_shape=window)  # shape: (n, window)

    valid_cnt = np.sum(~np.isnan(wins), axis=1)
    can_eval = (valid_cnt >= min_periods) & (~np.isnan(values))
    if np.any(can_eval):
        sub = wins[can_eval]
        med = np.nanmedian(sub, axis=1)
        mad = np.nanmedian(np.abs(sub - med[:, None]), axis=1) * MAD_NORMAL_SCALE
        scale = np.maximum(mad, scale_floor)
        limit = n_sigma * scale

        cur = values[can_eval]
        upper = med + limit
        lower = med - limit
        is_high = cur > upper
        is_low = cur < lower

        sub_out = np.where(is_high, upper, np.where(is_low, lower, cur))
        filtered[can_eval] = sub_out
        clamped[can_eval] = is_high | is_low

    return (
        pd.Series(filtered, index=series.index, dtype="float64"),
        pd.Series(clamped, index=series.index, dtype="bool"),
    )


def _calendar_features(index: pd.DatetimeIndex) -> dict[str, pd.Series]:
    """Deterministic cyclical calendar encodings derived solely from timestamp `t`."""
    hour = index.hour.to_numpy(dtype=np.float64)
    dow = index.day_of_week.to_numpy(dtype=np.float64)
    return {
        "cal__sin_hour": pd.Series(np.sin(2.0 * np.pi * hour / 24.0), index=index, dtype="float64"),
        "cal__cos_hour": pd.Series(np.cos(2.0 * np.pi * hour / 24.0), index=index, dtype="float64"),
        "cal__sin_dow": pd.Series(np.sin(2.0 * np.pi * dow / 7.0), index=index, dtype="float64"),
        "cal__cos_dow": pd.Series(np.cos(2.0 * np.pi * dow / 7.0), index=index, dtype="float64"),
        "cal__is_weekend": pd.Series((dow >= 5).astype(np.float64), index=index, dtype="float64"),
    }


def compute_forecast_features(
    df: pd.DataFrame,
    manifest: SiteCapabilityManifest,
    channels: list[str] | None = None,
    config: ForecastFeatureConfig | None = None,
) -> pd.DataFrame:
    """Compute strictly causal derived forecasting features (`<= t - 1`) for selected channels.

    If `channels` is None, all configured channels present in `df` are processed.
    """
    cfg = config or ForecastFeatureConfig()
    ch_spec_map = {c.name: c for c in manifest.channels}
    selected = channels if channels is not None else [c.name for c in manifest.channels if c.name in df.columns]

    out_cols: dict[str, pd.Series] = {}
    out_cols.update(_calendar_features(df.index))

    for ch in selected:
        if ch not in df.columns:
            continue
        spec = ch_spec_map.get(ch)
        floor = max(spec.scale_floor if spec is not None else 0.0, manifest.scale_floor)

        imputed, is_imputed, long_gap = causal_short_gap_impute(df[ch], max_gap_hours=cfg.max_gap_hours)
        cleaned, is_clamped = causal_hampel_filter(
            imputed,
            window=cfg.hampel_window,
            n_sigma=cfg.hampel_n_sigma,
            min_periods=cfg.hampel_min_periods,
            scale_floor=floor,
        )

        # Strictly past view: everything below is derived from `cleaned.shift(1)` (<= t - 1)
        prev1 = cleaned.shift(1)
        prev2 = cleaned.shift(2)
        prev3 = cleaned.shift(3)
        prev4 = cleaned.shift(4)
        prev25 = cleaned.shift(25)

        for lag in cfg.lags:
            out_cols[f"{ch}__lag_{lag}"] = cleaned.shift(lag)

        # First- and second-order causal rates of change
        out_cols[f"{ch}__diff_1h"] = prev1 - prev2
        out_cols[f"{ch}__diff_3h"] = (prev1 - prev4) / 3.0
        out_cols[f"{ch}__diff_24h"] = prev1 - prev25
        out_cols[f"{ch}__accel_1h"] = (prev1 - prev2) - (prev2 - prev3)

        # Multi-scale causal rolling statistics and diurnal range (past 24h max - min)
        roll6 = prev1.rolling(window=6, min_periods=3)
        roll24 = prev1.rolling(window=24, min_periods=12)
        out_cols[f"{ch}__roll_mean_6h"] = roll6.mean()
        out_cols[f"{ch}__roll_std_6h"] = roll6.std(ddof=0)
        out_cols[f"{ch}__roll_mean_24h"] = roll24.mean()
        out_cols[f"{ch}__roll_std_24h"] = roll24.std(ddof=0)
        out_cols[f"{ch}__diurnal_range_24h"] = roll24.max() - roll24.min()

        # Explicit quality & outage flags aligned to t - 1
        out_cols[f"{ch}__is_imputed_lag1"] = is_imputed.shift(1, fill_value=False).astype("bool")
        out_cols[f"{ch}__is_spike_clamped_lag1"] = is_clamped.shift(1, fill_value=False).astype("bool")
        out_cols[f"{ch}__forecast_suspended"] = long_gap.shift(1, fill_value=True).astype("bool")

    return pd.DataFrame(out_cols, index=df.index)


def compute_step_forecast_features(
    history_df: pd.DataFrame,
    row_t: pd.Series,
    manifest: SiteCapabilityManifest,
    channels: list[str] | None = None,
    config: ForecastFeatureConfig | None = None,
) -> dict[str, Any]:
    """Online single-step wrapper sharing exact logic with batch `compute_forecast_features`."""
    row_frame = row_t.to_frame().T
    row_frame.index = pd.DatetimeIndex([row_t.name], name="timestamp")
    combined = pd.concat([history_df, row_frame], axis=0)
    feats = compute_forecast_features(combined, manifest, channels=channels, config=config)
    return feats.iloc[-1].to_dict()
