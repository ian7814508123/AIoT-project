"""Single-entry argparse CLI for JNC AIoT Phase 1 Re-baselining."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from aiot_engine.causal_features.pipeline import compute_causal_features
from aiot_engine.contracts.schemas import DecisionRecord, load_manifest
from aiot_engine.decision.router import DecisionRouter
from aiot_engine.diagnosis.engine import DiagnosisEngine
from aiot_engine.evaluation.benchmark import run_benchmark
from aiot_engine.ingestion.loader import load_site_csv
from aiot_engine.trust.engine import run_trust_stage


def execute_site(
    config_path: Path,
    data_dir: Path,
    output_dir: Path,
    seeds: list[int] | None = None,
) -> Path:
    manifest = load_manifest(config_path)
    site_out = output_dir / manifest.site_id
    site_out.mkdir(parents=True, exist_ok=True)

    df, audit = load_site_csv(data_dir / manifest.csv_filename, manifest)

    # Optional spatial peer loading (for side-by-side audit comparison only, never substitution)
    peer_dfs: dict[str, pd.DataFrame] = {}
    for sp in manifest.spatial_peers:
        p_path = data_dir / sp.csv_filename
        if p_path.exists():
            peer_cols = list(set(sp.channel_map.values()))
            p_df, _ = load_site_csv(p_path, manifest, required_channels=peer_cols)
            peer_dfs[sp.peer_site_id] = p_df

    features_df = compute_causal_features(df, manifest)
    trust_df, stage_a_events = run_trust_stage(df, features_df, manifest)

    diag = DiagnosisEngine(manifest)
    diag.fit_calibration(df, trust_df)
    stage_b_events = diag.diagnose(df, trust_df, peer_dfs=peer_dfs)

    decisions = DecisionRouter(manifest).route(stage_a_events + stage_b_events)

    # Write per-site isolated outputs
    (site_out / "ingestion_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    trust_df.to_csv(site_out / "trust_trace.csv", index=False, encoding="utf-8")
    with (site_out / "decisions.jsonl").open("w", encoding="utf-8") as fh:
        for d in decisions:
            fh.write(d.model_dump_json() + "\n")

    if manifest.skip_benchmark:
        skip_summary = {
            "site_id": manifest.site_id,
            "calibration_end_timestamp": manifest.calibration_end_timestamp,
            "alarm_budget_per_week": manifest.alarm_budget_per_week,
            "skipped": True,
            "skipped_reason": "有效連續觀測時數不足（短資料集／高斷線率），依 Phase 1 規範不進行無統計效力之 20-seed 合成評測",
            "seeds": [],
            "results": {},
        }
        (site_out / "eval_summary.json").write_text(
            json.dumps(skip_summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (site_out / "eval_report.md").write_text(
            f"# Evaluation Report — `{manifest.site_id}`\n\n> {skip_summary['skipped_reason']}\n",
            encoding="utf-8",
        )
    else:
        run_benchmark(df, manifest, seeds=seeds, output_dir=site_out)
    return site_out


def verify_outputs(output_dir: Path) -> int:
    """Verify per-site outputs exist, validate every DecisionRecord, and check 20-seed summary."""
    if not output_dir.exists():
        print(f"ERROR: Output directory does not exist: {output_dir}")
        return 1

    site_dirs = [p for p in sorted(output_dir.iterdir()) if p.is_dir()]
    if not site_dirs:
        print(f"ERROR: No site output directories found under {output_dir}")
        return 1

    required = ("decisions.jsonl", "trust_trace.csv", "ingestion_audit.json", "eval_summary.json", "eval_report.md")
    for sdir in site_dirs:
        for fname in required:
            if not (sdir / fname).exists():
                print(f"ERROR: Missing {fname} in {sdir}")
                return 1
        # Validate every DecisionRecord line against Pydantic contract
        dec_lines = [ln for ln in (sdir / "decisions.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
        for idx, ln in enumerate(dec_lines, start=1):
            rec = DecisionRecord.model_validate_json(ln)
            if rec.plc_write_enabled is not False:
                print(f"ERROR: plc_write_enabled violated in {sdir}/decisions.jsonl line {idx}")
                return 1
        ev_sum = json.loads((sdir / "eval_summary.json").read_text(encoding="utf-8"))
        if not ev_sum.get("skipped", False) and len(ev_sum.get("seeds", [])) < 1:
            print(f"ERROR: Empty seeds in {sdir}/eval_summary.json")
            return 1
        seed_info = (
            "skipped (short/sparse site)"
            if ev_sum.get("skipped")
            else f"{len(ev_sum['seeds'])} seeds verified"
        )
        print(f"OK: {sdir.name} ({len(dec_lines)} decisions, {seed_info})")

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aiot-engine",
        description="JNC AIoT Phase 1: Causal Explainable Diagnosis & Safety Decision Router",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_site = sub.add_parser("run-site", help="Run causal replay and benchmark for a single site")
    p_site.add_argument("--config", required=True, help="Path to site YAML manifest")
    p_site.add_argument("--data-dir", required=True, help="Directory containing site CSV files")
    p_site.add_argument("--output-dir", default="outputs", help="Root output directory")
    p_site.add_argument("--seeds", type=int, default=20, help="Number of benchmark seeds")

    p_all = sub.add_parser("run-all", help="Run all configured sites and benchmarks")
    p_all.add_argument("--config-dir", default="configs/sites", help="Directory of site YAML files")
    p_all.add_argument("--data-dir", required=True, help="Directory containing site CSV files")
    p_all.add_argument("--output-dir", default="outputs", help="Root output directory")
    p_all.add_argument("--seeds", type=int, default=20, help="Number of benchmark seeds")

    p_ver = sub.add_parser("verify-outputs", help="Verify generated output files and schemas")
    p_ver.add_argument("--output-dir", default="outputs", help="Root output directory")

    p_srv = sub.add_parser("serve", help="Start local JNC AIoT Ops Console API & UI (127.0.0.1)")
    p_srv.add_argument("--config-dir", default="configs/sites", help="Directory of site YAML files")
    p_srv.add_argument("--output-dir", default="outputs", help="Root output directory")
    p_srv.add_argument("--static-dir", default="console/dist", help="Built React static directory")
    p_srv.add_argument("--host", default="127.0.0.1", help="Bind address (default 127.0.0.1)")
    p_srv.add_argument("--port", type=int, default=8000, help="Bind port (default 8000)")

    p_exp = sub.add_parser(
        "export-static",
        help="Export compact static JSON data bundle for GitHub Pages / static hosting",
    )
    p_exp.add_argument("--config-dir", default="configs/sites", help="Directory of site YAML files")
    p_exp.add_argument("--output-dir", default="outputs", help="Root output directory")
    p_exp.add_argument(
        "--out-dir",
        default="console/public/data",
        help="Target directory for static JSON data bundle",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "run-site":
        out = execute_site(
            Path(args.config),
            Path(args.data_dir),
            Path(args.output_dir),
            seeds=list(range(args.seeds)),
        )
        print(f"Completed site run -> {out}")
        return 0

    if args.command == "run-all":
        cfg_dir = Path(args.config_dir)
        cfgs = sorted(cfg_dir.glob("*.yaml"))
        if not cfgs:
            print(f"ERROR: No YAML manifests found in {cfg_dir}")
            return 1
        for cfg in cfgs:
            out = execute_site(
                cfg,
                Path(args.data_dir),
                Path(args.output_dir),
                seeds=list(range(args.seeds)),
            )
            print(f"Completed {cfg.stem} -> {out}")
        return 0

    if args.command == "verify-outputs":
        return verify_outputs(Path(args.output_dir))

    if args.command == "serve":
        import uvicorn

        from aiot_engine.api.server import create_app

        app = create_app(
            config_dir=Path(args.config_dir),
            output_dir=Path(args.output_dir),
            static_dir=Path(args.static_dir),
        )
        uvicorn.run(app, host=args.host, port=args.port)
        return 0

    if args.command == "export-static":
        from aiot_engine.api.static_export import export_static_bundle

        summary = export_static_bundle(
            config_dir=Path(args.config_dir),
            output_dir=Path(args.output_dir),
            out_dir=Path(args.out_dir),
        )
        print(
            f"Exported {summary['site_count']} sites -> {summary['out_dir']} "
            f"({summary['total_bytes'] / 1024:.1f} KB total)"
        )
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
