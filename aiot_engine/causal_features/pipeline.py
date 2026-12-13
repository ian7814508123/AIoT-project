"""Strictly causal vectorized feature computation with online step equivalence."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from aiot_engine.contracts.schemas import SiteCapabilityManifest

CONST_TOL = 1e-9
MAD_NORMAL_SCALE = 1.482602218505602


def _compute_run_states(values: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Strictly causal forward pass for const_run_len, outage_duration_h, hours_since_reconnect."""
    n = len(values)
    const_run = np.zeros(n, dtype=np.int32)
    outage_dur = np.zeros(n, dtype=np.int32)
    hours_since_rec = np.full(n, np.inf, dtype=np.float64)

    prev_val = np.nan
    cur_const = 0
    cur_outage = 0
    last_outage_len = 0
    seen_outage = False
    since_rec = np.inf

    for i in range(n):
        v = values[i]
        if np.isnan(v):
            cur_const = 0
            prev_val = np.nan
            cur_outage += 1
            seen_outage = True
            since_rec = 0.0
            const_run[i] = 0
            outage_dur[i] = cur_outage
            hours_since_rec[i] = 0.0
        else:
            if cur_outage > 0:
                last_outage_len = cur_outage
                cur_outage = 0
                since_rec = 1.0
            elif seen_outage:
                since_rec += 1.0

            if not np.isnan(prev_val) and abs(v - prev_val) <= CONST_TOL:
                cur_const += 1
            else:
                cur_const = 1
            prev_val = v
            const_run[i] = cur_const
            outage_dur[i] = last_outage_len
            hours_since_rec[i] = since_rec

    return const_run, outage_dur, hours_since_rec


def _causal_seasonal_baseline(
    series: pd.Series,
    min_seasonal: int = 4,
    short_window: int = 24,
) -> tuple[pd.Series, pd.Series]:
    """Past-only same-hour-of-day median over [t-168h, t-1], falling back to [t-24h, t-1]."""
    lag_cols = [series.shift(24 * d) for d in range(1, 8)]
    lag_mat = np.column_stack([c.to_numpy(dtype=np.float64) for c in lag_cols])
    valid_cnt = np.sum(~np.isnan(lag_mat), axis=1)

    seasonal = np.full(len(series), np.nan, dtype=np.float64)
    has_enough = valid_cnt >= min_seasonal
    if np.any(has_enough):
        seasonal[has_enough] = np.nanmedian(lag_mat[has_enough], axis=1)

    short_med = (
        series.shift(1)
        .rolling(window=short_window, min_periods=min_seasonal)
        .median()
        .to_numpy(dtype=np.float64)
    )
    baseline = np.where(~np.isnan(seasonal), seasonal, short_med)
    warming_up = np.isnan(baseline)
    return (
        pd.Series(baseline, index=series.index, dtype="float64"),
        pd.Series(warming_up, index=series.index, dtype="bool"),
    )


def rolling_causal_mad_array(
    values: np.ndarray,
    window: int,
    min_periods: int,
    scale_floor: float,
) -> np.ndarray:
    """Fast vectorized strictly-past [t-W, t-1] normal-consistent MAD with non-zero floor."""
    n = len(values)
    out = np.full(n, np.nan, dtype=np.float64)
    if n <= 1:
        return out

    # Strictly causal shift by 1: shifted[i] = values[i - 1]
    shifted = np.empty(n, dtype=np.float64)
    shifted[0] = np.nan
    shifted[1:] = values[:-1]

    # Pad left with (window - 1) NaNs so sliding_window_view gives exact [t-W, t-1] for every t
    padded = np.concatenate([np.full(window - 1, np.nan, dtype=np.float64), shifted])
    wins = sliding_window_view(padded, window_shape=window)  # shape: (n, window)

    valid_cnt = np.sum(~np.isnan(wins), axis=1)
    mask = valid_cnt >= min_periods
    if np.any(mask):
        sub = wins[mask]
        med = np.nanmedian(sub, axis=1, keepdims=True)
        mad = np.nanmedian(np.abs(sub - med), axis=1) * MAD_NORMAL_SCALE
        out[mask] = np.maximum(mad, scale_floor)
    return out


def _rolling_causal_mad(
    resid: pd.Series,
    window: int,
    min_periods: int,
    scale_floor: float,
) -> pd.Series:
    """Strictly past [t-W, t-1] normal-consistent MAD with non-zero floor."""
    arr = rolling_causal_mad_array(
        resid.to_numpy(dtype=np.float64),
        window=window,
        min_periods=min_periods,
        scale_floor=scale_floor,
    )
    return pd.Series(arr, index=resid.index, dtype="float64")


def compute_causal_features(
    df: pd.DataFrame,
    manifest: SiteCapabilityManifest,
) -> pd.DataFrame:
    """Compute strictly causal vectorized features for all channels in manifest.

    Output columns use `<channel>__<feature>` naming:
    `baseline`, `residual`, `scale`, `warming_up`, `const_run_len`,
    `outage_duration_h`, `hours_since_reconnect`.
    """
    out_cols: dict[str, pd.Series | np.ndarray] = {}
    for ch_spec in manifest.channels:
        ch = ch_spec.name
        if ch not in df.columns:
            continue
        s = df[ch].astype("float64")
        floor = max(ch_spec.scale_floor, manifest.scale_floor)

        baseline, warming_up = _causal_seasonal_baseline(
            s,
            min_seasonal=manifest.min_valid_samples_seasonal,
            short_window=24,
        )
        resid = s - baseline
        scale = _rolling_causal_mad(
            resid,
            window=manifest.window_hours,
            min_periods=manifest.min_valid_samples_mad,
            scale_floor=floor,
        )
        const_run, outage_dur, hours_since_rec = _compute_run_states(s.to_numpy(dtype=np.float64))

        out_cols[f"{ch}__baseline"] = baseline
        out_cols[f"{ch}__residual"] = resid
        out_cols[f"{ch}__scale"] = scale
        out_cols[f"{ch}__warming_up"] = warming_up | scale.isna()
        out_cols[f"{ch}__const_run_len"] = pd.Series(const_run, index=df.index, dtype="int32")
        out_cols[f"{ch}__outage_duration_h"] = pd.Series(outage_dur, index=df.index, dtype="int32")
        out_cols[f"{ch}__hours_since_reconnect"] = pd.Series(
            hours_since_rec, index=df.index, dtype="float64"
        )

    return pd.DataFrame(out_cols, index=df.index)


def compute_step_features(
    history_df: pd.DataFrame,
    row_t: pd.Series,
    manifest: SiteCapabilityManifest,
) -> dict[str, Any]:
    """Online single-step wrapper sharing the exact same causal logic as batch computation."""
    row_frame = row_t.to_frame().T
    row_frame.index = pd.DatetimeIndex([row_t.name], name="timestamp")
    combined = pd.concat([history_df, row_frame], axis=0)
    feats = compute_causal_features(combined, manifest)
    return feats.iloc[-1].to_dict()
