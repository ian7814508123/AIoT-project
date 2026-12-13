# JNC AIoT Phase 1 Re-baselining：因果可解釋診斷與安全決策分流引擎

- **Author:** Ian
- **Status:** Proposed (Post-Review Revised)
- **Date:** 2026-12-13

---

## Overview

本設計文件定義 JNC Technology（銘祥科技）AIoT 平台 Phase 1 的核心重建方案：建立一套**嚴格因果、單一事件可審計、且遵守 SCADA/PLC 安全邊界**的感測可信度辨識、異常診斷與決策分流引擎。

先前版本的實作在 [adversarial-audit-report.md](../../adversarial-audit-report.md) 審查中暴露出 64 項問題（含 25 項致命缺陷），包含因果洩漏、無維修紀錄下的循環驗證、硬編碼假預測曲線、反物理 What-If 推演與無依據經濟節省試算。本方案移除既有缺陷實作，在「私人場域感測資料高度不對稱、干擾多、無歷史維修工單（CMMS）與儀器規格書」的真實條件下，聚焦於兩項可客觀驗證的工程能力：

1. **過去資料的因果可解釋性**：每次異常判定均產出可獨立核對的原始讀數、因果基準、殘差與規則追蹤證據。
2. **可套用於線上逐筆推論的決策形成機制**：依 JNC「`AI 提出決策 | SCADA 呈現、告警與管理流程 | PLC 保留安全連鎖與緊急控制`」原則，將異常安全分流至「純資訊層自動降級（明載演算法）」、「人工確認」或「Fallback 降級保護」，並透過 SCADA 人工回饋（Human-in-the-Loop, HITL）累積第一批真實維修標籤。

執行策略採**獨立場域分治**：先以資料最完整的 `專家系統.csv`（魚塭 C22 場域，2,698 小時，具三重冗餘水質探頭 TMR、微氣候與 CPM 智慧電表）完成端對端驗證，再以 `三爺宮溪.csv`（河川水文，具物理守恆對照）與 `育成一厰.csv`（廠區空品，具鄰站 `育成北側.csv`、`東北角.csv` 空間對照）驗證同一套核心引擎在缺乏硬體冗餘時的保守降級能力。

---

## The Problem

JNC 服務的 AIoT 場域橫跨養殖、河川水文、營建工地、畜牧與廠區／濱海空品（共 7 份獨立私有 CSV 資料集），實測感測資料存在四項結構性限制：

1. **感測器故障與真實環境事件混雜**：現場數據頻繁出現長時間數值凍結、滿刻度飽和、斷線重連後暖機尖峰與單探頭緩慢漂移。若未先過濾感測品質即送入下游告警，會將感測器故障誤判為現場災害，造成告警疲勞。
2. **缺乏顯式維修紀錄（CMMS）與儀器規格書**：7 份資料皆無維修工單、故障確認標籤與出廠精度規格。在缺乏真實標籤的情況下建置剩餘壽命（RUL）預測、多步未來預測或財務節省試算，無法進行獨立驗證。
3. **場域感測配置高度不對稱**：僅 `專家系統.csv` 具備三重冗餘水質探頭（`DO1~3`、`pH1~3`、`ORP1~3`、`SC1~3`，其中 ORP 為氧化還原電位、SC 為鹽度／電導度）與 CPM（Central Power Meter）電表；`三爺宮溪.csv` 僅能仰賴物理守恆關係；`育成一厰.csv` 僅有鄰站對照；其餘場域甚至僅有單點環境感測。
4. **安全控制邊界限制**：在尚未累積場域人工確認與實測驗證前，對實體設備或 PLC 下發自動控制指令，或輸出缺乏控制介入資料支撐的致動器「幅度」數值，皆違反 JNC「低風險且已驗證才可自動執行」原則。

**核心解法**：重建並驗證 JNC 閉環的前段與安全閘門——以嚴格因果方式先區分「感測器不可信」與「環境／製程疑似異常」，僅對純資訊層執行演算法公開的 TMR 2-of-3 自動降級，其餘一律分流至人工確認或維持 PLC 原有安全連鎖，並透過 4 類人工回饋碼為 Phase 2 累積真實標籤。

---

## Goals

- **G1 — 零因果洩漏與離線／逐筆推論等價**：所有資料清理、基準估計、感測可信度與決策分流皆嚴格僅依賴 $t$ 時刻及以前的觀測資料；在固定校準參數後，自動化測試須 100% 通過未來遮蔽一致性（Prefix Invariance）與批次／逐筆等價驗證（Online Replay Equivalence）。
- **G2 — 單一事件可審計的可解釋性**：每筆診斷與決策紀錄皆附帶結構化摘要型 `EvidenceSnapshot`（原始讀數、因果視窗起訖時間、基準值、殘差、尺度估計、對照數值、Policy Trace），讓 SCADA 值班人員與審查者可直接覆核判斷依據。
- **G3 — 符合 JNC 安全分界的決策契約**：Phase 1 刪除無法量化之「幅度（`magnitude`）」欄位，每筆 `DecisionRecord` 固定包含 **8 項 JNC 業務決策欄位**（`device / action / timestamp / rationale / expected_effect / risk / human_confirm / fallback`）與 **7 項系統稽核中繼欄位**（共 15 欄）；實體設備／PLC 自動寫入強制停用，純資訊層自動降級（TMR 2-of-3）明載確定性演算法與恢復條件。
- **G4 — 獨立場域端對端驗證與能力降級**：先以 `專家系統.csv` 完成端對端驗證，再透過場域能力宣告檔（`SiteCapabilityManifest`）在 `三爺宮溪.csv` 與 `育成一厰.csv` 驗證無 TMR 時之信心上限裁切與保守降級。
- **G5 — 去循環驗證的對照基準驗收**：以獨立解耦的多種子（`seeds = range(20)`）合成故障注入，在固定每週誤報上限下量測事件級檢出率（Event Recall）、平均檢出延遲（Mean Detection Delay）與**感測故障正確隔離率（Sensor Fault Isolation Rate，不誤報為環境事件之比例）**，報告 t 分布 95% 信賴區間與 Test 區段實測每週誤報率（`realized_fp_per_week`）。驗收準則：主引擎於固定誤報預算下在 Event Recall 與 Sensor Fault Isolation Rate 須優於同等因果前處理之滾動 $3\sigma$＋持續濾波對照基線（95% CI 均值較優且實測誤報率不超標）；若未能優於基線，則直接回退採用較簡潔之對照基線。
- **G6 — 移除舊版管線與精度邊界聲明**：整目錄刪除舊版 `src/*.py` 與 `dashboard-web/`（本設計文件覆蓋 [solution-report.md](../../solution-report.md) 原先重構 `dashboard-web/` 之舊決議，全面改用原生 Python Streamlit `ui/app.py`）；所有系統輸出與文件明確標示「僅偵測相對歷史基線偏離，不保證絕對精度」。

---

## Non-Goals

