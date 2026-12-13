"""Local ASGI API server (Starlette + Uvicorn + Pydantic) for JNC AIoT Ops Console.

Reads strictly from `configs/sites/*.yaml` and `outputs/<site_id>/`, and persists
operator verdicts to `outputs/feedback_log.jsonl` (append-only, last-write-wins).
"""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import ValidationError
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from aiot_engine.contracts.schemas import (
    PRECISION_DISCLAIMER,
    DecisionRecord,
    HitlFeedbackRecord,
    VerdictCode,
    load_manifest,
)

TZ_TAIPEI = timezone(timedelta(hours=8))


def _load_feedback_map(feedback_path: Path) -> dict[str, HitlFeedbackRecord]:
    latest: dict[str, HitlFeedbackRecord] = {}
    if not feedback_path.exists():
        return latest
    for ln in feedback_path.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        rec = HitlFeedbackRecord.model_validate_json(ln)
        latest[rec.decision_id] = rec
    return latest


def _append_feedback(feedback_path: Path, rec: HitlFeedbackRecord) -> None:
    feedback_path.parent.mkdir(parents=True, exist_ok=True)
    with feedback_path.open("a", encoding="utf-8") as fh:
        fh.write(rec.model_dump_json() + "\n")


def _load_decisions(site_dir: Path) -> list[DecisionRecord]:
    path = site_dir / "decisions.jsonl"
    if not path.exists():
        return []
    return [
        DecisionRecord.model_validate_json(ln)
        for ln in path.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]


def create_app(
    config_dir: Path = Path("configs/sites"),
    output_dir: Path = Path("outputs"),
    static_dir: Path | None = Path("console/dist"),
) -> Starlette:
    feedback_path = output_dir / "feedback_log.jsonl"
    trace_cache: dict[str, pd.DataFrame] = {}

    def _get_trace(site_id: str) -> pd.DataFrame | None:
        if site_id in trace_cache:
            return trace_cache[site_id]
        p = output_dir / site_id / "trust_trace.csv"
        if not p.exists():
            return None
        df = pd.read_csv(p)
        trace_cache[site_id] = df
        return df

    async def health(_request: Request) -> JSONResponse:
        return JSONResponse(
            {
                "status": "ok",
                "mode": "offline_causal_replay",
                "plc_write_enabled": False,
                "precision_disclaimer": PRECISION_DISCLAIMER,
            }
        )

    async def list_sites(_request: Request) -> JSONResponse:
        fb_map = _load_feedback_map(feedback_path)
        manifests = {}
        if config_dir.exists():
            for yml in sorted(config_dir.glob("*.yaml")):
                m = load_manifest(yml)
                manifests[m.site_id] = m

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
            decisions = _load_decisions(sdir)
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
            trace_df = _get_trace(sid)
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

        return JSONResponse(
            {
                "sites": sites_payload,
                "total_reviewed": len(fb_map),
                "precision_disclaimer": PRECISION_DISCLAIMER,
                "plc_write_enabled": False,
            }
        )

    async def get_decisions(request: Request) -> JSONResponse:
        sid = request.path_params["site_id"]
        sdir = output_dir / sid
        if not sdir.exists():
            return JSONResponse({"error": f"Unknown site: {sid}"}, status_code=404)
        fb_map = _load_feedback_map(feedback_path)
        decisions = _load_decisions(sdir)
        items = []
        for d in decisions:
            row = d.model_dump()
            fb = fb_map.get(d.decision_id)
            row["feedback"] = fb.model_dump() if fb else None
            items.append(row)
        return JSONResponse({"site_id": sid, "count": len(items), "decisions": items})

    async def get_trace(request: Request) -> JSONResponse:
        sid = request.path_params["site_id"]
        trace_df = _get_trace(sid)
        if trace_df is None:
            return JSONResponse({"error": f"No trust_trace.csv for {sid}"}, status_code=404)

        ch_param = request.query_params.get("channels", "")
        channels = [c.strip() for c in ch_param.split(",") if c.strip()]
        start_ts = request.query_params.get("start")
        end_ts = request.query_params.get("end")

        sub = trace_df
        if channels:
            sub = sub[sub["channel"].isin(channels)]
        if start_ts:
            sub = sub[sub["timestamp"] >= start_ts]
        if end_ts:
            sub = sub[sub["timestamp"] <= end_ts]

        # Replace NaN/Inf with None for strict RFC-8259 JSON compliance
        clean = [
            {k: (None if pd.isna(v) else v) for k, v in row.items()}
            for row in sub.to_dict(orient="records")
        ]
        return JSONResponse({"site_id": sid, "count": len(clean), "rows": clean})

    async def list_feedback(_request: Request) -> JSONResponse:
        fb_map = _load_feedback_map(feedback_path)
        return JSONResponse(
            {
                "total_reviewed": len(fb_map),
                "records": [r.model_dump() for r in fb_map.values()],
            }
        )

    async def post_feedback(request: Request) -> JSONResponse:
        try:
            body = await request.json()
            rec = HitlFeedbackRecord(
                decision_id=str(body["decision_id"]),
                site_id=str(body["site_id"]),
                reviewed_at=datetime.now(TZ_TAIPEI).isoformat(timespec="seconds"),
                verdict_code=VerdictCode(body["verdict_code"]),
                note=str(body.get("note", "")),
            )
        except (KeyError, ValueError, ValidationError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

        _append_feedback(feedback_path, rec)
        fb_map = _load_feedback_map(feedback_path)
        return JSONResponse(
            {
                "saved": rec.model_dump(),
                "total_reviewed": len(fb_map),
            },
            status_code=201,
        )

    async def export_feedback_csv(_request: Request) -> Response:
        fb_map = _load_feedback_map(feedback_path)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["decision_id", "site_id", "reviewed_at", "verdict_code", "note"])
        for r in fb_map.values():
            writer.writerow([r.decision_id, r.site_id, r.reviewed_at, r.verdict_code.value, r.note])
        payload = ("\ufeff" + buf.getvalue()).encode("utf-8")
        return Response(
            content=payload,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="hitl_feedback_log.csv"'},
        )

    routes: list[Any] = [
        Route("/api/health", health, methods=["GET"]),
        Route("/api/sites", list_sites, methods=["GET"]),
        Route("/api/sites/{site_id}/decisions", get_decisions, methods=["GET"]),
        Route("/api/sites/{site_id}/trace", get_trace, methods=["GET"]),
        Route("/api/feedback", list_feedback, methods=["GET"]),
        Route("/api/feedback", post_feedback, methods=["POST"]),
        Route("/api/feedback/export.csv", export_feedback_csv, methods=["GET"]),
    ]

    if static_dir is not None and static_dir.exists():
        routes.append(Mount("/", app=StaticFiles(directory=str(static_dir), html=True), name="ui"))

    middleware = [
        Middleware(
            CORSMiddleware,
            allow_origins=["http://127.0.0.1:5173", "http://localhost:5173", "http://127.0.0.1:8000"],
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["*"],
        )
    ]
    return Starlette(routes=routes, middleware=middleware)
