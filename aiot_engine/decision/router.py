"""Stage C: JNC safety decision router with static routing table and cooldown deduplication."""

from __future__ import annotations

import pandas as pd

from aiot_engine.contracts.schemas import (
    PRECISION_DISCLAIMER,
    ActionType,
    DecisionRecord,
    DiagnosisEvent,
    EventType,
    HumanConfirmInfo,
    RiskInfo,
    RiskLevel,
    SafetyRoute,
    SiteCapabilityManifest,
    make_decision_id,
)

# Static routing table matching Technical Plan §3 Stage C
_ROUTING_TABLE: dict[EventType, tuple[SafetyRoute, ActionType, RiskLevel, str, str, str]] = {
    EventType.TMR_SINGLE_OUTLIER: (
        SafetyRoute.INFO_AUTO_DEGRADE,
        ActionType.INFO_LAYER_SWITCH,
        RiskLevel.MEDIUM,
        "避免離群探頭污染融合讀數，並派發單探頭檢修確認",
        "單探頭失效已於資訊層降級為 2-of-3 均值，需人工排程檢修",
        "若另兩探頭分歧則退回 PLC 原有安全連鎖",
    ),
    EventType.TMR_MULTI_FAULT: (
        SafetyRoute.FALLBACK_SAFE,
        ActionType.MAINTENANCE_INSPECTION,
        RiskLevel.HIGH,
        "禁止自動降級並隔離不可信群組，防止錯誤數值誤導判斷",
        "多探頭同時異常或分歧，失去冗餘共識",
        "維持 PLC 原有安全連鎖",
    ),
    EventType.SENSOR_HARD_FAULT: (
        SafetyRoute.FALLBACK_SAFE,
        ActionType.MAINTENANCE_INSPECTION,
        RiskLevel.HIGH,
        "隔離故障通道避免污染下游診斷與顯示",
        "感測器硬故障（凍結／越界／飽和），量測值不可信",
        "隔離感測值並維持 PLC 原有安全連鎖",
    ),
    EventType.PHYSICS_VIOLATION: (
        SafetyRoute.HITL_CONFIRM,
        ActionType.OPERATOR_CHECK,
        RiskLevel.MEDIUM,
        "提示操作員核對水質探頭與現場物理狀態",
        "溶氧與飽和度違反物理守恆，可能為探頭飄移或水體異常",
        "維持 PLC 原有安全連鎖",
    ),
    EventType.RESIDUAL_ANOMALY: (
        SafetyRoute.HITL_CONFIRM,
        ActionType.OPERATOR_CHECK,
        RiskLevel.MEDIUM,
        "提示操作員依據因果證據快照複核場域狀態",
        "通道數值顯著偏離歷史因果基準，需人工確認為製程事件或感測異常",
        "維持 PLC 原有安全連鎖",
    ),
}


class DecisionRouter:
    """Routes Stage A/B DiagnosisEvents into strict JNC 8+7 field DecisionRecords."""

    def __init__(self, manifest: SiteCapabilityManifest) -> None:
        self.manifest = manifest

    def route(self, events: list[DiagnosisEvent]) -> list[DecisionRecord]:
        sorted_events = sorted(events, key=lambda e: (e.timestamp, e.device, e.event_type.value))
        cooldown = pd.Timedelta(hours=self.manifest.cooldown_hours)
        episode_gap = pd.Timedelta(hours=2)
        last_emitted: dict[tuple[str, str, str], pd.Timestamp] = {}
        last_seen: dict[tuple[str, str, str], pd.Timestamp] = {}
        decisions: list[DecisionRecord] = []

        for ev in sorted_events:
            key = (ev.site_id, ev.device, ev.event_type.value)
            ts = pd.Timestamp(ev.timestamp)
            prev_seen = last_seen.get(key)
            prev_emitted = last_emitted.get(key)
            last_seen[key] = ts

            # Ongoing-episode suppression: if fault is continuously active (gap <= 2h),
            # do not re-emit duplicate tickets every cooldown_hours until fault clears.
            if prev_seen is not None and (ts - prev_seen) <= episode_gap:
                continue
            if prev_emitted is not None and (ts - prev_emitted) < cooldown:
                continue
            last_emitted[key] = ts

            route_enum, action_enum, risk_lvl, effect, impact, fallback = _ROUTING_TABLE[
                ev.event_type
            ]
            snap = ev.evidence_snapshot.model_copy(
                update={
                    "policy_trace": [
                        *ev.evidence_snapshot.policy_trace,
                        f"STAGE_C_{route_enum.value}",
                    ]
                }
            )
            dec_id = make_decision_id(ev.site_id, ev.timestamp, ev.device, action_enum.value)
            rec = DecisionRecord(
                device=ev.device,
                action=action_enum,
                timestamp=ev.timestamp,
                rationale=ev.summary,
                expected_effect=effect,
                risk=RiskInfo(level=risk_lvl, impact=impact),
                human_confirm=HumanConfirmInfo(required=True, status="PENDING"),
                fallback=fallback,
                decision_id=dec_id,
                site_id=ev.site_id,
                safety_route=route_enum,
                plc_write_enabled=False,
                confidence_tier=ev.confidence_tier,
                precision_disclaimer=PRECISION_DISCLAIMER,
                evidence_snapshot=snap,
            )
            decisions.append(rec)

        return decisions
