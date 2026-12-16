# JNC AIoT Phase 1：工程與研究技術導讀手冊

> **適用對象**：後端／演算法工程師、研究員、前端開發者與系統審計人員  
> **延伸閱讀**：跨部門非技術導讀請見 [PROJECT_BRIEF.md](./PROJECT_BRIEF.md)；現場操作與判讀請見 [USER_GUIDE.md](./USER_GUIDE.md)；研究演進與評測方法論請見 [研究主題.md](../研究主題.md)、[研究方法與流程規劃.md](../研究方法與流程規劃.md) 與 [solution-report.md](../solution-report.md)。

---

## 1. 全域契約與開發環境

### 1.1 Pydantic v2 強型別安全契約（`aiot_engine/contracts/schemas.py`）

全系統所有輸入組態、階段事件、決策輸出與人工回饋皆由 `aiot_engine/contracts/schemas.py` 驗證，所有 Model 一律套用 `ConfigDict(extra="forbid", frozen=True)`，避免未定義的欄位（例如已移除的 `magnitude` 控制幅度欄位）混入系統：

- **`SiteCapabilityManifest`**：由 `configs/sites/*.yaml` 載入，集中宣告該場域之 `channels`（含 `min_value`、`max_value`、`saturation_value`、`scale_floor`）、`has_tmr` / `tmr_groups`、`physics_config`、`spatial_peers`、`telemetry_reboot_channel`、`skip_benchmark` 與演算法參數（`window_hours=168`、`freeze_min_hours=12`、`tmr_k_outlier=4.0`、`tmr_k_agree=2.5`、`tmr_persist_hours=3`、`warmup_hours=2`、`warmup_z_threshold=5.0`、`alarm_budget_per_week=2.0`、`cooldown_hours=12`）。其 `max_confidence_tier` 屬性依場域能力自動決定上限：`has_tmr → HIGH_RELATIVE`、`physics_config` 或 `spatial_peers → MEDIUM_RELATIVE`、其餘 `→ LOW_RELATIVE`。
- **`DecisionRecord`（8 業務欄位 ＋ 7 審計欄位）**：
  - **8 項 JNC 業務欄位**：`device`、`action`（`ActionType`: `INFO_LAYER_SWITCH` / `MAINTENANCE_INSPECTION` / `OPERATOR_CHECK`）、`timestamp`、`rationale`、`expected_effect`、`risk`（`RiskInfo(level, impact)`）、`human_confirm`（`HumanConfirmInfo(required, status)`）、`fallback`。
  - **7 項系統審計與安全欄位**：`decision_id`（由 `sha256(site_id|timestamp|device|action)[:16]` 產生的固定可重現 ID）、`site_id`、`safety_route`（`SafetyRoute`: `INFO_AUTO_DEGRADE` / `HITL_CONFIRM` / `FALLBACK_SAFE`）、`plc_write_enabled: Literal[False] = False`（型別層強制禁止 PLC 自動寫入）、`confidence_tier`、`precision_disclaimer`（非空驗證，預設 `僅偵測相對歷史基線偏離，不保證絕對精度`）、`evidence_snapshot`（`EvidenceSnapshot`，含 `window_start/end`、`raw_readings`、`causal_baseline`、`residual`、`scale_estimate`、`threshold_used`、`corroboration_summary`、`policy_trace`）。
- **`HitlFeedbackRecord`**：對應 4 類 `VerdictCode`（`SENSOR_FAULT`、`REAL_PROCESS_EVENT`、`NORMAL_FLUCTUATION_FP`、`SITE_MAINTENANCE`），含 `decision_id`、`site_id`、`reviewed_at`、`note`。

### 1.2 開發環境與執行注意事項

- **技術棧**：Python `3.11+`（`numpy`、`pandas`、`scipy`、`pydantic>=2.6`、`pyyaml`、`starlette>=0.40`、`uvicorn>=0.30`、`pytest`、`ruff`，另附 `streamlit` 備用看板）；前端位於 `console/`（React + Vite + Tailwind + Recharts，需 Node.js `20+`）。不引入 `scikit-learn`、`pyarrow` 或任何 Modbus / OPC-UA 寫入套件。
- **Windows 虛擬環境注意事項**：執行測試或 CLI 時，務必直接使用虛擬環境內的直譯器（例如 `.\.venv\Scripts\python.exe -m pytest` 或 `.\.venv\Scripts\python.exe -m aiot_engine ...`），避免系統全域 `pytest` 找不到 editable install 掛載的 `aiot_engine` 套件路徑。