- **NG1 — 多步未來趨勢預測與 RUL 預測**：Phase 1 暫緩 `t+1~24h` 數值預報、感測器剩餘壽命估計與反事實 What-If 推演，待 HITL 累積真實維修標籤後於 Phase 2 評估。
- **NG2 — 實體設備／PLC 自動控制與控制幅度輸出**：禁止對任何現場致動器下發自動控制指令，亦不包含無物理介入依據的 `magnitude` 欄位；程式碼庫與依賴清單禁止引入任何 Modbus / OPC-UA / PLC 寫入客戶端。
- **NG3 — 財務節省金額與 ROI 宣稱**：不產出以假設單價與硬編碼折扣率計算的節省金額（NTD）或成本降幅百分比。
- **NG4 — 7 場域跨領域遷移學習、空間回歸補值與深度時序模型**：不將 7 個異質場域混合訓練；Phase 1 移除空間鄰站 `HuberRegressor` 補值與 `scikit-learn` 依賴；不引入深度神經網路（LSTM / TranAD / PatchTST / TFT）。
- **NG5 — 即時串流基礎設施、線上滾動校準與多使用者運維後端**：Phase 1 不建置 Kafka / Flink、線上滾動校準環形緩衝區、雙向保養租約（Lease Store）或 SQLite／帳號認證系統。

---

## Open Questions

*(目前無未決阻斷問題。先前 `OQ1` 每週誤報上限與冷卻合併窗已定案於各場域 `SiteCapabilityManifest` 暫定預設為 `alarm_budget_per_week = 2.0` 與 `cooldown_hours = 12`，並於評測階段進行 `1.0 / 2.0 / 3.0` 敏感度掃描；先前 `OQ2` 前端架構已定案為單檔 Streamlit `ui/app.py`（後續 Phase 1.5 擴充為本機 ASGI API＋React 控制台 `console/`）；私人 CSV 透過 CLI `--data-dir ./data` 相對路徑掛載。)*

---

## Critical User Journeys (CUJs)

### CUJ 1：單探頭感測失效時的安全隔離與資訊層自動降級（`專家系統.csv` TMR 場域）

- **Given**：`專家系統.csv` 具備三重冗餘探頭（如 `DO1/DO2/DO3`、`pH1/pH2/pH3`），已依顯式 `calibration_end_timestamp` 完成因果校準並凍結參數，且 `plc_write_enabled` 恆為 `False`。
- **When**：其中一支探頭（例如 `DO3`）連續歸零或相對自身歷史基準殘差偏離其餘兩支一致探頭達 $P=3$ 小時。
- **Then**：
  1. Stage A 標記 `DO3` 為 `UNTRUSTED`（隔離，不送入環境缺氧判定）；
  2. 資訊層 TMR 2-of-3 自動降級演算法將融合輸出切換為其餘兩支健康探頭均值（`source_mode = "TMR_2OF3_DEGRADED"`），不觸碰 PLC 控制；
  3. Stage C 產出 1 筆整合之 `DecisionRecord`（標記資訊層自動切換＋要求人工確認檢修，附帶摘要型 `EvidenceSnapshot` 與三探頭讀數），進入 SCADA 人工確認佇列。

### CUJ 2：無硬體冗餘場域的異常偵測與保守降級（`三爺宮溪.csv` / `育成一厰.csv`）

- **Given**：場域設定檔宣告無 `hardware_tmr`，僅啟用 `physics_conservation`（三爺宮溪）或 `spatial_peer_compare`（育成一厰，僅做鄰站讀數並列對照、不輸出補值）。
- **When**：發生單點數據凍結、物理守恆矛盾（溶氧與飽和度不一致）或復電後 2 小時內單點暖機尖峰。
- **Then**：
  1. 引擎依最高證據層級裁切 `confidence_tier` 上限（`MEDIUM_RELATIVE` 或 `LOW_RELATIVE`）；
  2. 單點復電暖機尖峰經通用冷卻窗規則抑制（留存審計紀錄、不產出誤報工單）；
  3. 真實物理矛盾或感測凍結觸發 `HITL_CONFIRM` 或 `FALLBACK_SAFE`（維持 PLC 既有安全邏輯），並附註相對歷史基線精度聲明。

### CUJ 3：SCADA 值班人員檢視證據快照並累積真實標籤（HITL 真實標籤累積流程）

- **Given**：系統已產出待確認 `DecisionRecord` 並呈現於本機 Streamlit 審計看板（`127.0.0.1`）。
- **When**：值班或維運人員點選該筆決策展開 `EvidenceSnapshot`（含由 `trust_trace.csv` 即時索引之因果視窗曲線），核對後點選 4 類回饋碼之一（`SENSOR_FAULT` / `REAL_PROCESS_EVENT` / `NORMAL_FLUCTUATION_FP` / `SITE_MAINTENANCE`）。
- **Then**：系統將回饋附加寫入 `outputs/feedback_log.jsonl`（讀取時同 `decision_id` 採最後一筆覆蓋 `last-write-wins`），僅記錄回饋供 Phase 2 離線分析，不更動線上推論參數，累計審核筆數起始值固定為 `0`（0 筆時顯示 `尚無回饋`）。

### CUJ 4：驗證線上因果推論等價性與合成故障檢出基準

- **Given**：核心套件與 `tests/` 自動化測試套件已安裝完成。
- **When**：執行單一 CLI 測試與評測指令（`pytest`＋20-seed 合成故障基準）。
- **Then**：
  1. Prefix Invariance 與 Online Replay Equivalence 測試全數通過，確認批次離線回放與逐筆線上推論於測試資料集上輸出逐欄一致且無未來資料洩漏；
  2. 在固定每週誤報上限下，輸出 20 seeds 的 Event Recall、Mean Detection Delay、Sensor Fault Isolation Rate 之 t 分布 95% CI 與 Test 實測每週誤報率，與同等前處理對照基線並列比較。

---

## Technical Plan (Architecture)

本系統採**全 Python 單一輕量技術棧**（`numpy`、`pandas`、`scipy`、`pydantic>=2.6`、`pyyaml`、`streamlit`、`pytest`、`pytest-cov`、`ruff`；**不引入 `scikit-learn` 與 `pyarrow`**）。高頻時序運算以向量化 `pandas.DataFrame` 執行並輸出人類可讀 `.csv`；Pydantic 僅用於低頻外部邊界契約，兼顧執行效能與強型別安全保證。

### 1. 專案目錄結構與系統資料流

