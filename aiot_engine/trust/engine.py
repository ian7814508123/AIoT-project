"""Stage A: Sensor trust evaluation and explicit TMR 2-of-3 info-layer auto-degradation."""

from __future__ import annotations

import numpy as np
import pandas as pd

from aiot_engine.causal_features.pipeline import rolling_causal_mad_array
from aiot_engine.contracts.schemas import (
    DiagnosisEvent,
    EventType,
    EvidenceSnapshot,
    SiteCapabilityManifest,
    SourceMode,
    TrustState,
)


def _rolling_pair_mad(
    diff: pd.Series,
    window: int,
    min_periods: int,
    scale_floor: float,
) -> np.ndarray:
    """Strictly causal [t-W, t-1] normal-consistent MAD for a probe-pair residual difference."""
    return rolling_causal_mad_array(
        diff.to_numpy(dtype=np.float64),
        window=window,
        min_periods=min_periods,
        scale_floor=scale_floor,
    )


def run_trust_stage(
    df: pd.DataFrame,
    features_df: pd.DataFrame,
    manifest: SiteCapabilityManifest,
) -> tuple[pd.DataFrame, list[DiagnosisEvent]]:
    """Run strictly causal Stage A checks and TMR 2-of-3 auto-degradation.

    Returns:
        (trust_trace_df, stage_a_events)
    """
    n = len(df)
    ts_iso = [ts.isoformat() for ts in df.index]
    win_h = manifest.window_hours
    ch_specs = {c.name: c for c in manifest.channels}

    # Precompute single-point hard flags per channel (strictly causal: marks t only, never backfills)
    hard_flags: dict[str, list[list[str]]] = {}
    warmup_flag: dict[str, np.ndarray] = {}
    raw_arrs: dict[str, np.ndarray] = {}
    base_arrs: dict[str, np.ndarray] = {}
    resid_arrs: dict[str, np.ndarray] = {}
    scale_arrs: dict[str, np.ndarray] = {}
    warming_arrs: dict[str, np.ndarray] = {}

    for ch in manifest.channel_names:
        if ch not in df.columns:
            continue
        spec = ch_specs[ch]
        raw = df[ch].to_numpy(dtype=np.float64)
        base = features_df[f"{ch}__baseline"].to_numpy(dtype=np.float64)
        resid = features_df[f"{ch}__residual"].to_numpy(dtype=np.float64)
        scale = features_df[f"{ch}__scale"].to_numpy(dtype=np.float64)
        warming = features_df[f"{ch}__warming_up"].to_numpy(dtype=bool)
        const_run = features_df[f"{ch}__const_run_len"].to_numpy(dtype=np.int32)
        h_rec = features_df[f"{ch}__hours_since_reconnect"].to_numpy(dtype=np.float64)

        raw_arrs[ch] = raw
        base_arrs[ch] = base
        resid_arrs[ch] = resid
        scale_arrs[ch] = scale
        warming_arrs[ch] = warming

        flags_list: list[list[str]] = [[] for _ in range(n)]
        wu = np.zeros(n, dtype=bool)
        for i in range(n):
            v = raw[i]
            if np.isnan(v):
                flags_list[i].append("MISSING")
                continue
            if spec.min_value is not None and v < spec.min_value:
                flags_list[i].append("OUT_OF_RANGE")
            if spec.max_value is not None and v > spec.max_value:
                flags_list[i].append("OUT_OF_RANGE")
            if spec.saturation_value is not None and abs(v - spec.saturation_value) <= 1e-9:
                flags_list[i].append("SATURATED")
            if ch != manifest.telemetry_reboot_channel and const_run[i] >= manifest.freeze_min_hours:
                flags_list[i].append("ONLINE_FREEZE")
            if (
                not warming[i]
                and not np.isnan(resid[i])
                and not np.isnan(scale[i])
                and 1.0 <= h_rec[i] <= float(manifest.warmup_hours)
                and abs(resid[i]) > manifest.warmup_z_threshold * scale[i]
            ):
                wu[i] = True
        hard_flags[ch] = flags_list
        warmup_flag[ch] = wu

    # TMR-aware warmup anti-suppression: if >=2 probes in a TMR group deviate in same direction
    # during reconnect cooldown, do NOT suppress (real post-outage process drop).
    tmr_member_to_group: dict[str, str] = {}
    if manifest.has_tmr:
        for grp, members in manifest.tmr_groups.items():
            for m in members:
                tmr_member_to_group[m] = grp
            if len(members) == 3 and all(m in raw_arrs for m in members):
                for i in range(n):
                    deviating_signs: list[int] = []
                    for m in members:
                        if warmup_flag[m][i] and not np.isnan(resid_arrs[m][i]):
                            deviating_signs.append(1 if resid_arrs[m][i] >= 0 else -1)
                    if len(deviating_signs) >= 2 and (
                        deviating_signs.count(1) >= 2 or deviating_signs.count(-1) >= 2
                    ):
                        for m in members:
                            warmup_flag[m][i] = False

    # Prepare output arrays per channel
    fused_out: dict[str, np.ndarray] = {ch: raw_arrs[ch].copy() for ch in raw_arrs}
    trust_out: dict[str, list[str]] = {ch: [TrustState.TRUSTED.value] * n for ch in raw_arrs}
    mode_out: dict[str, list[str]] = {ch: [SourceMode.RAW.value] * n for ch in raw_arrs}
    dq_out: dict[str, list[str]] = {ch: [""] * n for ch in raw_arrs}
    events: list[DiagnosisEvent] = []

    # 1. Process TMR groups with relative-baseline residuals + 3h symmetric recovery
    processed_tmr_channels: set[str] = set()
    if manifest.has_tmr:
        for grp, members in manifest.tmr_groups.items():
            if len(members) != 3 or not all(m in raw_arrs for m in members):
                continue
            c1, c2, c3 = members
            processed_tmr_channels.update(members)

            r1 = pd.Series(resid_arrs[c1], index=df.index)
            r2 = pd.Series(resid_arrs[c2], index=df.index)
            r3 = pd.Series(resid_arrs[c3], index=df.index)
            grp_floor = max(
                manifest.scale_floor,
                max(ch_specs[m].scale_floor for m in members),
            )
            s12 = _rolling_pair_mad(r1 - r2, win_h, manifest.min_valid_samples_mad, grp_floor)
            s13 = _rolling_pair_mad(r1 - r3, win_h, manifest.min_valid_samples_mad, grp_floor)
            s23 = _rolling_pair_mad(r2 - r3, win_h, manifest.min_valid_samples_mad, grp_floor)

            # Use minimum of the 3 pair scales (immune to single-probe drift inflation)
            stacked = np.vstack([s12, s13, s23])
            sigma_pair = np.full(n, np.nan, dtype=np.float64)
            valid_any = np.any(~np.isnan(stacked), axis=0)
            if np.any(valid_any):
                sigma_pair[valid_any] = np.maximum(
                    np.nanmin(stacked[:, valid_any], axis=0), grp_floor
                )

            outlier_run = [0, 0, 0]
            recover_run = [0, 0, 0]
            isolated_idx: int | None = None

            for i in range(n):
                w_start = ts_iso[max(0, i - win_h)]
                w_end = ts_iso[max(0, i - 1)]
                r_vals = [resid_arrs[c1][i], resid_arrs[c2][i], resid_arrs[c3][i]]
                x_vals = [raw_arrs[c1][i], raw_arrs[c2][i], raw_arrs[c3][i]]
                hf = [len(hard_flags[m][i]) > 0 for m in members]
                any_warming = any(warming_arrs[m][i] for m in members) or np.isnan(sigma_pair[i])

                for m in members:
                    fl = list(hard_flags[m][i])
                    if warmup_flag[m][i]:
                        fl.append("WARMUP_COOLDOWN")
                    dq_out[m][i] = "|".join(fl)

                if any_warming and not any(hf):
                    for m in members:
                        trust_out[m][i] = TrustState.WARMING_UP.value
                        mode_out[m][i] = SourceMode.RAW.value
                    continue

                sig = float(sigma_pair[i]) if not np.isnan(sigma_pair[i]) else grp_floor
                valid_r = [r_vals[k] for k in range(3) if not hf[k] and not np.isnan(r_vals[k])]
                med_r = float(np.median(valid_r)) if valid_r else np.nan

                deltas = [
                    abs(r_vals[k] - med_r) if (not hf[k] and not np.isnan(r_vals[k]) and not np.isnan(med_r)) else np.inf
                    for k in range(3)
                ]

                for k in range(3):
                    is_out = hf[k] or (deltas[k] > manifest.tmr_k_outlier * sig)
                    if is_out:
                        outlier_run[k] += 1
                        recover_run[k] = 0
                    else:
                        outlier_run[k] = 0
                        recover_run[k] += 1

                # Symmetric 3h recovery exit check
                if isolated_idx is not None and recover_run[isolated_idx] >= manifest.tmr_persist_hours:
                    isolated_idx = None

                # Determine current faulty probes
                hard_fault_idxs = [k for k in range(3) if hf[k]]
                persist_out_idxs = [
                    k for k in range(3) if hf[k] or outlier_run[k] >= manifest.tmr_persist_hours
                ]

                if isolated_idx is not None and isolated_idx not in persist_out_idxs:
                    persist_out_idxs.append(isolated_idx)

                if len(persist_out_idxs) == 1:
                    cand = persist_out_idxs[0]
                    others = [k for k in range(3) if k != cand]
                    j, l_idx = others[0], others[1]
                    pair_diff = (
                        abs(r_vals[j] - r_vals[l_idx])
                        if (not np.isnan(r_vals[j]) and not np.isnan(r_vals[l_idx]))
                        else np.inf
                    )
                    if not hf[j] and not hf[l_idx] and pair_diff <= manifest.tmr_k_agree * sig:
                        isolated_idx = cand
                        fused_v = 0.5 * (x_vals[j] + x_vals[l_idx])
                        for k_idx, m in enumerate(members):
                            fused_out[m][i] = fused_v
                            mode_out[m][i] = SourceMode.TMR_2OF3_DEGRADED.value
                            trust_out[m][i] = (
                                TrustState.UNTRUSTED.value
                                if k_idx == cand
                                else TrustState.DEGRADED.value
                            )
                        bad_ch = members[cand]
                        snap = EvidenceSnapshot(
                            timestamp=ts_iso[i],
                            window_start=w_start,
                            window_end=w_end,
                            raw_readings={
                                members[k]: (None if np.isnan(x_vals[k]) else round(float(x_vals[k]), 4))
                                for k in range(3)
                            },
                            causal_baseline=(
                                None if np.isnan(base_arrs[bad_ch][i]) else round(float(base_arrs[bad_ch][i]), 4)
                            ),
                            residual=(
                                None if np.isnan(r_vals[cand]) else round(float(r_vals[cand]), 4)
                            ),
                            scale_estimate=round(sig, 4),
                            threshold_used=round(manifest.tmr_k_outlier * sig, 4),
                            corroboration_summary={
                                "tmr_group": grp,
                                "excluded_channel": bad_ch,
                                "healthy_pair": [members[j], members[l_idx]],
                                "healthy_pair_resid_diff": round(float(pair_diff), 4),
                                "fused_value": round(float(fused_v), 4),
                            },
                            policy_trace=[
                                "STAGE_A_TMR_SINGLE_OUTLIER",
                                "STAGE_A_TMR_2OF3_DEGRADED",
                            ],
                        )
                        events.append(
                            DiagnosisEvent(
                                timestamp=ts_iso[i],
                                site_id=manifest.site_id,
                                device=bad_ch,
                                event_type=EventType.TMR_SINGLE_OUTLIER,
                                source_mode=SourceMode.TMR_2OF3_DEGRADED,
                                confidence_tier=manifest.max_confidence_tier,
                                summary=(
                                    f"TMR 群組 {grp} 探頭 {bad_ch} 異常離群，"
                                    f"其餘兩探頭一致，已自動切換為 2-of-3 資訊層降級（融合值 {fused_v:.3f}）"
                                ),
                                evidence_snapshot=snap,
                            )
                        )
                        continue
                    else:
                        # Remaining 2 probes disagree -> escalate to UNTRUSTED_FALLBACK
                        persist_out_idxs = [0, 1, 2]

                if len(persist_out_idxs) >= 2 or len(hard_fault_idxs) >= 2:
                    for m in members:
                        fused_out[m][i] = np.nan
                        trust_out[m][i] = TrustState.UNTRUSTED.value
                        mode_out[m][i] = SourceMode.UNTRUSTED_FALLBACK.value
                    snap = EvidenceSnapshot(
                        timestamp=ts_iso[i],
                        window_start=w_start,
                        window_end=w_end,
                        raw_readings={
                            members[k]: (None if np.isnan(x_vals[k]) else round(float(x_vals[k]), 4))
                            for k in range(3)
                        },
                        scale_estimate=round(sig, 4),
                        threshold_used=round(manifest.tmr_k_agree * sig, 4),
                        corroboration_summary={
                            "tmr_group": grp,
                            "fault_count": len(persist_out_idxs),
                            "action": "ESCALATE_UNTRUSTED_FALLBACK",
                        },
                        policy_trace=[
                            "STAGE_A_TMR_MULTI_FAULT",
                            "STAGE_A_UNTRUSTED_FALLBACK",
                        ],
                    )
                    events.append(
                        DiagnosisEvent(
                            timestamp=ts_iso[i],
                            site_id=manifest.site_id,
                            device=f"TMR:{grp}",
                            event_type=EventType.TMR_MULTI_FAULT,
                            source_mode=SourceMode.UNTRUSTED_FALLBACK,
                            confidence_tier=manifest.max_confidence_tier,
                            summary=f"TMR 群組 {grp} 超過一支探頭異常或剩餘兩探頭分歧，禁止自動降級並退回 PLC 安全連鎖",
                            evidence_snapshot=snap,
                        )
                    )

    # 2. Process non-TMR channels (single-point checks)
    for ch in manifest.channel_names:
        if ch not in raw_arrs or ch in processed_tmr_channels:
            continue
        raw = raw_arrs[ch]
        base = base_arrs[ch]
        resid = resid_arrs[ch]
        scale = scale_arrs[ch]
        warming = warming_arrs[ch]

        for i in range(n):
            fl = list(hard_flags[ch][i])
            if warmup_flag[ch][i]:
                fl.append("WARMUP_COOLDOWN")
            dq_out[ch][i] = "|".join(fl)

            if hard_flags[ch][i]:
                trust_out[ch][i] = TrustState.UNTRUSTED.value
                mode_out[ch][i] = SourceMode.UNTRUSTED_FALLBACK.value
                fused_out[ch][i] = np.nan
                # Emit event for non-MISSING hard faults (or prolonged missing >= freeze_min_hours)
                if "MISSING" not in hard_flags[ch][i]:
                    w_start = ts_iso[max(0, i - win_h)]
                    w_end = ts_iso[max(0, i - 1)]
                    snap = EvidenceSnapshot(
                        timestamp=ts_iso[i],
                        window_start=w_start,
                        window_end=w_end,
                        raw_readings={ch: (None if np.isnan(raw[i]) else round(float(raw[i]), 4))},
                        causal_baseline=(None if np.isnan(base[i]) else round(float(base[i]), 4)),
                        residual=(None if np.isnan(resid[i]) else round(float(resid[i]), 4)),
                        scale_estimate=(None if np.isnan(scale[i]) else round(float(scale[i]), 4)),
                        corroboration_summary={"dq_flags": hard_flags[ch][i]},
                        policy_trace=["STAGE_A_SENSOR_HARD_FAULT", "STAGE_A_UNTRUSTED_FALLBACK"],
                    )
                    events.append(
                        DiagnosisEvent(
                            timestamp=ts_iso[i],
                            site_id=manifest.site_id,
                            device=ch,
                            event_type=EventType.SENSOR_HARD_FAULT,
                            source_mode=SourceMode.UNTRUSTED_FALLBACK,
                            confidence_tier=manifest.max_confidence_tier,
                            summary=f"通道 {ch} 觸發感測硬故障（{'/'.join(hard_flags[ch][i])}），隔離不進入環境診斷",
                            evidence_snapshot=snap,
                        )
                    )
            elif warmup_flag[ch][i]:
                # Suppressed warm-up spike: keep isolated from Stage B
                trust_out[ch][i] = TrustState.UNTRUSTED.value
                mode_out[ch][i] = SourceMode.RAW.value
            elif warming[i]:
                trust_out[ch][i] = TrustState.WARMING_UP.value
                mode_out[ch][i] = SourceMode.RAW.value

    # 3. Optional deterministic hardware telemetry reboot detection (e.g. yc1_north)
    reboot_ch = manifest.telemetry_reboot_channel
    if reboot_ch and reboot_ch in raw_arrs:
        r_arr = raw_arrs[reboot_ch]
        prev_boot: float | None = None
        for i in range(n):
            v = r_arr[i]
            if np.isnan(v):
                continue
            if prev_boot is not None and v > prev_boot:
                w_start = ts_iso[max(0, i - win_h)]
                w_end = ts_iso[max(0, i - 1)]
                snap = EvidenceSnapshot(
                    timestamp=ts_iso[i],
                    window_start=w_start,
                    window_end=w_end,
                    raw_readings={reboot_ch: round(float(v), 4)},
                    causal_baseline=round(float(prev_boot), 4),
                    residual=round(float(v - prev_boot), 4),
                    corroboration_summary={"prev_boot_count": prev_boot, "new_boot_count": float(v)},
                    policy_trace=["STAGE_A_TELEMETRY_REBOOT_DETECTED"],
                )
                events.append(
                    DiagnosisEvent(
                        timestamp=ts_iso[i],
                        site_id=manifest.site_id,
                        device=reboot_ch,
                        event_type=EventType.SENSOR_HARD_FAULT,
                        source_mode=SourceMode.UNTRUSTED_FALLBACK,
                        confidence_tier=manifest.max_confidence_tier,
                        summary=f"遠端節點發生非計畫重啟（{reboot_ch} 由 {int(prev_boot)} 跳增至 {int(v)}），建議查核供電與主機狀態",
                        evidence_snapshot=snap,
                    )
                )
            prev_boot = float(v)

    # Assemble long-format trust_trace DataFrame
    records: list[dict] = []
    for ch in manifest.channel_names:
        if ch not in raw_arrs:
            continue
        for i in range(n):
            records.append(
                {
                    "timestamp": ts_iso[i],
                    "channel": ch,
                    "raw_value": raw_arrs[ch][i],
                    "fused_value": fused_out[ch][i],
                    "trust_state": trust_out[ch][i],
                    "dq_flags": dq_out[ch][i],
                    "source_mode": mode_out[ch][i],
                    "baseline": base_arrs[ch][i],
                    "residual": resid_arrs[ch][i],
                    "scale": scale_arrs[ch][i],
                }
            )
    trust_df = pd.DataFrame.from_records(records)
    return trust_df, events
