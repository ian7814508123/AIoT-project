"""Shared deterministic synthetic fixtures for CI tests (independent of private CSVs)."""

from __future__ import annotations

from datetime import timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from aiot_engine.contracts.schemas import (
    ChannelSpec,
    PhysicsConfig,
    SiteCapabilityManifest,
    SpatialPeerSpec,
)

TZ_TAIPEI = timezone(timedelta(hours=8))


def make_synthetic_tmr_df(hours: int = 600, seed: int = 0) -> pd.DataFrame:
    """Create a 25-day synthetic aquaculture TMR dataset with diurnal cycles."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2026-06-01T00:00:00+08:00", periods=hours, freq="1h", tz=TZ_TAIPEI)
    t = np.arange(hours, dtype=np.float64)
    diurnal = np.sin(2 * np.pi * t / 24.0)

    do_true = 4.5 + 0.8 * diurnal
    ph_true = 7.8 + 0.12 * diurnal
    temp = 29.0 + 1.5 * diurnal + rng.normal(0, 0.1, hours)

    df = pd.DataFrame(
        {
            "DO1 即時值": do_true + rng.normal(0, 0.06, hours),
            "DO2 即時值": do_true + rng.normal(0, 0.06, hours),
            "DO3 即時值": do_true + 0.35 + rng.normal(0, 0.06, hours),  # static factory offset!
            "DO1水溫": temp,
            "pH1 即時值": ph_true + rng.normal(0, 0.02, hours),
            "pH2 即時值": ph_true + rng.normal(0, 0.02, hours),
            "pH3 即時值": ph_true + rng.normal(0, 0.02, hours),
            "is_row_missing": False,
        },
        index=idx,
    )
    df.index.name = "timestamp"
    return df


@pytest.fixture
def tmr_manifest() -> SiteCapabilityManifest:
    return SiteCapabilityManifest(
        site_id="synth_c22",
        display_name="Synthetic C22 TMR",
        csv_filename="synth_c22.csv",
        calibration_end_timestamp="2026-06-15T23:00:00+08:00",
        min_calibration_days=10,
        has_tmr=True,
        tmr_groups={
            "DO": ["DO1 即時值", "DO2 即時值", "DO3 即時值"],
            "pH": ["pH1 即時值", "pH2 即時值", "pH3 即時值"],
        },
        channels=[
            ChannelSpec(name="DO1 即時值", min_value=0.0, max_value=25.0, scale_floor=0.05),
            ChannelSpec(name="DO2 即時值", min_value=0.0, max_value=25.0, scale_floor=0.05),
            ChannelSpec(name="DO3 即時值", min_value=0.0, max_value=25.0, scale_floor=0.05),
            ChannelSpec(name="DO1水溫", min_value=0.0, max_value=50.0, scale_floor=0.1),
            ChannelSpec(name="pH1 即時值", min_value=0.0, max_value=14.0, scale_floor=0.02),
            ChannelSpec(name="pH2 即時值", min_value=0.0, max_value=14.0, scale_floor=0.02),
            ChannelSpec(name="pH3 即時值", min_value=0.0, max_value=14.0, scale_floor=0.02),
        ],
    )


@pytest.fixture
def tmr_df() -> pd.DataFrame:
    return make_synthetic_tmr_df()


@pytest.fixture
def physics_manifest() -> SiteCapabilityManifest:
    return SiteCapabilityManifest(
        site_id="synth_syg",
        display_name="Synthetic SYG River",
        csv_filename="synth_syg.csv",
        calibration_end_timestamp="2026-01-15T23:00:00+08:00",
        min_calibration_days=10,
        has_tmr=False,
        physics_config=PhysicsConfig(
            do_channel="DO",
            temp_channel="水溫",
            do_sat_channel="DO飽和度",
        ),
        channels=[
            ChannelSpec(name="DO", min_value=0.0, max_value=25.0, scale_floor=0.05),
            ChannelSpec(name="水溫", min_value=0.0, max_value=45.0, scale_floor=0.1),
            ChannelSpec(name="DO飽和度", min_value=0.0, max_value=250.0, scale_floor=0.5),
        ],
    )


@pytest.fixture
def spatial_manifest() -> SiteCapabilityManifest:
    return SiteCapabilityManifest(
        site_id="synth_yc1",
        display_name="Synthetic YC1 Factory",
        csv_filename="synth_yc1.csv",
        calibration_end_timestamp="2026-06-15T23:00:00+08:00",
        min_calibration_days=10,
        has_tmr=False,
        spatial_peers=[
            SpatialPeerSpec(
                peer_site_id="synth_peer",
                csv_filename="synth_peer.csv",
                channel_map={"TEMP": "溫度"},
            )
        ],
        channels=[
            ChannelSpec(name="TEMP", min_value=0.0, max_value=55.0, scale_floor=0.1),
            ChannelSpec(name="TVOC(PID)", min_value=0.0, scale_floor=0.01),
        ],
    )


def write_utf16_tsv(df: pd.DataFrame, path: Path, prefix: str = "Site - ") -> None:
    """Helper to write a DataFrame in the private company's UTF-16LE + Tab format."""
    rows = []
    cols = [c for c in df.columns if c != "is_row_missing"]
    header = ["日期", "小時"] + [f"{prefix}{c}" for c in cols]
    rows.append("\t".join(header))
    for ts, r in df.iterrows():
        if bool(r.get("is_row_missing", False)):
            continue
        date_str = f"{ts.month}/{ts.day}/{ts.year}"
        vals = ["" if pd.isna(r[c]) else f"{r[c]:.4f}" for c in cols]
        rows.append("\t".join([date_str, str(ts.hour)] + vals))
    path.write_bytes(("\n".join(rows)).encode("utf-16"))