```text
AIoT-project/
├── pyproject.toml
├── README.md
├── configs/sites/
│   ├── c22_aquaculture.yaml
│   ├── syg_river.yaml
│   └── yc1_factory.yaml
├── aiot_engine/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py
│   ├── contracts/          # Pydantic 邊界契約與異常型別
│   ├── ingestion/          # 異質 CSV 載入與 +08:00 整點標準化
│   ├── causal_features/    # 嚴格單向向量化特徵與逐筆等價封裝
│   ├── trust/              # Stage A：單點品質檢查＋TMR 2-of-3 自動降級
│   ├── diagnosis/          # Stage B：因果殘差＋場域物理／鄰站函式分派
│   ├── decision/           # Stage C：JNC 安全分流路由與去重
│   └── evaluation/         # 獨立故障注入器與公平基線基準評測
├── ui/
│   └── app.py              # 單檔 Streamlit 審計與 HITL 回饋看板
├── tests/                  # 因果防洩漏、等價性、安全契約與攝取測試
└── outputs/
    ├── feedback_log.jsonl  # 跨場域 HITL 回饋落盤檔（append-only, last-write-wins）
    └── <site_id>/          # 分場域隔離輸出：decisions.jsonl, trust_trace.csv, eval_summary.json, eval_report.md
```

```mermaid
flowchart TD
    RAW["原始場域 CSV\n(UTF-16LE/UTF-8, +08:00 整點網格)"] --> ING["Stage 0: ingestion & causal_features\n向量化單向視窗 [t-W, t-1] / 因果去季節 / 斷線計時"]
    MAN["SiteCapabilityManifest\n(場域能力與預設參數 YAML)"] --> ING
    MAN --> STAGE_A
    MAN --> STAGE_B
    MAN --> STAGE_C

    ING --> STAGE_A["Stage A: trust (感測可信度層)\n單點硬檢查 · TMR 2-of-3 自動降級 · 復電冷卻窗"]
    STAGE_A -->|"TRUSTED / TMR_2OF3_DEGRADED\n(隔離 UNTRUSTED 通道)"| STAGE_B["Stage B: diagnosis (因果診斷層)\n因果殘差 + 場域函式分派 (Benson-Krause / 鄰站差值)\n顯式 calibration_end 凍結門檻 + 摘要 EvidenceSnapshot"]
    STAGE_A -->|"感測故障直接路由"| STAGE_C
    STAGE_B --> STAGE_C["Stage C: decision (JNC 安全分流層)\nPLC 寫入硬鎖 False · 靜態分流查表 · 12h 冷卻去重"]

    STAGE_C --> OUT["分場域產出 (outputs/<site_id>/)\ndecisions.jsonl · trust_trace.csv · eval_report.md"]
    OUT --> UI["ui/app.py (單檔 Streamlit, 127.0.0.1)\n場域總覽 · 證據快照與曲線索引 · 4 類回饋按鈕"]
    UI -->|"附加寫入"| FB["outputs/feedback_log.jsonl"]

    ING -.-> EVAL["evaluation & tests\n4 類×2 強度×20 seeds 解耦注入 · 同等前處理對照基線\nPrefix Invariance & Online Replay CI 測試"]
    STAGE_A -.-> EVAL
    STAGE_B -.-> EVAL
    STAGE_C -.-> EVAL
```

### 2. 核心資料契約（`aiot_engine/contracts/schemas.py`）

僅針對低頻邊界物件使用不可變 Pydantic v2 模型，避免對 50,000+ 格內部時序逐一實例化造成效能瓶頸：

1. **`SiteCapabilityManifest`**：
   - `site_id`、`csv_filename`、`timezone`（固定 `+08:00`）、`calibration_end_timestamp`（顯式凍結校準截止時間）、`min_calibration_days`（預設 `14`）
   - `channels`（欄位白名單、已知物理量程 `min/max` 與飽和值；未知者標 `null`）
   - `capabilities`（布林／清單宣告：`has_tmr`、`physics_rule`、`spatial_peer_files`）
   - `tmr_groups`、`physics_config`（如 Benson-Krause 欄位對應與淡水 `salinity_ppt = 0.0`、`pressure_atm = 1.0` 預設假設）
   - 演算法參數預設值：`window_hours = 168`、`min_valid_samples_seasonal = 4`、`min_valid_samples_mad = 24`、`freeze_min_hours = 12`、`tmr_k_outlier = 4.0`、`tmr_k_agree = 2.5`、`tmr_persist_hours = 3`、`scale_floor = 1e-3`、`warmup_hours = 2`、`warmup_z_threshold = 5.0`、`alarm_budget_per_week = 2.0`、`cooldown_hours = 12`
   - `unverified_assumptions`（明列未確認規格假設，如 `SC1~3` 單位、魚塭水車節電排程）
2. **`DiagnosisEvent`**：Stage A/B 輸出給 Stage C 的標準事件結構（`timestamp`、`site_id`、`device`、`event_type`: `SENSOR_HARD_FAULT | TMR_SINGLE_OUTLIER | TMR_MULTI_FAULT | PHYSICS_VIOLATION | RESIDUAL_ANOMALY`、`source_mode`: `RAW | TMR_2OF3_DEGRADED | UNTRUSTED_FALLBACK`、`confidence_tier`: `HIGH_RELATIVE | MEDIUM_RELATIVE | LOW_RELATIVE`、`evidence_snapshot`）。
3. **`EvidenceSnapshot`（輕量摘要契約，不內嵌 168h 原始陣列）**：
   - `timestamp`、`window_start`、`window_end`、`raw_readings`（當刻字典）、`causal_baseline`、`residual`、`scale_estimate`、`threshold_used`、`corroboration_summary`（TMR 三探頭當刻值／物理理論值 vs 實測值／鄰站當刻值）、`policy_trace`（依序命中規則 ID 與分流理由）。
4. **`DecisionRecord`（8 項 JNC 業務決策欄 ＋ 7 項系統稽核中繼欄，共 15 欄）**：
   - 設 `extra="forbid", frozen=True`，強制排除 `magnitude` 欄位：
   - **8 項 JNC 業務決策欄位**：
     1. `device`
     2. `action`（`INFO_LAYER_SWITCH | MAINTENANCE_INSPECTION | OPERATOR_CHECK`）
     3. `timestamp`（ISO-8601 `+08:00`）
     4. `rationale`（由 `EvidenceSnapshot` 自動組裝）
     5. `expected_effect`（僅限資料品質或風險隔離效果）
     6. `risk`（巢狀模型 `{level: LOW|MEDIUM|HIGH, impact: str}`）
     7. `human_confirm`（巢狀模型 `{required: bool, status: PENDING|CONFIRMED}`）
     8. `fallback`（明確 fallback 規則字串，如「維持 PLC 原有安全連鎖」）
   - **7 項系統稽核中繼欄位**：`decision_id`（確定性雜湊 `sha256(f"{site_id}|{timestamp}|{device}|{action}")[:16]`）、`site_id`、`safety_route`（`INFO_AUTO_DEGRADE | HITL_CONFIRM | FALLBACK_SAFE`）、`plc_write_enabled`（`Literal[False] = False`）、`confidence_tier`（`HIGH_RELATIVE | MEDIUM_RELATIVE | LOW_RELATIVE`）、`precision_disclaimer`（固定字串「僅偵測相對歷史基線偏離，不保證絕對精度」）、`evidence_snapshot`。
