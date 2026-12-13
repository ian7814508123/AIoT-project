"""Single-file Streamlit Audit & HITL Feedback UI (bound to 127.0.0.1)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import streamlit as st

from aiot_engine.contracts.schemas import (
    PRECISION_DISCLAIMER,
    DecisionRecord,
    HitlFeedbackRecord,
    VerdictCode,
)

TZ_TAIPEI = timezone(timedelta(hours=8))
DEFAULT_OUTPUT_DIR = Path("outputs")


def _load_feedback_map(feedback_path: Path) -> dict[str, HitlFeedbackRecord]:
    """Read append-only feedback_log.jsonl using last-write-wins per decision_id."""
    latest: dict[str, HitlFeedbackRecord] = {}
    if not feedback_path.exists():
        return latest
    for line in feedback_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = HitlFeedbackRecord.model_validate_json(line)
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


def main() -> None:
    st.set_page_config(page_title="JNC AIoT Phase 1 因果審計與 HITL 看板", layout="wide")
    st.title("JNC AIoT Phase 1：因果可解釋診斷與安全決策分流看板")
    st.caption(f"精度與安全邊界聲明：{PRECISION_DISCLAIMER}｜實體設備／PLC 寫入：DISABLED")

    out_root = Path(st.sidebar.text_input("輸出目錄 (outputs/)", value=str(DEFAULT_OUTPUT_DIR)))
    site_dirs = [p for p in sorted(out_root.iterdir()) if p.is_dir()] if out_root.exists() else []
    if not site_dirs:
        st.warning(f"在 `{out_root}` 下找不到任何場域產出，請先執行 `python -m aiot_engine run-all`。")
        return

    site_names = [p.name for p in site_dirs]
    selected_site = st.sidebar.selectbox("選擇場域", site_names)
    site_dir = out_root / selected_site

    feedback_path = out_root / "feedback_log.jsonl"
    feedback_map = _load_feedback_map(feedback_path)
    reviewed_count = len(feedback_map)
    st.sidebar.metric("累計已審核工單數", "尚無回饋" if reviewed_count == 0 else f"{reviewed_count} 筆")

    decisions = _load_decisions(site_dir)
    trace_path = site_dir / "trust_trace.csv"
    eval_path = site_dir / "eval_summary.json"

    tab1, tab2, tab3 = st.tabs(["1. 場域能力與降級總覽", "2. 單一事件證據審計", "3. HITL 4 類回饋佇列"])

    with tab1:
        st.subheader(f"場域：{selected_site}")
        c1, c2, c3 = st.columns(3)
        c1.metric("決策紀錄總數", len(decisions))
        c2.metric(
            "資訊層自動降級 (INFO_AUTO_DEGRADE)",
            sum(1 for d in decisions if d.safety_route.value == "INFO_AUTO_DEGRADE"),
        )
        c3.metric(
            "保守退回 PLC (FALLBACK_SAFE)",
            sum(1 for d in decisions if d.safety_route.value == "FALLBACK_SAFE"),
        )

        if trace_path.exists():
            trace_df = pd.read_csv(trace_path)
            st.markdown("**`source_mode` 分布（所有通道 × 小時）**")
            mode_counts = trace_df["source_mode"].value_counts().rename_axis("source_mode").reset_index(name="count")
            st.dataframe(mode_counts, use_container_width=True)

        if eval_path.exists():
            ev = json.loads(eval_path.read_text(encoding="utf-8"))
            st.markdown("**20-Seed 解耦合成基準評測摘要**")
            st.json(ev)

    with tab2:
        st.subheader("單一事件 Evidence Snapshot 審計")
        if not decisions:
            st.info("此場域目前無決策事件。")
        else:
            labels = [
                f"{d.timestamp} | {d.device} | {d.safety_route.value} | {d.decision_id}"
                for d in decisions
            ]
            idx = st.selectbox("選擇決策事件", range(len(decisions)), format_func=lambda i: labels[i])
            dec = decisions[idx]

            st.markdown(f"- **決策 ID**: `{dec.decision_id}` ｜ **安全分流**: `{dec.safety_route.value}` ｜ **動作**: `{dec.action.value}`")
            st.markdown(f"- **理由**: {dec.rationale}")
            st.markdown(f"- **預期效果**: {dec.expected_effect}")
            st.markdown(f"- **Fallback**: {dec.fallback}")
            st.markdown(f"- **Policy Trace**: `{' -> '.join(dec.evidence_snapshot.policy_trace)}`")
            st.json(dec.evidence_snapshot.model_dump())

            if trace_path.exists():
                trace_df = pd.read_csv(trace_path)
                ch_candidates = list(dec.evidence_snapshot.raw_readings.keys())
                win_df = trace_df[
                    (trace_df["channel"].isin(ch_candidates))
                    & (trace_df["timestamp"] >= dec.evidence_snapshot.window_start)
                    & (trace_df["timestamp"] <= dec.evidence_snapshot.timestamp)
                ]
                if not win_df.empty:
                    piv = win_df.pivot(index="timestamp", columns="channel", values="raw_value")
                    st.markdown("**因果視窗實測曲線（即時索引自 `trust_trace.csv`）**")
                    st.line_chart(piv)

    with tab3:
        st.subheader("HITL 4 類回饋佇列（真實落盤 `outputs/feedback_log.jsonl`）")
        if not decisions:
            st.info("此場域目前無待審核事件。")
        else:
            for dec in decisions[:50]:
                existing = feedback_map.get(dec.decision_id)
                badge = f"已標記：{existing.verdict_code.value}" if existing else "待審核"
                with st.expander(f"[{badge}] {dec.timestamp} — {dec.device} ({dec.safety_route.value})"):
                    st.write(dec.rationale)
                    note = st.text_input("備註（選填）", key=f"note_{dec.decision_id}")
                    cols = st.columns(4)
                    buttons = [
                        ("感測器故障", VerdictCode.SENSOR_FAULT),
                        ("真實環境/製程事件", VerdictCode.REAL_PROCESS_EVENT),
                        ("正常波動誤報", VerdictCode.NORMAL_FLUCTUATION_FP),
                        ("現場保養中", VerdictCode.SITE_MAINTENANCE),
                    ]
                    for col, (lbl, code) in zip(cols, buttons, strict=True):
                        if col.button(lbl, key=f"btn_{dec.decision_id}_{code.value}"):
                            rec = HitlFeedbackRecord(
                                decision_id=dec.decision_id,
                                site_id=dec.site_id,
                                reviewed_at=datetime.now(TZ_TAIPEI).isoformat(timespec="seconds"),
                                verdict_code=code,
                                note=note,
                            )
                            _append_feedback(feedback_path, rec)
                            st.success(f"已寫入回饋 `{code.value}` 至 `{feedback_path}`")
                            st.rerun()


if __name__ == "__main__":
    main()
