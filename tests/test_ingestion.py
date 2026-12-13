"""Phase 1 ingestion & schema validation unit tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from aiot_engine.contracts.schemas import (
    ChannelSpec,
    SchemaValidationError,
    SiteCapabilityManifest,
)
from aiot_engine.ingestion.loader import load_site_csv


def _mini_manifest() -> SiteCapabilityManifest:
    return SiteCapabilityManifest(
        site_id="mini",
        display_name="Mini",
        csv_filename="mini.csv",
        calibration_end_timestamp="2026-06-15T23:00:00+08:00",
        channels=[
            ChannelSpec(name="TEMP"),
            ChannelSpec(name="RH"),
        ],
    )


def test_load_utf16_tsv_with_metadata_and_duplicates(tmp_path: Path) -> None:
    content = "\n".join(
        [
            "HH\t\t4\t4",
            "HI\t\t3\t3",
            "日期\t小時\t測試站 - TEMP\t測試站 - RH",
            "6/1/2026\t0\t25.0\t70.0",
            "6/1/2026\t0\t25.5\t71.0",  # duplicate timestamp -> keep last + audit
            "6/1/2026\t2\t26.0\t72.0",  # 01:00 missing -> continuous grid
        ]
    )
    f = tmp_path / "mini.csv"
    f.write_bytes(content.encode("utf-16"))

    df, audit = load_site_csv(f, _mini_manifest())
    assert audit["metadata_rows_skipped"] == 2
    assert audit["duplicate_timestamp_count"] == 1
    assert audit["grid_row_count"] == 3
    assert audit["missing_row_count"] == 1
    assert df.iloc[0]["TEMP"] == pytest.approx(25.5)
    assert bool(df.iloc[1]["is_row_missing"]) is True
    assert df.index[0].isoformat() == "2026-06-01T00:00:00+08:00"


def test_load_utf8_sig_csv_and_missing_column_raises(tmp_path: Path) -> None:
    content = "\n".join(
        [
            "日期,小時,站A - TEMP",
            "2026/06/01,08,28.1",
        ]
    )
    f = tmp_path / "bad.csv"
    f.write_bytes(content.encode("utf-8-sig"))

    with pytest.raises(SchemaValidationError, match="Missing required channels"):
        load_site_csv(f, _mini_manifest())