```powershell
# 建立虛擬環境並掛載 editable 套件
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\pip.exe install -e . --no-deps
```

---

## 2. `raw_data` 端對端資料處理流

原始場域資料（`./data/*.csv`，列入 `.gitignore`）透過 `aiot_engine/cli.py` 的 `execute_site()` 依序通過以下五個嚴格單向因果模組，各階段皆禁止存取時刻 `t` 之後的未來資料：

```mermaid
flowchart LR
    CSV["data/*.csv"] --> LOAD["ingestion/loader.py\n+08:00 整點網格\ningestion_audit.json"]
    LOAD --> FEAT["causal_features/pipeline.py\n嚴格單向 [t-W, t-1]\n去季節與向量化 MAD"]
    FEAT --> STAGE_A["Stage A: trust/engine.py\n硬故障 / 復電冷卻 / TMR 2-of-3\ntrust_trace.csv"]
    STAGE_A -->|"TRUSTED / DEGRADED"| STAGE_B["Stage B: diagnosis/engine.py\n顯式凍結校準 / Benson-Krause / 鄰站對照"]
    STAGE_A -->|"Stage A 事件"| STAGE_C["Stage C: decision/router.py\n靜態分流 / 2h 連續壓抑 / 12h 去重\ndecisions.jsonl"]
    STAGE_B -->|"Stage B 事件"| STAGE_C
```

### 2.1 Stage 0a：資料讀取與時間軸標準化（`aiot_engine/ingestion/loader.py`）

- **編碼與分隔符偵測**：`_detect_encoding()` 檢查 `BOM_UTF16_LE` / `BOM_UTF16_BE` / `BOM_UTF8`，嚴格解碼；`_detect_delimiter()` 優先偵測 `\t`，否則使用 `csv.Sniffer`。
- **跳過元資料列與欄名正規化**：掃描前 15 列定位含 `日期` / `小時` 或 `timestamp` 的表頭列，上方列數記錄於 `metadata_rows_skipped`；`_normalize_col_name()` 針對含 `" - "` 的複合欄名取最後一段（例如 `裝置名 - DO1` → `DO1`）。
- **補齊每小時整點時間軸與稽核**：支援 `YYYY/M/D` 與 `M/D/YYYY` 解析（非整點 `timestamp` 以 `ceil("h")` 歸入下一個整點，不偷看未來），統一轉為 `+08:00` 台北時區（`TZ_TAIPEI`）；重複時間戳以 `keep="last"` 去重並抽樣紀錄；補齊連續 `freq="1h"` 每小時時間軸並產生布林欄 `is_row_missing`，缺少必要通道時直接拋出 `SchemaValidationError`。完整統計寫入 `outputs/<site_id>/ingestion_audit.json`。

### 2.2 Stage 0b：嚴格單向因果特徵（`aiot_engine/causal_features/pipeline.py`）

對 `manifest.channels` 中每個通道計算 `<ch>__<feature>` 欄位，嚴格限定視窗 `[t-W, t-1]`：

- **因果去季節基準（`_causal_seasonal_baseline`）**：取過去 7 天同一小時 `[t-24h, t-48h, ..., t-168h]` 有效值中位數；當有效點 `< min_valid_samples_seasonal`（預設 `4`）時，退回 `[t-24h, t-1]` 短視窗中位數；若仍不足則 `warming_up = True`。
- **向量化因果 MAD 尺度（`rolling_causal_mad_array`）**：先將殘差序列向右平移 1 步（`shifted[i] = values[i-1]`），左側補 `window - 1` 個 `NaN` 後以 `numpy.lib.stride_tricks.sliding_window_view` 建立 `(n, window)` 視窗，計算常態一致 MAD（乘以 `MAD_NORMAL_SCALE = 1.482602218505602`），並以 `max(ch_spec.scale_floor, manifest.scale_floor)` 作為下限（`scale_floor`），防止量化讀數 `MAD = 0` 導致除零。有效點 `< min_valid_samples_mad`（預設 `24`）時同步標記 `warming_up = True`。
- **線上狀態計數（`_compute_run_states`）**：由前向後逐筆計算 `const_run_len`（相鄰差值 `<= 1e-9`，遇 `NaN` 重置）、`outage_duration_h` 與 `hours_since_reconnect`。
- **線上逐筆等價封裝（`compute_step_features`）**：供單步推論與 `Online Replay Equivalence` 測試呼叫，確保與批次 `compute_causal_features` 逐欄一致。

