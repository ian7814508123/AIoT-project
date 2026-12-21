"""Static snapshot exporter & shared read-only payload builders for JNC AIoT Ops Console.

Generates compact, RFC-8259-compliant JSON bundles under `console/public/data/` so the
React console can run as a 100% static site (e.g. GitHub Pages) while staying schema-
identical to the live Starlette API (`aiot_engine/api/server.py`).
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from aiot_engine.contracts.schemas import (
    PRECISION_DISCLAIMER,
    DecisionRecord,
    HitlFeedbackRecord,
    load_manifest,
)


def load_feedback_map(feedback_path: Path) -> dict[str, HitlFeedbackRecord]:
    """Load append-only HITL feedback log using last-write-wins semantics."""
    latest: dict[str, HitlFeedbackRecord] = {}
    if not feedback_path.exists():
        return latest
    for ln in feedback_path.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        rec = HitlFeedbackRecord.model_validate_json(ln)
        latest[rec.decision_id] = rec
    return latest


def load_decisions(site_dir: Path) -> list[DecisionRecord]:
    """Load and validate all DecisionRecord entries for a site."""
    path = site_dir / "decisions.jsonl"
    if not path.exists():
        return []
    return [
        DecisionRecord.model_validate_json(ln)
        for ln in path.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]


def build_sites_payload(
    config_dir: Path,
    output_dir: Path,
    trace_loader: Callable[[str], pd.DataFrame | None] | None = None,
) -> dict[str, Any]:
    """Build the `/api/sites` and `sites.json` payload."""
    fb_map = load_feedback_map(output_dir / "feedback_log.jsonl")
    manifests = {}
    if config_dir.exists():
        for yml in sorted(config_dir.glob("*.yaml")):
            m = load_manifest(yml)
            manifests[m.site_id] = m

    def _default_trace_loader(sid: str) -> pd.DataFrame | None:
        p = output_dir / sid / "trust_trace.csv"
        if not p.exists():
            return None
        return pd.read_csv(p)

    get_trace = trace_loader or _default_trace_loader

    sites_payload: list[dict[str, Any]] = []
    site_ids = sorted(
        set(manifests.keys())
        | (
            {p.name for p in output_dir.iterdir() if p.is_dir()}
            if output_dir.exists()
            else set()
        )
    )
    for sid in site_ids:
        m = manifests.get(sid)
        sdir = output_dir / sid
        decisions = load_decisions(sdir)
        audit = (
            json.loads((sdir / "ingestion_audit.json").read_text(encoding="utf-8"))
            if (sdir / "ingestion_audit.json").exists()
            else None
        )
        ev_sum = (
            json.loads((sdir / "eval_summary.json").read_text(encoding="utf-8"))
            if (sdir / "eval_summary.json").exists()
            else None
        )
        trace_df = get_trace(sid)
        mode_counts = (
            trace_df["source_mode"].value_counts().to_dict() if trace_df is not None else {}
        )
        site_fb_count = sum(1 for d in decisions if d.decision_id in fb_map)

        sites_payload.append(
            {
                "site_id": sid,
                "display_name": m.display_name if m else sid,
                "csv_filename": m.csv_filename if m else "",
                "max_confidence_tier": m.max_confidence_tier.value if m else "LOW_RELATIVE",
                "has_tmr": m.has_tmr if m else False,
                "has_physics": (m.physics_config is not None) if m else False,
                "has_spatial_peers": (len(m.spatial_peers) > 0) if m else False,
                "has_telemetry": bool(m and m.telemetry_reboot_channel),
                "skip_benchmark": m.skip_benchmark if m else False,
                "calibration_end_timestamp": m.calibration_end_timestamp if m else "",
                "alarm_budget_per_week": m.alarm_budget_per_week if m else 2.0,
                "unverified_assumptions": m.unverified_assumptions if m else [],
                "decision_count": len(decisions),
                "auto_degrade_count": sum(
                    1 for d in decisions if d.safety_route.value == "INFO_AUTO_DEGRADE"
                ),
                "fallback_count": sum(
                    1 for d in decisions if d.safety_route.value == "FALLBACK_SAFE"
                ),
                "hitl_count": sum(
                    1 for d in decisions if d.safety_route.value == "HITL_CONFIRM"
                ),
                "reviewed_count": site_fb_count,
                "source_mode_counts": mode_counts,
                "ingestion_audit": audit,
                "eval_summary": ev_sum,
            }
        )

    return {
        "sites": sites_payload,
        "total_reviewed": len(fb_map),
        "precision_disclaimer": PRECISION_DISCLAIMER,
        "plc_write_enabled": False,
    }


def build_decisions_payload(
    site_id: str,
    output_dir: Path,
    fb_map: dict[str, HitlFeedbackRecord] | None = None,
) -> dict[str, Any]:
    """Build the `/api/sites/{site_id}/decisions` and `decisions.json` payload."""
    sdir = output_dir / site_id
    if fb_map is None:
        fb_map = load_feedback_map(output_dir / "feedback_log.jsonl")
    decisions = load_decisions(sdir)
    items = []
    for d in decisions:
        row = d.model_dump()
        fb = fb_map.get(d.decision_id)
        row["feedback"] = fb.model_dump() if fb else None
        items.append(row)
    return {"site_id": site_id, "count": len(items), "decisions": items}


def _clean_float(val: Any, ndigits: int = 4) -> float | None:
    if val is None or pd.isna(val):
        return None
    f = float(val)
    if not math.isfinite(f):
        return None
    return round(f, ndigits)


def build_compact_trace_payload(trace_df: pd.DataFrame, site_id: str) -> dict[str, Any]:
    """Pack `trust_trace.csv` into a compact columnar JSON with only chart-required fields.

    `EvidenceChart.jsx` consumes only `timestamp`, `channel`, `raw_value`, and `baseline`.
    Sharing a single sorted `timestamps` index eliminates redundant timestamp strings and
    reduces static payload size by ~85% before CDN gzip compression.
    """
    if trace_df.empty:
        return {"site_id": site_id, "timestamps": [], "channels": {}}

    timestamps = sorted(trace_df["timestamp"].dropna().astype(str).unique().tolist())
    ts_to_idx = {ts: idx for idx, ts in enumerate(timestamps)}
    n = len(timestamps)

    channels_out: dict[str, dict[str, list[float | None]]] = {}
    for ch, grp in trace_df.groupby("channel", sort=True):
        raw_arr: list[float | None] = [None] * n
        base_arr: list[float | None] = [None] * n
        ts_col = grp["timestamp"].astype(str).tolist()
        raw_col = grp["raw_value"].tolist()
        base_col = grp["baseline"].tolist() if "baseline" in grp.columns else [None] * len(ts_col)
        for ts, rv, bv in zip(ts_col, raw_col, base_col, strict=True):
            idx = ts_to_idx.get(ts)
            if idx is None:
                continue
            raw_arr[idx] = _clean_float(rv)
            base_arr[idx] = _clean_float(bv)
        channels_out[str(ch)] = {"raw": raw_arr, "baseline": base_arr}

    return {
        "site_id": site_id,
        "timestamps": timestamps,
        "channels": channels_out,
    }


def _write_json(path: Path, payload: Any) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    path.write_text(text, encoding="utf-8")
    return len(text.encode("utf-8"))


def export_static_bundle(
    config_dir: Path = Path("configs/sites"),
    output_dir: Path = Path("outputs"),
    out_dir: Path = Path("console/public/data"),
) -> dict[str, Any]:
    """Export all console data into a static directory ready for GitHub Pages."""
    sites_out_root = out_dir / "sites"
    if sites_out_root.exists():
        shutil.rmtree(sites_out_root)
    out_dir.mkdir(parents=True, exist_ok=True)

    trace_cache: dict[str, pd.DataFrame | None] = {}

    def _get_trace(sid: str) -> pd.DataFrame | None:
        if sid not in trace_cache:
            p = output_dir / sid / "trust_trace.csv"
            trace_cache[sid] = pd.read_csv(p) if p.exists() else None
        return trace_cache[sid]

    sites_payload = build_sites_payload(config_dir, output_dir, trace_loader=_get_trace)
    fb_map = load_feedback_map(output_dir / "feedback_log.jsonl")
    fb_seed_payload = {
        "total_reviewed": len(fb_map),
        "records": [r.model_dump() for r in fb_map.values()],
    }

    total_bytes = 0
    total_bytes += _write_json(out_dir / "sites.json", sites_payload)
    total_bytes += _write_json(out_dir / "feedback_seed.json", fb_seed_payload)

    per_site_stats: list[dict[str, Any]] = []
    for site in sites_payload["sites"]:
        sid = site["site_id"]
        site_dir = sites_out_root / sid
        dec_payload = build_decisions_payload(sid, output_dir, fb_map=fb_map)
        dec_bytes = _write_json(site_dir / "decisions.json", dec_payload)
        total_bytes += dec_bytes

        trace_df = _get_trace(sid)
        trace_bytes = 0
        if trace_df is not None:
            trace_payload = build_compact_trace_payload(trace_df, sid)
            trace_bytes = _write_json(site_dir / "trace.json", trace_payload)
            total_bytes += trace_bytes

        per_site_stats.append(
            {
                "site_id": sid,
                "decisions": dec_payload["count"],
                "decisions_bytes": dec_bytes,
                "trace_bytes": trace_bytes,
            }
        )

    return {
        "out_dir": str(out_dir),
        "site_count": len(per_site_stats),
        "total_bytes": total_bytes,
        "sites": per_site_stats,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="aiot-export-static",
        description="Export static JSON bundle for JNC AIoT Ops Console (GitHub Pages).",
    )
    parser.add_argument("--config-dir", default="configs/sites", help="Directory of site YAML files")
    parser.add_argument("--output-dir", default="outputs", help="Root outputs directory")
    parser.add_argument(
        "--out-dir",
        default="console/public/data",
        help="Target directory for static JSON data bundle",
    )
    args = parser.parse_args(argv)
    summary = export_static_bundle(
        config_dir=Path(args.config_dir),
        output_dir=Path(args.output_dir),
        out_dir=Path(args.out_dir),
    )
    print(
        f"Exported {summary['site_count']} sites -> {summary['out_dir']} "
        f"({summary['total_bytes'] / 1024:.1f} KB total)"
    )
    for st in summary["sites"]:
        print(
            f"  - {st['site_id']}: {st['decisions']} decisions "
            f"(decisions={st['decisions_bytes'] / 1024:.1f} KB, "
            f"trace={st['trace_bytes'] / 1024:.1f} KB)"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
