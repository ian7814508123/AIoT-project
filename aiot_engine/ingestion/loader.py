"""Heterogeneous CSV ingestion and strictly causal +08:00 hourly grid alignment."""

from __future__ import annotations

import codecs
import csv
import io
from datetime import timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from aiot_engine.contracts.schemas import SchemaValidationError, SiteCapabilityManifest

TZ_TAIPEI = timezone(timedelta(hours=8))


def _detect_encoding(raw_bytes: bytes) -> str:
    if raw_bytes.startswith(codecs.BOM_UTF16_LE) or raw_bytes.startswith(codecs.BOM_UTF16_BE):
        return "utf-16"
    if raw_bytes.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"
    return "utf-8"


def _detect_delimiter(header_line: str) -> str:
    if "\t" in header_line:
        return "\t"
    try:
        dialect = csv.Sniffer().sniff(header_line, delimiters=",\t;")
        return dialect.delimiter
    except csv.Error:
        return ","


def _normalize_col_name(col: str) -> str:
    clean = col.strip()
    if clean in ("日期", "小時", "timestamp"):
        return clean
    if " - " in clean:
        return clean.split(" - ")[-1].strip()
    return clean


def _parse_date_hour(date_val: Any, hour_val: Any) -> pd.Timestamp:
    d_str = str(date_val).strip()
    h_int = int(float(str(hour_val).strip()))
    parts = d_str.replace("-", "/").split("/")
    if len(parts) != 3:
        raise SchemaValidationError(f"Unrecognized date format: {d_str!r}")
    if len(parts[0]) == 4:
        year, month, day = int(parts[0]), int(parts[1]), int(parts[2])
    else:
        month, day, year = int(parts[0]), int(parts[1]), int(parts[2])
    base = pd.Timestamp(year=year, month=month, day=day, tz=TZ_TAIPEI)
    return base + pd.Timedelta(hours=h_int)


def load_site_csv(
    path: str | Path,
    manifest: SiteCapabilityManifest,
    required_channels: list[str] | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load a raw AIoT CSV, strip metadata headers, validate schema, and align to +08:00 hourly grid.

    Returns:
        (grid_df, audit_info) where grid_df has DatetimeIndex (+08:00, freq='1h'),
        float64 columns for requested channels, and boolean column `is_row_missing`.
    """
    p = Path(path)
    if not p.exists():
        raise SchemaValidationError(f"CSV file not found: {p}")

    raw_bytes = p.read_bytes()
    encoding = _detect_encoding(raw_bytes)
    text = raw_bytes.decode(encoding, errors="strict")
    lines = text.splitlines()
    if not lines:
        raise SchemaValidationError(f"CSV file is empty: {p}")

    header_idx: int | None = None
    for i, line in enumerate(lines[:15]):
        if ("日期" in line and "小時" in line) or line.strip().startswith("timestamp"):
            header_idx = i
            break
    if header_idx is None:
        raise SchemaValidationError(f"Could not locate header row ('日期'/'小時' or 'timestamp') in {p}")

    metadata_rows = lines[:header_idx]
    header_line = lines[header_idx]
    delimiter = _detect_delimiter(header_line)

    body_text = "\n".join(lines[header_idx:])
    raw_df = pd.read_csv(io.StringIO(body_text), sep=delimiter, dtype=str, keep_default_na=True)
    raw_df.columns = [_normalize_col_name(c) for c in raw_df.columns]

    if "timestamp" in raw_df.columns:
        ts_series = pd.to_datetime(raw_df["timestamp"], utc=False)
        if ts_series.dt.tz is None:
            ts_series = ts_series.dt.tz_localize(TZ_TAIPEI)
        else:
            ts_series = ts_series.dt.tz_convert(TZ_TAIPEI)
        # Backward causal binning (t-1h, t] for any non-hourly timestamp
        ts_series = ts_series.dt.ceil("h")
    else:
        if "日期" not in raw_df.columns or "小時" not in raw_df.columns:
            raise SchemaValidationError(f"Missing '日期' or '小時' columns in {p}")
        valid_mask = raw_df["日期"].notna() & raw_df["小時"].notna()
        raw_df = raw_df.loc[valid_mask].copy()
        ts_series = pd.Series(
            [_parse_date_hour(d, h) for d, h in zip(raw_df["日期"], raw_df["小時"], strict=True)],
            index=raw_df.index,
        )

    raw_df = raw_df.copy()
    raw_df["_ts"] = ts_series
    raw_df = raw_df.sort_values("_ts", kind="mergesort")

    dup_mask = raw_df["_ts"].duplicated(keep="last")
    dup_timestamps = [ts.isoformat() for ts in raw_df.loc[dup_mask, "_ts"].tolist()]
    if dup_mask.any():
        raw_df = raw_df.loc[~dup_mask].copy()

    target_channels = required_channels if required_channels is not None else manifest.channel_names
    missing_cols = [c for c in target_channels if c not in raw_df.columns]
    if missing_cols:
        raise SchemaValidationError(
            f"Missing required channels in {p.name}: {missing_cols}"
        )

    raw_df = raw_df.set_index("_ts")
    raw_df.index.name = "timestamp"

    full_index = pd.date_range(
        start=raw_df.index.min(),
        end=raw_df.index.max(),
        freq="1h",
        tz=TZ_TAIPEI,
        name="timestamp",
    )

    present_index = raw_df.index
    grid_df = raw_df[target_channels].reindex(full_index)
    for col in target_channels:
        grid_df[col] = pd.to_numeric(grid_df[col], errors="coerce").astype("float64")
    grid_df["is_row_missing"] = ~full_index.isin(present_index)

    audit: dict[str, Any] = {
        "file": p.name,
        "encoding": encoding,
        "delimiter": repr(delimiter),
        "metadata_rows_skipped": len(metadata_rows),
        "raw_row_count": int(len(present_index)),
        "grid_row_count": int(len(full_index)),
        "missing_row_count": int(grid_df["is_row_missing"].sum()),
        "duplicate_timestamp_count": len(dup_timestamps),
        "duplicate_timestamps_sample": dup_timestamps[:10],
        "start_timestamp": full_index.min().isoformat(),
        "end_timestamp": full_index.max().isoformat(),
    }
    return grid_df, audit