5. **`HitlFeedbackRecord`**：`decision_id`、`site_id`、`reviewed_at`、`verdict_code`（`SENSOR_FAULT | REAL_PROCESS_EVENT | NORMAL_FLUCTUATION_FP | SITE_MAINTENANCE`）、`note`（選填）。

### 3. 四階段因果演算法與職責切分（Stage 0 ＋ Stage A / B / C）

#### Stage 0：資料攝取與向量化因果前處理（`ingestion/` & `causal_features/`）
- 使用標準庫 `codecs` 與 `csv.Sniffer` 偵測 UTF-16LE / UTF-8-SIG 編碼與分隔符，依表頭關鍵字（`日期`、`小時`）抽離上方元資料列；非整點時間戳採向後因果歸併 `(t-1h, t]` 對齊至 `+08:00` 整點網格；重複時間戳保留最後一筆並寫入 `ingestion_audit.json` 稽核紀錄；缺必要欄直接拋 `SchemaValidationError`。
- **向量化因果特徵**：主批次路徑以 `pandas` 嚴格單向運算（所有基準視窗皆為 `[t-W, t-1]`，不含 $t$）：
  - 因果去季節基準 $b_i(t)$：取過去 7 天 $[t-168\text{h}, t-1]$ 相同小時有效讀數中位數；有效點數 `< min_valid_samples_seasonal (4)` 時退回短視窗 `[t-24h, t-1]` 中位數，仍不足則標記 `WARMING_UP`（不發告警）。
  - 連續常數長度 `const_run_len(t)`：以浮點容差 `1e-9` 比較相鄰有效點，遇 `NaN` 重置為 0；斷線計時 `outage_duration_h`（連續缺失 ≥ 1 小時即計）與 `hours_since_reconnect` 採 per-channel 計算。
  - 線上等價封裝：提供 `step_from_window(history_df, row_t)` 薄封裝供 `test_online_replay_equivalence.py` 抽樣驗證與批次向量結果一致。

#### Stage A：感測器可信度層與 TMR 2-of-3 自動降級（`trust/engine.py`）
- 內部運算全程以 `pandas.DataFrame` 執行並輸出 `outputs/<site_id>/trust_trace.csv`（含 `timestamp, channel, raw_value, fused_value, trust_state, dq_flags, source_mode`）。
- **單點線上硬檢查**：缺失、物理越界（僅依 manifest 非 `null` 量程）、滿刻度飽和（僅依 manifest 非 `null` 飽和值，未填時略過不猜測）、線上因果凍結（`const_run_len(t) >= freeze_min_hours` 僅標記 $t$，絕不回寫過去時刻）。
- **復電暖機冷卻窗（TMR 感知防誤殺）**：當 `hours_since_reconnect(t) <= 2` 且讀數偏離過去視窗中位數逾 `warmup_z_threshold * scale` 時：
  - 若為單點無冗餘場域，或 TMR 場域僅**單探頭**偏離，標記 `WARMUP_COOLDOWN` 並抑制誤報；
  - 若 TMR 場域**多探頭一致**偏離（例如魚塭停電水車停機引發全池溶氧驟降），**禁止靜音**，直接放行進入 Stage B/C 發出 `HITL_CONFIRM`。
- **TMR 2-of-3 資訊層自動降級（修正靜態偏置與零 MAD 退化）**：
  - 對同質三探頭先計算相對各自歷史基準的殘差 $\tilde{x}_i(t) = x_i(t) - b_i(t)$，消除自第 1 天即存在固定偏置的正常探頭被誤殺的問題。
  - 計算即時殘差中位數 $\tilde{m}(t)$、偏差 $\delta_i(t) = |\tilde{x}_i(t) - \tilde{m}(t)|$，以及過去 `[t-168h, t-1]` 內有效點之三對殘差差值合併 MAD 尺度（使用 `scipy.stats.median_abs_deviation(..., scale="normal")`），並強制套用非零地板 $\hat{\sigma}_{\text{pair}}(t) = \max(\text{MAD}_{\text{pair}}, \sigma_{\min})$（有效點數 `< 24` 時標記 `WARMING_UP`）。
  - **進入降級**：僅單探頭 $i^*$ 觸發硬故障或 $\delta_{i^*}(t) > k_{\text{outlier}} \cdot \hat{\sigma}_{\text{pair}}(t)$ 連續滿 $P=3$ 小時，且其餘兩探頭一致（$|\tilde{x}_j(t) - \tilde{x}_l(t)| \le k_{\text{agree}} \cdot \hat{\sigma}_{\text{pair}}(t)$）→ 融合值切為 $\frac{1}{2}(x_j(t) + x_l(t))$，標記 `source_mode = "TMR_2OF3_DEGRADED"`。
  - **對稱退出恢復**：被隔離探頭連續 $P=3$ 小時無硬故障且 $\delta_{i^*}(t) \le k_{\text{outlier}} \cdot \hat{\sigma}_{\text{pair}}(t)$ 即恢復納入。
  - **保護升級**：兩探頭以上異常或不一致時禁止降級，標記 `UNTRUSTED_FALLBACK` 並走 `FALLBACK_SAFE`。

#### Stage B：因果異常診斷與函式分派（`diagnosis/engine.py`）
- **嚴格隔離**：僅對 Stage A 標記為 `TRUSTED` 或 `TMR_2OF3_DEGRADED` 的融合／原始通道計算異常分數；`UNTRUSTED` 通道直接由 Stage A 路由至感測檢修，不進入環境異常診斷。
- **精簡函式分派（無 4 層 OOP 插件）**：依 manifest 宣告直接呼叫對應純函式：
  - 通用因果殘差評分：計算 $|x(t) - b(t)| / \max(\hat{\sigma}(t), \sigma_{\min})$；
  - `syg_river` 物理守恆函式：依 Benson-Krause 淡水（`salinity_ppt = 0.0`, `pressure_atm = 1.0`）飽和溶氧公式計算實測與理論飽和度偏差；
  - `yc1_factory` 鄰站差值對照函式：與鄰站同時間點有效讀數比對中位數偏移殘差（僅供證據對照與 UI 並列展示，**不輸出補值**）。
- **信心上限裁切**：依場域最高證據層級設定上限（`has_tmr` → `HIGH_RELATIVE`；`physics_rule` 或 `spatial_peer_files` → `MEDIUM_RELATIVE`；僅單點 → `LOW_RELATIVE`）。
- **顯式凍結校準（Alarm-Budgeted Calibration）**：
  - `fit_calibration(df_cal)` 僅使用 `timestamp <= calibration_end_timestamp` 的資料（若有效校準天數 `< min_calibration_days (14)`，自動退回保守預設倍數 `z = 4.5` 並將信心降為 `LOW_RELATIVE`）。
  - 在校準區段以 1D 二分搜尋找尋最小殘差門檻 $\theta^*$，使套用雙門檻遲滯（觸發 $\theta^*$、解除 $0.7\theta^*$）與 `cooldown_hours` 合併後的每週場域事件數 `<= alarm_budget_per_week`，凍結 $\theta^*$ 後套用於後續所有推論。

