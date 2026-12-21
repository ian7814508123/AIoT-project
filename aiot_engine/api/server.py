"""Local ASGI API server (Starlette + Uvicorn + Pydantic) for JNC AIoT Ops Console.

Reads strictly from `configs/sites/*.yaml` and `outputs/<site_id>/`, and persists
operator verdicts to `outputs/feedback_log.jsonl` (append-only, last-write-wins).
"""

from __future__ import annotations

import csv
import io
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

from aiot_engine.api.static_export import (
    build_decisions_payload,
    build_sites_payload,
    load_feedback_map,
)
from aiot_engine.contracts.schemas import (
    PRECISION_DISCLAIMER,
    HitlFeedbackRecord,
    VerdictCode,
)

TZ_TAIPEI = timezone(timedelta(hours=8))


def _append_feedback(feedback_path: Path, rec: HitlFeedbackRecord) -> None:
    feedback_path.parent.mkdir(parents=True, exist_ok=True)
    with feedback_path.open("a", encoding="utf-8") as fh:
        fh.write(rec.model_dump_json() + "\n")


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
        return JSONResponse(build_sites_payload(config_dir, output_dir, trace_loader=_get_trace))

    async def get_decisions(request: Request) -> JSONResponse:
        sid = request.path_params["site_id"]
        sdir = output_dir / sid
        if not sdir.exists():
            return JSONResponse({"error": f"Unknown site: {sid}"}, status_code=404)
        return JSONResponse(build_decisions_payload(sid, output_dir))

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
        fb_map = load_feedback_map(feedback_path)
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
        fb_map = load_feedback_map(feedback_path)
        return JSONResponse(
            {
                "saved": rec.model_dump(),
                "total_reviewed": len(fb_map),
            },
            status_code=201,
        )

    async def export_feedback_csv(_request: Request) -> Response:
        fb_map = load_feedback_map(feedback_path)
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
