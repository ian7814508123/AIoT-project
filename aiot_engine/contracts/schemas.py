"""Pydantic v2 boundary contracts for JNC AIoT Phase 1 Re-baselining."""

from __future__ import annotations

import hashlib
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

PRECISION_DISCLAIMER = "僅偵測相對歷史基線偏離，不保證絕對精度"


class SchemaValidationError(ValueError):
    """Raised when an input CSV or manifest violates required column/schema contracts."""


class TrustState(StrEnum):
    TRUSTED = "TRUSTED"
    DEGRADED = "DEGRADED"
    UNTRUSTED = "UNTRUSTED"
    WARMING_UP = "WARMING_UP"


class SourceMode(StrEnum):
    RAW = "RAW"
    TMR_2OF3_DEGRADED = "TMR_2OF3_DEGRADED"
    UNTRUSTED_FALLBACK = "UNTRUSTED_FALLBACK"


class SafetyRoute(StrEnum):
    INFO_AUTO_DEGRADE = "INFO_AUTO_DEGRADE"
    HITL_CONFIRM = "HITL_CONFIRM"
    FALLBACK_SAFE = "FALLBACK_SAFE"


class ActionType(StrEnum):
    INFO_LAYER_SWITCH = "INFO_LAYER_SWITCH"
    MAINTENANCE_INSPECTION = "MAINTENANCE_INSPECTION"
    OPERATOR_CHECK = "OPERATOR_CHECK"


class RiskLevel(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class ConfidenceTier(StrEnum):
    HIGH_RELATIVE = "HIGH_RELATIVE"
    MEDIUM_RELATIVE = "MEDIUM_RELATIVE"
    LOW_RELATIVE = "LOW_RELATIVE"


class EventType(StrEnum):
    SENSOR_HARD_FAULT = "SENSOR_HARD_FAULT"
    TMR_SINGLE_OUTLIER = "TMR_SINGLE_OUTLIER"
    TMR_MULTI_FAULT = "TMR_MULTI_FAULT"
    PHYSICS_VIOLATION = "PHYSICS_VIOLATION"
    RESIDUAL_ANOMALY = "RESIDUAL_ANOMALY"


class VerdictCode(StrEnum):
    SENSOR_FAULT = "SENSOR_FAULT"
    REAL_PROCESS_EVENT = "REAL_PROCESS_EVENT"
    NORMAL_FLUCTUATION_FP = "NORMAL_FLUCTUATION_FP"
    SITE_MAINTENANCE = "SITE_MAINTENANCE"


def make_decision_id(site_id: str, timestamp: str, device: str, action: str) -> str:
    """Deterministic 16-hex-char decision ID for strict Prefix Invariance & replay equality."""
    raw = f"{site_id}|{timestamp}|{device}|{action}".encode()
    return hashlib.sha256(raw).hexdigest()[:16]


class ChannelSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    min_value: float | None = None
    max_value: float | None = None
    saturation_value: float | None = None
    scale_floor: float = 1e-3


class PhysicsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    rule_name: Literal["benson_krause_do"] = "benson_krause_do"
    do_channel: str
    temp_channel: str
    do_sat_channel: str
    salinity_ppt: float = 0.0
    pressure_atm: float = 1.0
    rel_error_threshold_pct: float = 15.0
    min_persist_hours: int = 3


class SpatialPeerSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    peer_site_id: str
    csv_filename: str
    channel_map: dict[str, str]  # target_channel -> peer_channel


class SiteCapabilityManifest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    site_id: str
    display_name: str
    csv_filename: str
    timezone: str = "+08:00"
    calibration_end_timestamp: str
    min_calibration_days: int = 14
    channels: list[ChannelSpec]
    has_tmr: bool = False
    tmr_groups: dict[str, list[str]] = Field(default_factory=dict)
    physics_config: PhysicsConfig | None = None
    spatial_peers: list[SpatialPeerSpec] = Field(default_factory=list)
    telemetry_reboot_channel: str | None = None
    telemetry_uptime_channel: str | None = None
    skip_benchmark: bool = False

    # Algorithm defaults (strictly parameterized, no magic numbers in code)
    window_hours: int = 168
    min_valid_samples_seasonal: int = 4
    min_valid_samples_mad: int = 24
    freeze_min_hours: int = 12
    tmr_k_outlier: float = 4.0
    tmr_k_agree: float = 2.5
    tmr_persist_hours: int = 3
    scale_floor: float = 1e-3
    warmup_hours: int = 2
    warmup_z_threshold: float = 5.0
    alarm_budget_per_week: float = 2.0
    cooldown_hours: int = 12
    unverified_assumptions: list[str] = Field(default_factory=list)

    @property
    def max_confidence_tier(self) -> ConfidenceTier:
        if self.has_tmr:
            return ConfidenceTier.HIGH_RELATIVE
        if self.physics_config is not None or len(self.spatial_peers) > 0:
            return ConfidenceTier.MEDIUM_RELATIVE
        return ConfidenceTier.LOW_RELATIVE

    @property
    def channel_names(self) -> list[str]:
        return [c.name for c in self.channels]


class EvidenceSnapshot(BaseModel):
    """Lightweight summary snapshot embedded in every DiagnosisEvent and DecisionRecord."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    timestamp: str
    window_start: str
    window_end: str
    raw_readings: dict[str, float | None]
    causal_baseline: float | None = None
    residual: float | None = None
    scale_estimate: float | None = None
    threshold_used: float | None = None
    corroboration_summary: dict[str, Any] = Field(default_factory=dict)
    policy_trace: list[str] = Field(default_factory=list)


class DiagnosisEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    timestamp: str
    site_id: str
    device: str
    event_type: EventType
    source_mode: SourceMode
    confidence_tier: ConfidenceTier
    summary: str
    evidence_snapshot: EvidenceSnapshot


class RiskInfo(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    level: RiskLevel
    impact: str


class HumanConfirmInfo(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    required: bool = True
    status: Literal["PENDING", "CONFIRMED"] = "PENDING"


class DecisionRecord(BaseModel):
    """JNC Phase 1 Decision Contract: 8 business fields + 7 audit fields (no `magnitude`)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    # 8 JNC Business Decision Fields
    device: str
    action: ActionType
    timestamp: str
    rationale: str
    expected_effect: str
    risk: RiskInfo
    human_confirm: HumanConfirmInfo
    fallback: str

    # 7 System Audit & Safety Fields
    decision_id: str
    site_id: str
    safety_route: SafetyRoute
    plc_write_enabled: Literal[False] = False
    confidence_tier: ConfidenceTier
    precision_disclaimer: str = PRECISION_DISCLAIMER
    evidence_snapshot: EvidenceSnapshot

    @field_validator("precision_disclaimer")
    @classmethod
    def _disclaimer_must_be_non_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("precision_disclaimer must be non-empty")
        return v


class HitlFeedbackRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    decision_id: str
    site_id: str
    reviewed_at: str
    verdict_code: VerdictCode
    note: str = ""


def load_manifest(path: str | Path) -> SiteCapabilityManifest:
    """Load and validate a SiteCapabilityManifest YAML file."""
    p = Path(path)
    if not p.exists():
        raise SchemaValidationError(f"Manifest file not found: {p}")
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise SchemaValidationError(f"Manifest root must be a YAML mapping: {p}")
    return SiteCapabilityManifest.model_validate(raw)