#### Stage C：JNC 安全分流路由表（`decision/router.py`）

強制驗證 `plc_write_enabled == False`，依下表靜態映射並以 `(site_id, device, event_type)` 複合鍵於 `cooldown_hours` 內去重：

| 觸發事件類別 (`event_type`) | `source_mode` | `safety_route` | `action` | `risk.level` | `human_confirm.required` | `fallback` |
| :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| `TMR_SINGLE_OUTLIER` | `TMR_2OF3_DEGRADED` | `INFO_AUTO_DEGRADE` | `INFO_LAYER_SWITCH` | `MEDIUM` | `True`（同步提示檢修） | 若另兩探頭分歧則退回 PLC 連鎖 |
| `TMR_MULTI_FAULT` | `UNTRUSTED_FALLBACK` | `FALLBACK_SAFE` | `MAINTENANCE_INSPECTION` | `HIGH` | `True` | 維持 PLC 原有安全連鎖 |
| `SENSOR_HARD_FAULT` | `UNTRUSTED_FALLBACK` | `FALLBACK_SAFE` | `MAINTENANCE_INSPECTION` | `HIGH` | `True` | 隔離感測值並維持 PLC 安全連鎖 |
| `PHYSICS_VIOLATION` | `RAW` | `HITL_CONFIRM` | `OPERATOR_CHECK` | `MEDIUM` | `True` | 維持 PLC 原有安全連鎖 |
| `RESIDUAL_ANOMALY` | `RAW` / `TMR_2OF3_DEGRADED` | `HITL_CONFIRM` | `OPERATOR_CHECK` | `MEDIUM` | `True` | 維持 PLC 原有安全連鎖 |

*(註：TMR 單探頭離群時產出 1 筆整合 `DecisionRecord`，於 `rationale` 與 `expected_effect` 同時記載自動切換 2-of-3 與建議派員檢修離群探頭，避免同事件重複派單。)*

### 4. 解耦評測與自動化因果測試（`evaluation/` & `tests/`）

- **解耦故障注入器（`evaluation/injector.py`）**：僅存取 `timestamp <= calibration_end_timestamp` 挑選有效通道，於 `timestamp > calibration_end_timestamp` 測試區段以固定種子清單 `seeds = list(range(20))` 注入 4 類故障 × 2 強度（邊界／明顯，每 seed 注入 4 事件、最小間隔 48h）：
  1. 單點突波（`5σ` / `10σ`）；
  2. 感測凍結（持續 `18h` / `36h`）；
  3. 非線性緩慢漂移（二次項累積達 `3σ` / `6σ` over 48h）；
  4. TMR 場域專屬：雙探頭共模干擾（`4σ` / `8σ`，驗證必升級 `UNTRUSTED_FALLBACK`）。
- **基準評測器（`evaluation/benchmark.py`）**：直接呼叫生產引擎（`TrustEngine` + `DiagnosisEngine` + `DecisionRouter`）對比同等因果前處理之 `CausalSeasonalRolling3Sigma + 3h Persistence` 基線（同樣依 `alarm_budget_per_week` 於校準期反推門檻），計算 Event Recall（時間匹配寬容窗 `[-2h, +24h]`）、Mean Detection Delay（h）、Sensor Fault Isolation Rate 與 `realized_fp_per_week`，以 20 seeds 均值 ± t 分布 95% CI 輸出 `eval_summary.json` 與 `eval_report.md`。

### 5. 單檔原生 Streamlit 審計看板（`ui/app.py`）

以單檔 `ui/app.py`（`st.tabs` 三分頁，使用 `st.line_chart` 繪圖不額外引入圖表套件）啟動於本機 `streamlit run ui/app.py --server.address 127.0.0.1`：
1. **場域能力與降級總覽**：讀取 `outputs/<site_id>/trust_trace.csv` 與 `eval_summary.json`，顯示啟用能力、`source_mode` 比例、實測誤報率與相對歷史基線精度聲明；
2. **單一事件證據審計**：點選任一 `DecisionRecord` 展開摘要 `EvidenceSnapshot`，並即時自 `trust_trace.csv` 切片繪製 `[window_start, window_end]` 因果視窗曲線（`yc1_factory` 額外並列顯示鄰站原始讀數）；
3. **HITL 4 類回饋佇列**：顯示已審核累計筆數（0 筆時顯示 `尚無回饋`），提供 4 類回饋按鈕與選填備註欄，點擊後以 `HitlFeedbackRecord` 驗證並附加寫入 `outputs/feedback_log.jsonl`（讀取採 `last-write-wins`）。

---

## Alternatives Considered

### Alternative A：原地修補舊版 `src/*.py` 或移至 `legacy/` 封存保留

- **Pros**：可沿用舊版部分 ETL 解析與腳本框架，初期檔案刪改量較少。
- **Cons**：舊版管線累積 25 項致命問題（事後回寫凍結旗標、全時序中位數、讀取未來索引、硬編碼劇本與無據折扣倍率），修補成本高於從乾淨邊界重建，且容易殘留隱性洩漏。
- **Reason for Rejection**：依 [solution-report.md](../../solution-report.md) 決議，全面刪除舊作法從乾淨模組重建，由 Git 歷史保留對照審查報告的追溯性。

### Alternative B：在 Phase 1 決策 Schema 中保留 `magnitude`（幅度）欄位並填入 `N/A`

- **Pros**：與 JNC 完整 9 欄架構圖欄位名稱一對一對齊，未來 Phase 2 啟用控制量估算時不需擴充欄位。
- **Cons**：Phase 1 缺乏預測模型與控制介入資料，恆為 `N/A` 的空值欄位易造成誤導並增加日後被誤填假數值的風險。
- **Reason for Rejection**：依 [solution-report.md](../../solution-report.md) 決議，無法評估的欄位直接於 Phase 1 刪除。

### Alternative C：以單一無監督機器學習平台統一覆蓋 7 個異質場域

- **Pros**：只需維護單一模型管線，無須為各場域撰寫能力宣告檔。
- **Cons**：7 份資料配置高度不對稱、無維修標籤且部分站點僅 18–36 天；黑盒異常分數無法提供單一事件可審計證據，亦無法區分感測器故障與現場事件。
- **Reason for Rejection**：無法滿足可解釋性與 JNC 安全隔離需求，改採獨立場域分治與 `SiteCapabilityManifest` 能力降級。

### Alternative D：純 Python CLI 審計報告（無互動介面）

- **Pros**：零介面開發與維護成本，無需啟動本機 Web 服務。
- **Cons**：缺乏直覺的單一事件曲線檢視與單鍵 4 類 HITL 回饋操作，不利於驗證 SCADA 人工確認流程。
- **Reason for Rejection**：選擇單檔原生 Python Streamlit 看板（`ui/app.py`），在維持單一 Python 技術棧的前提下提供互動審計與回饋落盤。