### 2.3 Stage A：感測可信度與 TMR 2-of-3 自動降級（`aiot_engine/trust/engine.py`）

`run_trust_stage()` 輸出 `trust_trace.csv` 與 Stage A 事件清單：

- **單點硬故障檢查**：嚴格僅標記時刻 `t`（禁止回寫過去時刻），包含 `MISSING`（`NaN`）、`OUT_OF_RANGE`（超出 `min_value` / `max_value`）、`SATURATED`（達 `saturation_value`）、`ONLINE_FREEZE`（非 `telemetry_reboot_channel` 且 `const_run_len >= freeze_min_hours` 預設 `12`）。
- **TMR 群組復電冷卻窗（多探頭同向偏離不靜音）**：當 `1.0 <= hours_since_reconnect <= warmup_hours`（預設 `2`）且 `|residual| > warmup_z_threshold * scale`（預設 `5.0`）時，單點場域或 TMR 單探頭標記 `WARMUP_COOLDOWN` 抑制誤報；但若 TMR 3 探頭群組有 `>= 2` 支探頭在同方向偏離，強制取消冷卻抑制（`warmup_flag = False`），避免吞掉真實停電後水質驟降事件。
- **TMR 2-of-3 相對殘差投票與恢復條件**：
  - 使用各探頭相對自身因果基準的殘差 $\tilde{x}_i(t)$ 計算偏差，避免固定出廠偏置誤殺；以 168h 過去三對殘差差值 MAD 之最小值（搭配 `scale_floor`）作為成對尺度 $\hat{\sigma}_{\text{pair}}(t)$。
  - 單探頭硬故障或偏差超過 `tmr_k_outlier * pair_scale`（`4.0`）連續達 `tmr_persist_hours`（`3h`），且另兩支探頭互差在 `tmr_k_agree * pair_scale`（`2.5`）內 → 進入 `TMR_2OF3_DEGRADED`，融合輸出改採另兩健康探頭均值並發送 `TMR_SINGLE_OUTLIER`。
  - 被隔離探頭連續 `3h` 無硬故障且回到門檻內就會恢復納入計算；若兩探頭以上異常或另兩探頭分歧，禁止降級並升級為 `UNTRUSTED_FALLBACK`（`TMR_MULTI_FAULT`）。
- **硬體重啟次數偵測**：若場域宣告 `telemetry_reboot_channel`（如 `yc1_north`），只要偵測到開機次數增加（`v > prev_boot`）即產生 `SENSOR_HARD_FAULT` 事件。

### 2.4 Stage B：因果殘差診斷與顯式凍結校準（`aiot_engine/diagnosis/engine.py`）

- **訊號隔離與代表通道過濾**：僅允許 Stage A 狀態為 `TRUSTED` 或 `DEGRADED` 的讀數進入診斷；`_tmr_secondary_channels()` 在 3 探頭 TMR 群組中排除副通道（`members[1:]`），確保校準與推論均不對同一群組重複計數 3 次。
- **顯式凍結校準（`fit_calibration`）**：嚴格僅取 `df.index <= calibration_end_timestamp` 之資料。若非暖機有效天數 `< min_calibration_days`（`14` 天），退回保守門檻 `4.5` 並將 `effective_confidence_tier` 降為 `LOW_RELATIVE`。否則於 `[2.0, 15.0]` 執行 18 輪二分搜尋，找出經雙門檻遲滯（`theta` / `0.7 * theta`）與 `cooldown_hours`（`12h`）合併後滿足 `alarm_budget_per_week = 2.0` 的最小門檻；若於 `15.0` 上限仍超標，將 `calibration_saturated = True` 寫入摘要與 UI 警示。
- **領域函式分派（`diagnose`）**：
  - `benson_krause_do_sat_mg_l()`：適用 `syg_river`（淡水 `0 ppt`、`1 atm`），當實測溶氧與理論飽和溶氧相對誤差 `> 15%` 連續 `>= 3h` 時觸發 `PHYSICS_VIOLATION`。
  - `spatial_peer_compare`：適用 `yc1_factory`、`ne_coastal`、`yc1_north`，於 `EvidenceSnapshot.corroboration_summary` 並列呈現同時刻鄰站讀數與差值，僅供審計比對、**不產出補值**。

