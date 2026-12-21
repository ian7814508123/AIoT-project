"""API tests for JNC AIoT Ops Console backend (direct ASGI invocation, zero extra deps)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd
import yaml
from conftest import write_utf16_tsv

from aiot_engine.api.server import create_app
from aiot_engine.api.static_export import export_static_bundle
from aiot_engine.cli import execute_site
from aiot_engine.contracts.schemas import SiteCapabilityManifest


def _asgi_request(
    app,
    method: str,
    path: str,
    params: dict[str, str] | None = None,
    json_body: dict | None = None,
) -> tuple[int, bytes]:
    body_bytes = json.dumps(json_body).encode("utf-8") if json_body is not None else b""
    qs = urlencode(params).encode("utf-8") if params else b""
    headers = [(b"content-type", b"application/json")] if json_body is not None else []

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("utf-8"),
        "query_string": qs,
        "headers": headers,
        "client": ("127.0.0.1", 12345),
        "server": ("127.0.0.1", 8000),
    }

    sent_body = False
    status_code = 500
    chunks: list[bytes] = []

    async def receive() -> dict:
        nonlocal sent_body
        if not sent_body:
            sent_body = True
            return {"type": "http.request", "body": body_bytes, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(msg: dict) -> None:
        nonlocal status_code
        if msg["type"] == "http.response.start":
            status_code = msg["status"]
        elif msg["type"] == "http.response.body":
            chunks.append(msg.get("body", b""))

    asyncio.run(app(scope, receive, send))
    return status_code, b"".join(chunks)


def test_api_sites_decisions_trace_and_feedback_roundtrip(
    tmr_df: pd.DataFrame,
    tmr_manifest: SiteCapabilityManifest,
    tmp_path: Path,
) -> None:
    cfg_dir = tmp_path / "configs"
    data_dir = tmp_path / "data"
    out_dir = tmp_path / "outputs"
    cfg_dir.mkdir()
    data_dir.mkdir()

    df = tmr_df.copy()
    df.iloc[350:356, df.columns.get_loc("DO3 即時值")] = 0.0
    write_utf16_tsv(df, data_dir / tmr_manifest.csv_filename)
    cfg_path = cfg_dir / f"{tmr_manifest.site_id}.yaml"
    cfg_path.write_text(
        yaml.safe_dump(tmr_manifest.model_dump(mode="json"), allow_unicode=True),
        encoding="utf-8",
    )

    execute_site(cfg_path, data_dir, out_dir, seeds=[0, 1])
    app = create_app(config_dir=cfg_dir, output_dir=out_dir, static_dir=None)

    st, raw = _asgi_request(app, "GET", "/api/health")
    assert st == 200
    assert json.loads(raw)["plc_write_enabled"] is False

    st, raw = _asgi_request(app, "GET", "/api/sites")
    assert st == 200
    body = json.loads(raw)
    assert body["total_reviewed"] == 0
    assert len(body["sites"]) == 1
    assert body["sites"][0]["decision_count"] >= 1

    st, raw = _asgi_request(app, "GET", f"/api/sites/{tmr_manifest.site_id}/decisions")
    assert st == 200
    first_dec = json.loads(raw)["decisions"][0]
    assert "magnitude" not in first_dec
    assert first_dec["plc_write_enabled"] is False

    st, raw = _asgi_request(
        app,
        "GET",
        f"/api/sites/{tmr_manifest.site_id}/trace",
        params={
            "channels": "DO3 即時值",
            "start": first_dec["evidence_snapshot"]["window_start"],
            "end": first_dec["timestamp"],
        },
    )
    assert st == 200
    assert json.loads(raw)["count"] > 0

    st, raw = _asgi_request(
        app,
        "POST",
        "/api/feedback",
        json_body={
            "decision_id": first_dec["decision_id"],
            "site_id": tmr_manifest.site_id,
            "verdict_code": "SENSOR_FAULT",
            "note": "探頭歸零確認",
        },
    )
    assert st == 201
    assert json.loads(raw)["total_reviewed"] == 1

    st, raw = _asgi_request(app, "GET", "/api/feedback/export.csv")
    assert st == 200
    assert "SENSOR_FAULT" in raw.decode("utf-8-sig")

    # Verify static export produces schema-identical JSON & compact trace bundle
    static_out = tmp_path / "static_data"
    summary = export_static_bundle(config_dir=cfg_dir, output_dir=out_dir, out_dir=static_out)
    assert summary["site_count"] == 1

    sites_json = json.loads((static_out / "sites.json").read_text(encoding="utf-8"))
    assert sites_json["total_reviewed"] == 1
    assert sites_json["sites"][0]["site_id"] == tmr_manifest.site_id
    assert sites_json["sites"][0]["reviewed_count"] == 1

    dec_json = json.loads(
        (static_out / "sites" / tmr_manifest.site_id / "decisions.json").read_text(encoding="utf-8")
    )
    assert dec_json["count"] >= 1
    assert dec_json["decisions"][0]["feedback"]["verdict_code"] == "SENSOR_FAULT"

    trace_json = json.loads(
        (static_out / "sites" / tmr_manifest.site_id / "trace.json").read_text(encoding="utf-8")
    )
    assert len(trace_json["timestamps"]) > 0
    assert "DO3 即時值" in trace_json["channels"]
    assert len(trace_json["channels"]["DO3 即時值"]["raw"]) == len(trace_json["timestamps"])