### Alternative E：React 靜態審計頁（`dashboard-web/`）

- **Pros**：支援單檔離線瀏覽，視覺客製彈性高。
- **Cons**：需維護 Python＋Node.js 雙技術棧，且純靜態網頁無法真實寫回本機 `feedback_log.jsonl`，易與後端契約漂移。
- **Reason for Rejection**：全面淘汰 `dashboard-web/`，改以原生 Streamlit 共用 `aiot_engine.contracts.schemas` 並直接落盤回饋日誌。

### Alternative F：為 `育成一厰.csv` 實作 `scikit-learn` `HuberRegressor` 空間展示補值

- **Pros**：可在單站故障時提供線性回歸估計曲線作為視覺參考。
- **Cons**：為單一場域引入整個 `scikit-learn` 依賴、破壞單檔載入契約、增加訓練期驗證切分與 20-seed 最佳化耗時，且補值不可送入控制迴路。
- **Reason for Rejection**：Phase 1 移除 `HuberRegressor` 與 `scikit-learn`，改於 UI 並列顯示鄰站原始讀數與簡單中位數殘差對照。

---

## Risks & Mitigations

| 風險項目 | 影響與失效模式 | Phase 1 緩解與邊界處置 |
| :--- | :--- | :--- |
| **1. 共模絕對偏置盲區** | 在無儀器規格書下，若感測器（或 TMR 三探頭）自第 1 天起同步存在絕對偏置，歷史基準法無法察覺。 | 所有輸出強制附帶 `precision_disclaimer`：「僅偵測相對歷史基線偏離，不保證絕對精度」。 |
| **2. 校準區段污染與跨季分布偏移** | 無 CMMS 標籤下，校準期可能混入未標記異常抬高門檻；跨季環境變異可能使凍結門檻在未來超標或失靈。 | 評測階段明確報告 Test 區段 `realized_fp_per_week`；線上滾動校準列為 Phase 2 改善項，不於 Phase 1 製造雙套演算法分裂。 |
| **3. 短資料集校準不穩定** | 短天數場域（如 18 天）扣除 7 天冷啟動後不足 1 週，無法可靠估計每週尾部誤報門檻。 | 明訂 `min_calibration_days = 14`，不足時自動退回保守預設倍數門檻並降為 `LOW_RELATIVE`。 |
| **4. TMR 切換瞬態階躍與長漂移遮蔽** | 從三探頭切換為兩探頭均值時可能產生單步階躍；超長週期緩慢漂移可能逐步拉高 168h MAD。 | Phase 1 採極簡對稱 3h 恢復規則，不額外建置複雜狀態機濾波器；於 `EvidenceSnapshot` 保留三探頭原始值供人工複核。 |
| **5. 單點無冗餘場域復電靜音風險** | 無 TMR 場域在復電 2 小時冷卻窗內若同時發生真實災害，可能被暖機抑制規則暫時靜音。 | TMR 場域已放行多探頭一致偏離；無冗餘單點場域於 `EvidenceSnapshot` 與審計日誌顯式揭露冷卻期靜音狀態。 |
| **6. 本機看板存取與寫入邊界** | Streamlit 無內建認證；多視窗同時寫入 JSONL 具交錯風險。 | 強制僅綁定 `--server.address 127.0.0.1` 供單人本機審計，讀取採 `last-write-wins`；多使用者權限與資料庫留待 Phase 2。 |
| **7. PLC 安全控制隔離** | 防止任何開發誤用導致程式寫入現場設備。 | `DecisionRecord` 硬鎖 `plc_write_enabled: Literal[False]`，且 `pyproject.toml` 禁止引入任何 Modbus / OPC-UA / PLC 寫入依賴，資料層採唯讀隔離。 |

---

## Non-Functional Requirements

- **資料隱私與本機執行**：私人場域 CSV 僅於本機處理，不呼叫外部雲端 API；Streamlit 強制綁定 `127.0.0.1`。
- **效能基準**（單機多核 CPU、無 GPU 依賴，參考基準 4 核以上 x86-64/ARM64）：單一場域（2,000–3,000 小時）向量化因果回放須於 **5 秒內**完成；20 seeds × 4 類 × 2 強度合成評測須於 **60 秒內**完成。
- **可重現性**：所有隨機注入強制使用顯式種子 `list(range(20))`，提供單一 CLI 指令 `python -m aiot_engine run-all` 重現全部產出。

---

## Additional Resources

- [solution-report.md](../../solution-report.md)（Phase 1 Re-baselining 腦力激盪定案簡報）
- [adversarial-audit-report.md](../../adversarial-audit-report.md)（先前版本 64 項審查發現與 25 項致命問題對照依據）

---

## Future Improvements

- **Phase 2 監督式驗證、線上滾動校準與保養租約**：當 `outputs/feedback_log.jsonl` 於影子模式（僅記錄決策與人工回饋、不介入現場告警流程之並行觀察期）累積達標真實標籤（單場域 ≥ 30 筆有效標註且實測誤報率達標）後，再評估引入線上滾動校準、雙向 Operator Ack Maintenance Lease（TTL 抑制重複派單）與多步風險預測。
- **多使用者部署與規格書對接**：若後續開放內網多人使用，再導入認證、TLS 與 SQLite/PostgreSQL；取得感測器出廠規格書與 PLC 編碼手冊後，直接填入 `configs/sites/*.yaml` 升級硬性量程檢核。

---

## Detailed Implementation Plan

### Phasing & Checkpoints（分階段實施與中間驗收）

- **Phase 0（Git 初始化、專案骨架與契約）**：於工作目錄初始化 Git（`git init`）；建立 `pyproject.toml`、套件 `__init__.py`、`__main__.py`、`configs/sites/*.yaml` 與 `aiot_engine/contracts/schemas.py`。
  - *Checkpoint*：`pip install -e ".[dev]"`、`python -m aiot_engine --help` 與 `pytest tests/test_contracts_safety.py -v` 全數通過。
- **Phase 1（攝取與向量化因果特徵）**：實作 `ingestion/loader.py` 與 `causal_features/pipeline.py`。
  - *Checkpoint*：`pytest tests/test_ingestion.py -v` 與 `ruff check aiot_engine tests` 退出碼為 0。
- **Phase 2（Stage A/B/C 核心與 `專家系統.csv` 端對端驗證）**：實作 `trust/engine.py`、`diagnosis/engine.py`、`decision/router.py`。
  - *Checkpoint*：`pytest tests/test_prefix_invariance.py tests/test_online_replay_equivalence.py tests/test_tmr_degradation.py -v` 零失敗零跳過。