### 2.5 Stage C：靜態安全分流與事件去重（`aiot_engine/decision/router.py`）

`DecisionRouter.route()` 將合併排序後的 Stage A/B 事件映射為 `DecisionRecord` 並輸出至 `outputs/<site_id>/decisions.jsonl`：

- **雙層去重規則**：以 `(site_id, device, event_type)` 為鍵，若同類事件與前一次觀測間隔 `<= 2h`（`episode_gap`），視為同一持續性故障並壓抑重複開單；故障解除後重新觸發時，仍受 `cooldown_hours = 12h` 限制。
- **靜態分流表（`_ROUTING_TABLE`）**：
  - `TMR_SINGLE_OUTLIER` → `INFO_AUTO_DEGRADE` / `INFO_LAYER_SWITCH` / `MEDIUM`
  - `TMR_MULTI_FAULT` → `FALLBACK_SAFE` / `MAINTENANCE_INSPECTION` / `HIGH`
  - `SENSOR_HARD_FAULT` → `FALLBACK_SAFE` / `MAINTENANCE_INSPECTION` / `HIGH`
  - `PHYSICS_VIOLATION` → `HITL_CONFIRM` / `OPERATOR_CHECK` / `MEDIUM`
  - `RESIDUAL_ANOMALY` → `HITL_CONFIRM` / `OPERATOR_CHECK` / `MEDIUM`

---

## 3. 前後端系統架構

本系統採「離線批次計算 ＋ 本機唯讀回放 API ＋ 靜態單頁控制台」三段分離架構，API 預設強制綁定 `127.0.0.1:8000`：

1. **離線批次管線（`aiot_engine/cli.py`）**：
   - 子指令：`run-site`、`run-all`、`verify-outputs`、`serve`。
   - 每個場域獨立輸出至 `outputs/<site_id>/`，包含 5 個必備檔案：`ingestion_audit.json`、`trust_trace.csv`、`decisions.jsonl`、`eval_summary.json`、`eval_report.md`。
2. **本機 ASGI 服務（`aiot_engine/api/server.py`，Starlette + Uvicorn）**：
   - 唯讀讀取 `configs/sites/*.yaml` 與 `outputs/<site_id>/`（`trust_trace.csv` 以記憶體 `trace_cache` 快取，NaN 轉 `None` 符合 RFC-8259 JSON）。
   - 唯一寫入端點為 `POST /api/feedback`，以 Pydantic `HitlFeedbackRecord` 驗證後附加寫入 `outputs/feedback_log.jsonl`（讀取時以最後一次寫入為準，即 `last-write-wins`）。
   - API 端點清單：
     - `GET /api/health`：回傳模式、`plc_write_enabled: false` 與 `precision_disclaimer`。
     - `GET /api/sites`：聚合 7 場域能力宣告、事件統計、審核進度、`source_mode_counts`、`ingestion_audit` 與 `eval_summary`。
     - `GET /api/sites/{site_id}/decisions`：回傳該場域全部 `DecisionRecord` 並附加最新 `feedback`。
     - `GET /api/sites/{site_id}/trace?channels=...&start=...&end=...`：動態切窗回傳 `trust_trace.csv` 序列。
     - `GET /api/feedback`、`POST /api/feedback`、`GET /api/feedback/export.csv`（UTF-8 BOM CSV）。
   - 若 `console/dist` 存在，自動掛載 `StaticFiles(html=True)` 於根路徑 `/`。
3. **前端介面**：
   - 主力介面：React + Vite + Tailwind + Recharts 控制台（`console/`，建置輸出至 `console/dist`）。
   - 備用介面：單檔 Streamlit 審計看板（`ui/app.py`），供不建置 Node.js 時之輕量檢視。

---

## 4. 前端展示與互動邏輯（`console/src/`）

