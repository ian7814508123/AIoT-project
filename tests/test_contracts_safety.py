"""Phase 0 contract & safety invariant tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from aiot_engine.contracts.schemas import (
    PRECISION_DISCLAIMER,
    ActionType,
    ConfidenceTier,
    DecisionRecord,
    EvidenceSnapshot,
    HitlFeedbackRecord,
    HumanConfirmInfo,
    RiskInfo,
    RiskLevel,
    SafetyRoute,
    VerdictCode,
    load_manifest,
    make_decision_id,
)


def _sample_snapshot() -> EvidenceSnapshot:
    return EvidenceSnapshot(
        timestamp="2026-08-15T10:00:00+08:00",
        window_start="2026-08-08T10:00:00+08:00",
        window_end="2026-08-15T09:00:00+08:00",
        raw_readings={"DO1 即時值": 4.2, "DO2 即時值": 4.1, "DO3 即時值": 0.0},
        causal_baseline=4.15,
        residual=-4.15,
        scale_estimate=0.12,
        threshold_used=0.48,
        corroboration_summary={"tmr_excluded": "DO3 即時值"},
        policy_trace=["STAGE_A_TMR_2OF3_DEGRADED", "STAGE_C_INFO_AUTO_DEGRADE"],
    )


def _sample_decision_kwargs() -> dict:
    ts = "2026-08-15T10:00:00+08:00"
    return {
        "device": "DO3 即時值",
        "action": ActionType.INFO_LAYER_SWITCH,
        "timestamp": ts,
        "rationale": "DO3 連續離群，其餘兩探頭一致，執行資訊層 2-of-3 降級並建議檢修",
        "expected_effect": "避免離群探頭污染融合讀數",
        "risk": RiskInfo(level=RiskLevel.MEDIUM, impact="單探頭失效，降級為雙探頭均值"),
        "human_confirm": HumanConfirmInfo(required=True, status="PENDING"),
        "fallback": "若另兩探頭分歧則退回 PLC 安全連鎖",
        "decision_id": make_decision_id("c22_aquaculture", ts, "DO3 即時值", "INFO_LAYER_SWITCH"),
        "site_id": "c22_aquaculture",
        "safety_route": SafetyRoute.INFO_AUTO_DEGRADE,
        "plc_write_enabled": False,
        "confidence_tier": ConfidenceTier.HIGH_RELATIVE,
        "precision_disclaimer": PRECISION_DISCLAIMER,
        "evidence_snapshot": _sample_snapshot(),
    }


def test_decision_record_forbids_magnitude_field() -> None:
    kwargs = _sample_decision_kwargs()
    kwargs["magnitude"] = "N/A"
    with pytest.raises(ValidationError):
        DecisionRecord(**kwargs)


def test_decision_record_locks_plc_write_disabled() -> None:
    kwargs = _sample_decision_kwargs()
    kwargs["plc_write_enabled"] = True
    with pytest.raises(ValidationError):
        DecisionRecord(**kwargs)


def test_decision_record_requires_non_empty_disclaimer() -> None:
    kwargs = _sample_decision_kwargs()
    kwargs["precision_disclaimer"] = "   "
    with pytest.raises(ValidationError):
        DecisionRecord(**kwargs)


def test_decision_id_is_deterministic() -> None:
    id1 = make_decision_id("c22", "2026-08-15T10:00:00+08:00", "DO3", "INFO_LAYER_SWITCH")
    id2 = make_decision_id("c22", "2026-08-15T10:00:00+08:00", "DO3", "INFO_LAYER_SWITCH")
    id3 = make_decision_id("c22", "2026-08-15T11:00:00+08:00", "DO3", "INFO_LAYER_SWITCH")
    assert id1 == id2
    assert len(id1) == 16
    assert id1 != id3


def test_all_three_site_manifests_load_cleanly() -> None:
    root = Path(__file__).resolve().parents[1] / "configs" / "sites"
    c22 = load_manifest(root / "c22_aquaculture.yaml")
    syg = load_manifest(root / "syg_river.yaml")
    yc1 = load_manifest(root / "yc1_factory.yaml")

    assert c22.max_confidence_tier == ConfidenceTier.HIGH_RELATIVE
    assert syg.max_confidence_tier == ConfidenceTier.MEDIUM_RELATIVE
    assert yc1.max_confidence_tier == ConfidenceTier.MEDIUM_RELATIVE
    assert c22.has_tmr is True
    assert syg.physics_config is not None
    assert len(yc1.spatial_peers) == 2


def test_hitl_feedback_record_validation() -> None:
    rec = HitlFeedbackRecord(
        decision_id="abcdef0123456789",
        site_id="c22_aquaculture",
        reviewed_at="2026-08-15T12:00:00+08:00",
        verdict_code=VerdictCode.SENSOR_FAULT,
        note="探頭接點鬆脫",
    )
    assert rec.verdict_code == VerdictCode.SENSOR_FAULT