- **Phase 3（多場域降級、解耦評測與 CLI）**：實作 `evaluation/injector.py`、`evaluation/benchmark.py` 與 `cli.py`，完成三場域合成 fixture E2E 與本機私人 CSV 實機驗證。
  - *Checkpoint*：`pytest tests/ -v --cov=aiot_engine.contracts --cov=aiot_engine.ingestion --cov=aiot_engine.causal_features --cov=aiot_engine.trust --cov=aiot_engine.diagnosis --cov=aiot_engine.decision --cov-fail-under=85` 與 `python -m aiot_engine verify-outputs` 通過。
- **Phase 4（單檔 Streamlit 審計看板與文件）**：實作 `ui/app.py` 與 `README.md`。
  - *Checkpoint*：啟動 `streamlit run ui/app.py --server.address 127.0.0.1` 驗證三視圖與 `outputs/feedback_log.jsonl` 寫入累計。

### Target Files to Create

> **工作目錄現況註記**：實地核對確認舊版 `src/`、`dashboard-web/`、`outputs/dashboard.html` 與 `.git` 已不存在於專案根目錄 `./`，故本計畫無待刪除項目，直接於乾淨目錄建立以下檔案；真實私人場域 CSV 透過 CLI `--data-dir ./data`（或外部資料路徑）掛載，不複製進 Git 版控。

#### 1. `pyproject.toml`（Create）
- **Type / Scope**：Python 專案建置與依賴宣告（非 lockfile）
- **Proposed Changes**：設定 `[build-system]`（`setuptools>=68`）、`[tool.setuptools.packages.find] include = ["aiot_engine*"]`、Python `>=3.11`、核心依賴（`numpy`、`pandas`、`scipy`、`pydantic>=2.6`、`pyyaml`、`streamlit`）、`[project.optional-dependencies] dev`（`pytest`、`pytest-cov`、`ruff`）、console script `aiot-engine = "aiot_engine.cli:main"`，以及 `[tool.ruff]`（`target-version = "py311"`, `line-length = 100`）與 `[tool.pytest.ini_options]`。

#### 2. 套件初始化與模組入口檔（Create）
- `aiot_engine/__init__.py`、`aiot_engine/__main__.py`（呼叫 `aiot_engine.cli:main` 以支援 `python -m aiot_engine`）
- `aiot_engine/contracts/__init__.py`、`aiot_engine/ingestion/__init__.py`、`aiot_engine/causal_features/__init__.py`、`aiot_engine/trust/__init__.py`、`aiot_engine/diagnosis/__init__.py`、`aiot_engine/decision/__init__.py`、`aiot_engine/evaluation/__init__.py`

#### 3. `configs/sites/c22_aquaculture.yaml`、`configs/sites/syg_river.yaml`、`configs/sites/yc1_factory.yaml`（Create）
- **Type / Scope**：三場域能力宣告設定檔（`SiteCapabilityManifest`）
- **Proposed Changes**：各自宣告 `site_id`、`csv_filename`（`專家系統.csv`、`三爺宮溪.csv`、`育成一厰.csv`）、`calibration_end_timestamp`、必要時間／感測欄位清單、演算法預設常數（`alarm_budget_per_week: 2.0`, `cooldown_hours: 12` 等）、`unverified_assumptions`，以及場域專屬設定（`c22_aquaculture` 宣告 4 組 TMR 群組；`syg_river` 宣告 Benson-Krause 欄位對應與淡水預設；`yc1_factory` 宣告選填鄰站對照檔 `育成北側.csv`、`東北角.csv`）。

#### 4. `aiot_engine/contracts/schemas.py`（Create）
- **Type / Scope**：Pydantic v2 邊界契約與自訂例外
- **Proposed Changes**：定義 `SchemaValidationError` 例外、列舉（`TrustState`、`SourceMode`、`SafetyRoute`、`ActionType`、`RiskLevel`、`ConfidenceTier`、`EventType`、`VerdictCode`）以及不可變模型 `SiteCapabilityManifest`、`DiagnosisEvent`、`EvidenceSnapshot`、`DecisionRecord`（8 項業務決策欄＋7 項系統稽核欄、`extra="forbid"` 禁止 `magnitude`、`plc_write_enabled: Literal[False] = False`、確定性 `decision_id` 產生函式 `make_decision_id()`）、`HitlFeedbackRecord`。

#### 5. `aiot_engine/ingestion/loader.py`（Create）
- **Type / Scope**：異質 CSV 攝取與整點標準化
- **Proposed Changes**：實作 `load_site_csv(path: Path, manifest: SiteCapabilityManifest) -> tuple[pd.DataFrame, dict]`：使用標準庫 `codecs` 與 `csv.Sniffer` 偵測 UTF-16LE/UTF-8-SIG 與分隔符，依 `日期`/`小時` 定位表頭並抽離上方元資料列；向後因果歸併 `(t-1h, t]` 建立連續 `+08:00` 整點網格；重複時間戳保留最後一筆並回傳稽核摘要字典；缺必要欄直接拋 `SchemaValidationError`。

#### 6. `aiot_engine/causal_features/pipeline.py`（Create）
- **Type / Scope**：向量化嚴格因果特徵管線
- **Proposed Changes**：實作 `compute_causal_features(df: pd.DataFrame, manifest: SiteCapabilityManifest) -> pd.DataFrame` 與薄封裝 `compute_step_features(history_df: pd.DataFrame, row_t: pd.Series, manifest: SiteCapabilityManifest) -> dict`：嚴格使用 `[t-W, t-1]` 計算同小時因果中位數（`< 4` 點退回 24h 短視窗、仍不足標 `WARMING_UP`）、滑動 MAD（`scipy.stats.median_abs_deviation(..., scale="normal")`）、容差 `1e-9` 之 `const_run_len`（遇 `NaN` 重置）、per-channel `outage_duration_h` 與 `hours_since_reconnect`。

#### 7. `aiot_engine/trust/engine.py`（Create）
- **Type / Scope**：Stage A 感測可信度與 TMR 2-of-3 自動降級引擎
- **Proposed Changes**：實作 `run_trust_stage(df, features_df, manifest) -> tuple[pd.DataFrame, list[DiagnosisEvent]]`：執行單點硬檢查（線上凍結不回寫、已宣告量程／飽和檢查）、TMR 感知復電冷卻窗（多探頭一致偏離不靜音），以及相對歷史基準殘差之 TMR 2-of-3 自動降級（含尺度地板 `scale_floor`、3h 進入／3h 對稱恢復、多探頭異常升級 `UNTRUSTED_FALLBACK`）；回傳 `trust_trace` DataFrame（落盤存 `trust_trace.csv`）與感測故障事件清單。

#### 8. `aiot_engine/diagnosis/engine.py`（Create）
- **Type / Scope**：Stage B 因果診斷與場域函式分派引擎
- **Proposed Changes**：實作 `DiagnosisEngine`（`fit_calibration(cal_df, trust_df)` 與 `diagnose(df, trust_df, features_df) -> list[DiagnosisEvent]`）：隔離 `UNTRUSTED` 通道；依 manifest 呼叫通用因果殘差、Benson-Krause 淡水物理守恆函式或鄰站中位數差值對照函式；以 1D 二分搜尋在 `timestamp <= calibration_end_timestamp` 區段反推遲滯雙門檻（$\theta^*$ / $0.7\theta^*$）滿足 `alarm_budget_per_week`（`< 14` 天退回預設門檻 `4.5` 並降為 `LOW_RELATIVE`）；組裝摘要型 `EvidenceSnapshot`。