| 檔案路徑 | 核心職責與實作細節 |
| :--- | :--- |
| `console/src/App.jsx` | 管理 URL 查詢參數雙向同步（`?site=&tab=&event=`），載入 `/api/sites` 與 `/api/sites/{site_id}/decisions`；側欄依待確認數與 `fallback_count` 動態切換狀態燈號（紅燈「需派修」、藍燈「N 待確認」、綠燈「已確認」）。 |
| `console/src/components/OverviewPanel.jsx` | 呈現單一場域總覽：以 `source_mode_counts` 繪製感測數據健康比例圖（`RAW` / `TMR_2OF3_DEGRADED` / `UNTRUSTED_FALLBACK`）、半圓刻度審核進度儀表（`ReviewProgressGauge`）、校準飽和警示條（當 `calibration_saturated === true` 時明示 `15.0σ` 上限），以及可收合之 20-seed 評測對照表（拆解 Stage B FP/wk 與 Stage A Bg/wk，並對不支援歸因之基線標示 `不支援`）。 |
| `console/src/components/EventInspector.jsx` 與 `console/src/utils/eventNarrative.js` | 事件清單支援依分流路線、審核狀態、排序與關鍵字（`useDeferredValue`）篩選；選取事件後動態呼叫 `/api/sites/{site_id}/trace` 擷取異常前後時間窗，並由 `buildEventNarrative()` 將 `EvidenceSnapshot` 與英文工程摘要翻譯為現場白話判讀，同時將原始欄位收合於底部查核區；底部提供 4 類 HITL 回饋按鈕串接 `POST /api/feedback`。 |
| `console/src/components/EvidenceChart.jsx` | 以 Recharts `ComposedChart` 繪製多通道實測實線與因果基準虛線（`__baseline`），當副通道量級與主通道相差 `>= 3` 倍時（如 `DO` vs. `DO%`）自動啟用右側 Y 軸，並以 `ReferenceLine` 與雙環 `ReferenceDot` 標示觸發點。 |

---

## 5. 評測機制與真實限制拆解（`aiot_engine/evaluation/`）

### 5.1 獨立故障注入與同口徑基線對照

- **獨立故障注入器（`evaluation/injector.py`）**：
  - `select_eligible_channels_from_cal()` 嚴格僅存取 `t <= calibration_end_timestamp` 挑選有效通道與尺度（至少 72 筆非缺值且標準差 `> 1e-6`）。
  - 於測試段（`t > calibration_end_timestamp`）以固定種子 `range(20)`、`events_per_seed = 5`、`min_gap_hours = 48` 注入兩類強度（`borderline` / `clear`）之事件：基本注入類型包含 `spike`、`process_event`（平滑 8 小時鐘形偏移，不觸發量程／凍結硬故障）、`freeze`、`nonlinear_drift`；TMR 場域額外包含 `tmr_common_mode`（雙探頭共模干擾），且 `process_event` 會同時對 TMR 的 3 支探頭施加同方向偏移。
- **公平基線與拆解計分（`evaluation/benchmark.py`）**：
  - 直接呼叫生產類別（`compute_causal_features` → `run_trust_stage` → `DiagnosisEngine` → `DecisionRouter`），對照共用完全相同因果前處理與每週告警預算的 `CausalSeasonalRolling3SigmaBaseline`（`persist_hours = 3`）。
  - 指標採 20 seeds 之平均與 95% t-信賴區間（`_t_ci_95`）；明確拆解 `stage_b_fp_per_week`（與基線同口徑之殘差誤報）與 `stage_a_alerts_per_week`（背景原有之感測硬故障與備援切換維運告警），並額外回報無注入測試段之 `clean_test_background`。基線不具備故障 vs. 製程分流能力，其歸因欄位固定標記 `attribution_supported = False`（報告顯示 `N/A（不支援）`）。

### 5.2 全 7 場域 2026-12-16 實測結果與系統限制

以下數據直接同步自各場域 `outputs/<site_id>/eval_report.md`（20 seeds，`alarm_budget = 2.0 / week`）：