#### 9. `aiot_engine/decision/router.py`（Create）
- **Type / Scope**：Stage C JNC 安全分流路由
- **Proposed Changes**：實作 `DecisionRouter.route(events: list[DiagnosisEvent], manifest: SiteCapabilityManifest) -> list[DecisionRecord]`：依 Technical Plan §3 Stage C 靜態對照表映射欄位、以 `(site_id, device, event_type)` 套用 `cooldown_hours` 去重、生成確定性 `decision_id` 並強制通過 `DecisionRecord` 驗證。

#### 10. `aiot_engine/evaluation/injector.py` 與 `aiot_engine/evaluation/benchmark.py`（Create）
- **Type / Scope**：解耦多種子故障注入與公平基線評測
- **Proposed Changes**：
  - `injector.py`：僅依校準期選通道，於測試區段以 `seeds = list(range(20))` 注入 4 類故障 × 2 強度（邊界／明顯）。
  - `benchmark.py`：直接呼叫生產引擎對比同等前處理之 `CausalSeasonalRolling3Sigma + 3h Persistence` 基線，輸出 Event Recall、Mean Detection Delay、Sensor Fault Isolation Rate（t 分布 95% CI）與 `realized_fp_per_week` 至 `outputs/<site_id>/eval_summary.json` 與 `eval_report.md`。

#### 11. `aiot_engine/cli.py`（Create）
- **Type / Scope**：標準庫 `argparse` 單一 CLI 入口
- **Proposed Changes**：提供 `run-site --config <yaml> --data-dir <dir> --output-dir <dir>`、`run-all --data-dir <dir> --output-dir <dir>`（寫入 `outputs/<site_id>/{decisions.jsonl, trust_trace.csv, ingestion_audit.json, eval_summary.json, eval_report.md}`）與 `verify-outputs --output-dir <dir>`（驗證所有輸出檔存在、逐行通過 `DecisionRecord` Schema、且 `eval_summary.json` 含 20 seeds CI，任一失敗回傳非零退出碼）。

#### 12. `ui/app.py`（Create）
- **Type / Scope**：單檔 Streamlit 審計與 HITL 回饋看板（`st.tabs` 三分頁）
- **Proposed Changes**：直接匯入 `aiot_engine.contracts.schemas`，掃描 `outputs/<site_id>/` 呈現場域總覽、單一事件 `EvidenceSnapshot` 與即時索引之 `trust_trace.csv` 時序圖（`st.line_chart`），以及 4 類 HITL 回饋按鈕與選填備註（附加寫入 `outputs/feedback_log.jsonl`，讀取採 `last-write-wins` 並顯示累計已審核筆數，0 筆顯示 `尚無回饋`）。

#### 13. `tests/` 自動化測試套件（Create）
- `tests/conftest.py`：提供不依賴私人 CSV 的確定性合成多場域資料夾具（涵蓋 TMR、物理守恆、單點與暖機斷線情境）。
- `tests/test_ingestion.py`：驗證 UTF-16LE/`\t`、UTF-8-SIG/`,`、元資料跳過、重複時間戳稽核與缺欄拋 `SchemaValidationError`。
- `tests/test_contracts_safety.py`：驗證 `magnitude` 必拋 `ValidationError`、`plc_write_enabled` 不可為 `True`、`precision_disclaimer` 必填與確定性 `decision_id`。
- `tests/test_prefix_invariance.py`：驗證凍結校準參數後，將 `t+1..T` 替換為極端值或截斷，`1..t` 所有輸出逐欄相等；並驗證 `fit_calibration` 不存取 `t > T_cal`。
- `tests/test_online_replay_equivalence.py`：驗證 `compute_step_features` 與批次 `compute_causal_features` 於浮點容差內逐欄一致。
- `tests/test_tmr_degradation.py`：驗證固定靜態偏置不誤殺、零 MAD 尺度地板防崩潰、3h 進入／3h 對稱恢復、多探頭一致復電不靜音與雙探頭異常升級 `UNTRUSTED_FALLBACK`。
- `tests/test_evaluation_fairness.py`：驗證注入器僅存取校準期選通道、評測器直接呼叫生產引擎類別與 20 seeds 可重現性。

#### 14. `README.md`（Create）
- **Type / Scope**：安裝、資料掛載與操作手冊
- **Proposed Changes**：記載環境安裝、私人資料掛載參數（`--data-dir ./data`）、單一指令重現回放與評測、本機控制台啟動指令（`--server.address 127.0.0.1`）及 Phase 1 精度與安全邊界聲明。

### Verification Plan

- **Compilation / Environment Check**：`pip install -e ".[dev]"` 成功，且 `python -m aiot_engine --help` 與 `aiot-engine --help` 皆正常輸出子命令。
- **Unit Tests（零失敗、零跳過）**：執行 `pytest tests/ -v -W error` 並確認摘要中 `0 skipped, 0 failed`。
- **Static Analysis & Linting**：`ruff check aiot_engine tests ui` 退出碼為 0（零違規）。
- **Core Module Test Coverage**：
  `pytest --cov=aiot_engine.contracts --cov=aiot_engine.ingestion --cov=aiot_engine.causal_features --cov=aiot_engine.trust --cov=aiot_engine.diagnosis --cov=aiot_engine.decision --cov-report=term-missing --cov-fail-under=85`
- **E2E / Integration（雙軌驗證）**：
  1. **合成 Fixture 自動化 E2E（CI 必過，不依賴私人檔案）**：以 `tests/conftest.py` 產出之臨時資料目錄執行 `python -m aiot_engine run-all --data-dir <tmp_fixture_dir>` 與 `python -m aiot_engine verify-outputs`，退出碼皆為 0。
  2. **本機私人 CSV 實機驗收**：執行 `python -m aiot_engine run-all --data-dir ./data` 與 `python -m aiot_engine verify-outputs`，確認各場域皆產出合法檔案，並檢視 `eval_report.md` 確認 20-seed 95% CI 與基線對比（若未優於基線則依 G5 執行回退紀錄）。
  3. **Streamlit 人工回饋驗證**：啟動 `streamlit run ui/app.py --server.address 127.0.0.1`，展開任一事件之 `EvidenceSnapshot` 並點選任一 HITL 回饋碼，確認 `outputs/feedback_log.jsonl` 新增合法 JSON 行且重整頁面後累計筆數正確更新。

---

<!-- Provenance: Drafted & revised via EGM (Brainstorm -> Draft -> Stages 5-9 Review -> Resolve). -->

*Drafted and Revised with EGM*