| 場域 ID | 校準門檻 $\theta^*$ | 強度 | 引擎 Recall (95% CI) | 基線 Recall | 感測故障隔離率 | 製程事件保留率 | Stage B FP/wk (引擎 / 基線) | Stage A Bg/wk |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `c22_aquaculture` | `15.0` **(SATURATED)** | `borderline` | 0.730 `[0.637, 0.823]` | 0.350 | 95.0% | 100.0% | 3.83 / 1.68 | 21.97 |
| `c22_aquaculture` | `15.0` **(SATURATED)** | `clear` | 0.750 `[0.665, 0.835]` | 0.420 | 95.0% | 100.0% | 3.82 / 1.94 | 21.98 |
| `syg_river` | `14.4756` | `borderline` | 0.780 `[0.684, 0.876]` | 0.280 | 72.1% | 76.5% | 5.48 / 0.85 | 6.18 |
| `syg_river` | `14.4756` | `clear` | 0.850 `[0.759, 0.941]` | 0.420 | 75.4% | 76.5% | 5.46 / 0.89 | 6.17 |
| `yc1_factory` | `6.2879` | `borderline` | 0.810 `[0.727, 0.893]` | 0.380 | 73.3% | 100.0% | 3.01 / 0.71 | 0.98 |
| `yc1_factory` | `6.2879` | `clear` | 0.910 `[0.846, 0.974]` | 0.670 | 70.4% | 100.0% | 2.97 / 0.76 | 0.98 |
| `cb13505_construction` | `4.7065` | `borderline` | 0.830 `[0.760, 0.900]` | 0.480 | 54.6% | 100.0% | 3.73 / 1.04 | 0.21 |
| `cb13505_construction` | `4.7065` | `clear` | 0.930 `[0.884, 0.976]` | 0.710 | 65.0% | 100.0% | 3.75 / 1.10 | 0.25 |
| `ne_coastal` | `5.0587` | `borderline` | 0.850 `[0.790, 0.910]` | 0.420 | 67.5% | 80.0% | 1.74 / 2.15 | 2.98 |
| `ne_coastal` | `5.0587` | `clear` | 0.940 `[0.886, 0.994]` | 0.610 | 55.4% | 85.0% | 1.75 / 2.22 | 3.00 |
| `do22340_goat` | `5.6035` | `borderline` | 0.887 `[0.830, 0.945]` | 0.545 | 28.7% | 100.0% | 0.72 / 0.00 | 0.10 |
| `do22340_goat` | `5.6035` | `clear` | 1.000 `[1.000, 1.000]` | 0.797 | 35.0% | 100.0% | 0.84 / 0.24 | 0.24 |
| `yc1_north` | 跳過評測 | — | `skip_benchmark = true`（缺值率 `82.4%`，387 / 2,200 小時） | — | — | — | — | — |

**必須明確掌握的三大工程限制**：
1. **`c22_aquaculture` 校準門檻飽和**：校準期原生波動大，Stage B 門檻在 `15.0σ` 上限處仍超出每週 2 次預算（`calibration_saturated = true`），且背景 Stage A 告警高達 `22.18/wk`（乾淨測試段）；該場域的故障隔離高度依賴 TMR 2-of-3 硬體冗餘。
2. **單點場域隔離率上限**：無 TMR 亦無物理公式時（如 `do22340_goat`），對於不觸發量程或凍結的緩慢漂移無法在 Stage A 區分為探頭故障，感測故障隔離率僅 `28.7%～35.0%`，其餘均保守轉送 `HITL_CONFIRM`。
3. **高缺值短天期站點**：`yc1_north` 缺值率 `82.4%`，`skip_benchmark = true` 跳過無統計效力之 20-seed 合成評測。

### 5.3 CI 驗證與本機操作指令

現行自動化驗證基準：`ruff check` 0 違規、`pytest -W error` **23/23 全數通過**、核心 6 模組（`contracts`、`ingestion`、`causal_features`、`trust`、`diagnosis`、`decision`）測試覆蓋率 **88.15%**（門檻 `>= 85%`）。

```powershell
# 1. 靜態檢查
.\.venv\Scripts\ruff.exe check aiot_engine tests ui

# 2. 完整自動化測試（含 Prefix Invariance、Online Replay Equivalence、契約與 API 測試）
.\.venv\Scripts\python.exe -m pytest tests/ -v -W error

# 3. 核心模組測試覆蓋率檢查
.\.venv\Scripts\python.exe -m pytest --cov=aiot_engine.contracts --cov=aiot_engine.ingestion --cov=aiot_engine.causal_features --cov=aiot_engine.trust --cov=aiot_engine.diagnosis --cov=aiot_engine.decision --cov-report=term-missing --cov-fail-under=85

# 4. 執行全 7 場域因果回放與 20-seed 評測，並驗證所有產出契約
.\.venv\Scripts\python.exe -m aiot_engine run-all --data-dir ./data --output-dir ./outputs
.\.venv\Scripts\python.exe -m aiot_engine verify-outputs --output-dir ./outputs

# 5. 啟動本機 Ops Console（127.0.0.1:8000）
.\.venv\Scripts\python.exe -m aiot_engine serve --host 127.0.0.1 --port 8000
```
