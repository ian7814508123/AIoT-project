# JNC AIoT Phase 1：雙文件專案導讀與偏離舊文件清理

*   **Author:** Ian
*   **Status:** Implemented
*   **Date:** 2026-12-16

--------------------------------------------------------------------------------

## Overview

本設計為 JNC AIoT Phase 1 建立一套**雙文件專案導讀架構**，並同步**清除與現行研究方法及程式實作產生偏離的舊文件**：

1. **跨部門共識導讀（`docs/PROJECT_BRIEF.md`）**：面向非技術同事（主管、PM、場域維運與現場操作員），不使用程式術語，集中說明專案解決的痛點、只看過去資料的因果原則、三層安全邊界（絕不自動寫入 PLC）、7 個場域的能力差異、實際可信範圍與限制，以及人工確認（HITL）如何為下一階段累積真實標籤。
2. **工程技術導讀手冊（`docs/TECHNICAL_GUIDE.md`）**：面向開發與研究同事，完整串接 `data/*.csv` 讀取與前處理、嚴格單向因果特徵、Stage A/B/C 演算法與門檻校準、Starlette 唯讀 API 與 React Ops Console（`console/`）架構、20-seed 評測與實際限制（如 `c22_aquaculture` 門檻飽和與單點場域隔離上限）。
3. **偏離舊文件清理**：將工作區內仍殘留舊版架構（`src/*.py`、`dashboard-web/`、單檔 Streamlit 為主力）、過時場域數（僅列 3 場域）或未同步數據的歷史文件予以刪除，使整個專案維持單一真相來源（Single Source of Truth）。

## The Problem

目前專案已經完成 Phase 1 重建與 2026-12-16 二次審計修正，但文件層仍存在兩個結構性問題：

1. **單一文件無法同時滿足技術與非技術讀者**
   - 技術同事需要追 `cli.py`、`trust/engine.py`、`diagnosis/engine.py`、`decision/router.py`、`api/server.py` 與測試邊界，卻常在散落的設計稿與報告之間來回翻找。
   - 非技術同事打開現有文件會立即遇到 MAD、TMR 2-of-3、Starlette、Pydantic `Literal[False]` 等實作名詞，難以快速判斷系統「能做什麼、不能做什麼、為什麼安全」。
   - 若將兩類內容強行塞進同一份文件，非技術讀者容易在技術段落中斷，技術讀者也得過濾過多比喻。

2. **工作區殘留多份與現行研究方法及實作偏離的舊文件**
   - `docs/designs/jnc-aiot-phase1-rebaselining.md`：仍停留在初期 3 場域規劃、以 `ui/app.py`（Streamlit）為主力前端、測試紀錄為 19/19 等舊狀態，與現行「全 7 場域 + Starlette API + React `console/` + 23/23 測試」明顯偏離。
   - `primprove.md`：為簡報畫面檢核用的臨時修改紀錄，非正式專案架構文件。
   - `presentation.md` 與 `presentation.html`：內含舊版數據（例如舊版 C22 隔離率 `92.1%`、測試 `20/20`、未拆解 Stage A/B 的總誤報敘事），須待新的處理腳本演算出最新 `outputs/` 檔案後再統一更新數據，目前先與核心文件區隔並標記為待同步簡報。
   - `adversarial-audit-report.md`：記錄已刪除舊版 `src/*.py` 與 `dashboard-web/` 的審查報告，雖已加上歷史說明，但容易讓新進同事混淆是否仍屬現行系統問題。

## Goals

*   **Goal 1（非技術共識門檻）**：非技術同事能在 5 分鐘內透過 `docs/PROJECT_BRIEF.md` 正確回答四件事：系統只看過去資料不預測未來、絕不自動控制現場設備（PLC）、7 個場域各自的監測能力與限制（例如魚塭門檻飽和與羊舍單點無備援），以及 HITL 四類確認按鈕的作用。
*   **Goal 2（技術上手效率）**：新加入的工程或研究同事能透過 `docs/TECHNICAL_GUIDE.md` 在 15 分鐘內對齊端對端資料流（`data/*.csv` → `aiot_engine/` 各模組 → `outputs/` → `api/server.py` → `console/src/`），並直接執行驗證指令（`ruff`、`pytest`、`run-all`、`verify-outputs`、`serve`）。
*   **Goal 3（維持單一資料來源）**：雙文件內所有場域數（7 場域）、測試數（23/23、覆蓋率 88.15%）與評測指標（Recall、感測故障隔離率、製程事件保留率、Stage B FP/wk vs Stage A Bg/wk）100% 對齊 2026-12-16 實測輸出，且明確揭露不對稱條件與系統限制。
*   **Goal 4（清理偏離舊文件）**：盤點並刪除與現行研究方法及實作產生偏離的舊文件，消除專案內的過時數據與矛盾敘事。

## Non-Goals

*   不修改任何 `aiot_engine/`、`console/`、`configs/sites/` 或 `tests/` 程式碼與系統行為。
*   不撰寫 Phase 2 才要納入的功能規格（多步未來預測、感測器 RUL 剩餘壽命、控制幅度、設備自動寫入或財務 ROI 試算）。
*   不在非技術文件中為了追求「好聽」而隱瞞實際短板（例如 `c22_aquaculture` 校準門檻達 `15.0σ` 上限、單點場域如 `do22340_goat` 隔離率僅 35.0%、`yc1_north` 因缺值 82.4% 跳過評測）。

## Open Questions

*   目前沒有待決定的事項（`adversarial-audit-report.md`、`primprove.md` 與 `docs/designs/jnc-aiot-phase1-rebaselining.md` 已定案列入刪除清單並由 Git 保存歷史；`研究方法與流程規劃.md`、`solution-report.md` 與 `docs/USER_GUIDE.md` 保留並更新跨連結；`presentation.md` / `presentation.html` 保留待新處理腳本產出新 output 後再行更新數據）。

## Critical User Journeys (CUJs)

### CUJ 1: 非技術同事（主管／PM／現場人員）建立專案共識

*   **Given**: 同事剛接觸本專案，對 AIoT 感測數據、統計模型與程式架構不熟悉，需了解系統能交付什麼成果與運作邊界。
*   **When**: 開啟 `docs/PROJECT_BRIEF.md`，依序閱讀「解決什麼現場問題」、「系統如何保護現場（三層分流）」、「7 個場域能做與不能做的邊界」與「人工確認如何發揮價值」。
*   **Then**: 能直接說出系統為何不控制 PLC、為什麼有時候只顯示「已隔離」而不報異常、以及為什麼需要操作員在控制台按下 4 類回饋按鈕，無須額外請工程師口頭翻譯。

### CUJ 2: 技術同事接手開發、除錯或驗證

*   **Given**: 工程師或研究員已配置 Python 3.11+（`.venv`）與工作區程式碼，準備追蹤數據管線或修改模型／前端。
*   **When**: 開啟 `docs/TECHNICAL_GUIDE.md`，依資料處理流章節對應 `ingestion/loader.py` → `causal_features/pipeline.py` → `trust/engine.py` → `diagnosis/engine.py` → `decision/router.py` → `evaluation/` → `api/server.py` → `console/src/`，並依書面指令執行測試與本地啟動。
*   **Then**: 能精準定位任意事件（`DecisionRecord`）是由哪一段規則產生、了解 `calibration_saturated` 與 `Stage A/B` 拆解邏輯，並順利跑通 `ruff`、`pytest` 與 `aiot_engine verify-outputs`。

### CUJ 3: 文件維護者在專案更新後保持單一真相

*   **Given**: 專案後續新增場域、調整評測腳本或重跑 `run-all` 產生新的 `outputs/*/eval_report.md`。
*   **When**: 維護者依規範檢查文件邊界，刪除任何過時或矛盾的歷史草稿，並同步更新 `docs/PROJECT_BRIEF.md` 與 `docs/TECHNICAL_GUIDE.md` 的關鍵數字與對外連結。
*   **Then**: 工作區內不存在互相打架的舊版指標、過時目錄名稱或失效連結。

## Technical Plan (Architecture)

### 1. 資訊架構與閱讀分流

以根目錄 [README.md](../README.md) 作為單一入口，依讀者角色分流至兩份核心導讀文件，並統一引用專案研究文件與實測產出：

```mermaid
flowchart TD
    ENTRY["README.md（專案唯一入口與快速啟動）"]
    ENTRY -->|"非技術同事 / 主管 / PM / 現場維運"| BRIEF["docs/PROJECT_BRIEF.md\n（非技術共識導讀：痛點、三層防護、7 場域邊界、HITL 價值）"]
    ENTRY -->|"工程師 / 研究員 / 審計人員"| TECH["docs/TECHNICAL_GUIDE.md\n（技術導讀手冊：raw data 流、Stage A/B/C、前後端與評測）"]

    BRIEF -->|"現場實際點按操作"| USER["docs/USER_GUIDE.md\n（操作與判讀手冊）"]
    TECH -->|"研究脈絡與演進"| METH["研究主題.md / 研究方法與流程規劃.md / solution-report.md"]
    TECH -->|"實測數據單一來源"| OUT["outputs/&lt;site_id&gt;/eval_report.md &amp; pytest"]
```

### 2. 雙文件內容規格

*   **全域寫作規範（強制）**：兩份文件（包含 `docs/PROJECT_BRIEF.md` 與 `docs/TECHNICAL_GUIDE.md`）**嚴格禁止出現行銷口號或自創包裝名詞**（例如「不偷看未來有憑有據」、「七大場景驗證」、「三段安全護欄」、「感測器健康防火牆」等空洞用語）。所有技術與業務段落皆須直接寫出實際機制、輸入輸出條件、模組名稱與實測數據（例如改寫為「僅使用過去視窗 `[t-W, t-1]`」、「7 個場域實測資料」、「三種安全分流路線」）。

#### 文件一：`docs/PROJECT_BRIEF.md`（非技術與跨部門共識導讀）

*   **語言規範**：禁止出現程式碼檔名、程式變數、Python/JS 套件名或統計公式縮寫；所有機制一律使用現場與業務語言描述。
*   **固定章節結構**：
    1. **一句話說清楚我們在做什麼**：只用過去的感測紀錄判斷「現在是探頭壞了還是現場異常」，並附上歷史走勢圖給人確認，絕不直接控制機台。
    2. **解決哪四個現場痛點**：斷線缺值、壞探頭誤導判斷、沒有歷史維修工單的真實限制、告警洗版與誤控風險。
    3. **三層保護與安全分流（不寫入 PLC 的承諾）**：以白話說明「自動備援（排程保養）」「請人確認」「退回現場既有安全保護（立即派修）」，對齊 `AI 提出決策 ｜ SCADA 呈現 ｜ PLC 保留安全連鎖`。
    4. **7 個場域各自的監測能力與誠實限制**：逐一列出魚塭 C22、三爺宮溪、育成一廠、東北角、工地、羊舍、育成北側的監測方式與限制（明確揭露魚塭門檻飽和 `15.0σ` 仰賴硬體備援、羊舍單點無備援僅能抓出 35% 硬故障、育成北側缺值逾 82% 不做壓力測試）。
    5. **現場人員 3 步驟與人工確認（HITL）的長期價值**：說明 4 類回饋按鈕如何把現場經驗存下來，成為下一階段建立預測功能的基礎標籤。
    6. **Phase 1 做什麼 vs. 刻意不做什麼**：明確切分「相對基線偏離與可信度分流」與「延後至 Phase 2 的多步預測、RUL 與財務金額試算」。

#### 文件二：`docs/TECHNICAL_GUIDE.md`（工程與研究技術導讀手冊）

*   **目標讀者**：負責管線開發、演算法驗證、前後端整合與評測的技術同事。
*   **固定章節結構**：
    1. **全域契約與開發環境**：介紹 `aiot_engine/contracts/schemas.py`（Pydantic v2 `extra="forbid"`、`plc_write_enabled: Literal[False]`、8 業務欄位 + 7 審計欄位）與環境注意事項（須使用 `.venv\Scripts\python.exe -m pytest` 避免 editable path 找不到模組）。
    2. **raw_data 端對端資料處理流**：
       *   `ingestion/loader.py`：BOM 編碼偵測、跳過 metadata 列、欄名正規化（取 ` - ` 後半）、補齊 `+08:00` 每小時整點時間軸、`is_row_missing` 與 `ingestion_audit.json`。
       *   `causal_features/pipeline.py`：嚴格單向 `[t-W, t-1]` 視窗（7 天同時段中位數 fallback 24h 中位數、向量化 `sliding_window_view` MAD × 1.4826 與 `scale_floor`、斷線與復電計時）。
       *   Stage A `trust/engine.py`：硬故障旗標（`MISSING` / `OUT_OF_RANGE` / `SATURATED` / `ONLINE_FREEZE`）、TMR 群組復電冷卻窗（多探頭同向偏離不靜音）、TMR 2-of-3 相對殘差投票與 3h 恢復條件、硬體重啟次數偵測，輸出 `trust_trace.csv`。
       *   Stage B `diagnosis/engine.py`：`_tmr_secondary_channels()` 過濾代表通道、校準期（`<= calibration_end_timestamp`）每週告警預算二分搜尋、`calibration_saturated` 飽和揭露、Benson-Krause 溶氧物理公式、`spatial_peer_compare` 並列對照。
       *   Stage C `decision/router.py`：靜態分流表、2h 連續事件壓抑與 12h 冷卻去重、固定可重現的 `decision_id` 與 `decisions.jsonl`。
    3. **前後端系統架構**：離線批次（`cli.py`）產生 `outputs/<site_id>/` → 本機 ASGI 服務（`api/server.py`，Starlette + Uvicorn，唯讀回放並僅允許 `POST /api/feedback` 寫入 `outputs/feedback_log.jsonl`）→ React + Tailwind + Recharts 控制台（`console/dist`）與備用 Streamlit 看板（`ui/app.py`）。
    4. **前端展示與互動邏輯（`console/src/`）**：`App.jsx`（URL 狀態同步與側欄狀態燈號邏輯）、`OverviewPanel.jsx`（同心圓健康圖、審核進度儀表、飽和警示條與 Stage A/B 拆解表）、`EventInspector.jsx` + `eventNarrative.js`（優先序排序、動態 `/trace` 切窗與工程摘要白話翻譯）、`EvidenceChart.jsx`（雙 Y 軸自動切換與雙環異常標記）。
    5. **評測機制與真實限制拆解（`evaluation/`）**：說明 `injector.py`（5 類注入含 `process_event`）與 `benchmark.py`（`stage_b_fp_per_week` 同口徑比較 vs `stage_a_alerts_per_week`、`clean_test_background`、基線 `attribution_supported = False`），並完整列出 7 場域最新實測數據表與 CI 驗證指令（`ruff`、`pytest -W error` 23/23、覆蓋率 88.15%、`verify-outputs`）。

### 3. 偏離舊文件處置分類表

| 檔案路徑 | 偏離現行研究方法／實作之處 | 處置方式 |
| :--- | :--- | :--- |
| `docs/designs/jnc-aiot-phase1-rebaselining.md` | 停留在「僅驗證 3 場域」、技術棧寫為全 Python 單檔 Streamlit `ui/app.py` 為主力、未反映 `console/` 與 2026-12-16 評測拆解。 | **直接刪除** |
| `primprove.md` | 簡報版面修復用的臨時筆記，含大量舊版簡報 CSS/Slide 備忘，非正式架構文件。 | **直接刪除** |
| `adversarial-audit-report.md` | 審查對象為已全部刪除之舊版 `src/*.py` 與 `dashboard-web/`；保留於工作區易使新同事誤解現行系統仍有 64 項舊問題（歷史已由 Git 版控保存）。 | **直接刪除** |
| `presentation.md` / `presentation.html` | 屬於對外簡報檔，目前內含舊版評測數據與敘事。 | **保留，待新處理腳本產出最新 `outputs/` 檔案後，再統一更新簡報數據** |
| `README.md`、`docs/USER_GUIDE.md`、`研究主題.md`、`研究方法與流程規劃.md`、`solution-report.md` | 主體已對齊 2026-12-16 實作；僅需移除其中指向 `docs/designs/jnc-aiot-phase1-rebaselining.md` 與 `adversarial-audit-report.md` 的斷開連結，並補上雙文件入口連結。 | **保留並同步更新連結** |

### 4. 單一真相來源與防漂移規則

*   **數據不手寫**：雙文件中所有測試數、覆蓋率與場域指標，皆須直接引用最近一次 `pytest` 與 `outputs/<site_id>/eval_report.md` 實測結果。
*   **更動即同步**：未來若修改 `aiot_engine/` 評測邏輯、`configs/sites/*.yaml` 或重跑 `run-all`，須同步檢查 `docs/PROJECT_BRIEF.md` 與 `docs/TECHNICAL_GUIDE.md`；任何取代性設計文件定案後，舊版草稿立即刪除不留存複本。

## Alternatives Considered

### Alternative A：單一文件上下分層（前半非技術摘要 ＋ 後半技術細節）

*   **Pros**：僅需維護單一檔案，分享與入口管理較單純。
*   **Cons**：單檔篇幅過長；實務上非技術讀者常只讀前半、工程師直接跳後半，若缺乏嚴格隔離，前半的簡化描述與後半的演算法邊界仍易產生理解落差。
*   **Reason for Rejection**：Rejected by author — 已明確選定拆成雙文件以徹底隔離技術與非技術受眾。

### Alternative B：單一文件同節雙視角對照（每章皆先白話結論再接技術機制）

*   **Pros**：跨部門討論時可對照同一章節編號進行溝通。
*   **Cons**：技術讀者閱讀資料流時會不斷被重複的白話背景打斷；非技術讀者仍會頻繁接觸程式碼模組名稱與統計公式，視覺與認知干擾高。
*   **Reason for Rejection**：Rejected by author — 閱讀節奏受干擾，受眾分離度不如雙文件清楚。

### Alternative C：保留全部偏離舊文件並僅於檔頭加上「已過時」警語

*   **Pros**：保留工作區內所有歷史草稿與舊版審查報告，無須刪除檔案。
*   **Cons**：工作區長期殘留過時目錄名稱（`src/*.py`、`dashboard-web/`）、僅列 3 場域的規劃與過時評測數據，新進同事或工具搜尋時極易誤讀；歷史版本實際上已由 Git 提交紀錄保存。
*   **Reason for Rejection**：Rejected by author — 依規定凡與現行研究方法及實作產生偏離的舊文件直接刪除，避免多版本並存造成誤導。

--------------------------------------------------------------------------------

## Non-Functional Requirements

*   **不需啟動系統即可閱讀**：`docs/PROJECT_BRIEF.md` 與 `docs/TECHNICAL_GUIDE.md` 皆須能在未啟動本地服務或未閱讀原始程式碼的前提下獨立理解核心邏輯。
*   **連結與資料安全**：雙文件內不得出現失效相對路徑（斷鏈），亦不得複製貼上任何私人場域 `./data/*.csv` 的原始敏感數據紀錄片段。

--------------------------------------------------------------------------------

## Detailed Implementation Plan

以下列出執行本設計時所有需新增、修改與刪除的檔案清單，實作時嚴格遵守「零行銷口號／零自創名詞」與「單一真相來源」規範：

### Target Files to Create / Modify / Delete

#### 1. `docs/PROJECT_BRIEF.md` (Create)
*   **Type / Scope**: 非技術與跨部門共識導讀文件（Markdown）
*   **Proposed Changes**: 依 Technical Plan 撰寫非技術同事與管理層專用導讀，涵蓋專案定位、四類現場問題、三種安全分流路線與不寫入 PLC 原則、7 個場域能力與誠實限制（魚塭門檻飽和 `15.0σ`、羊舍隔離率 `35.0%`、育成北側跳過評測）、操作員 3 步驟與 HITL 四類回饋價值、Phase 1 vs. Phase 2 邊界。全文不使用程式碼檔名、套件名或口號式術語。

#### 2. `docs/TECHNICAL_GUIDE.md` (Create)
*   **Type / Scope**: 工程與研究技術導讀手冊（Markdown）
*   **Proposed Changes**: 依 Technical Plan 撰寫技術同事專用導讀，完整說明 `contracts/schemas.py`（8+7 欄位與型別鎖死）、`raw_data` 端對端管線（`loader.py` → `causal_features/pipeline.py` → `trust/engine.py` → `diagnosis/engine.py` → `decision/router.py`）、前後端架構（`cli.py` + Starlette `api/server.py` + React `console/src/` + 備用 `ui/app.py`）、評測機制（`injector.py` 與 `benchmark.py` 拆解 `Stage B FP/wk` vs `Stage A Bg/wk`）、7 場域 2026-12-16 實測表，以及開發與驗證指令（含 `.venv\Scripts\python.exe -m pytest` 注意事項）。

#### 3. `README.md` (Modify)
*   **Type / Scope**: 專案根目錄唯一入口文件
*   **Proposed Changes**: 移除第 3 行指向已刪除舊設計檔 `./docs/designs/jnc-aiot-phase1-rebaselining.md` 的連結，新增導讀入口區塊，依讀者角色直接連結至 `./docs/PROJECT_BRIEF.md`（非技術／跨部門）、`./docs/TECHNICAL_GUIDE.md`（工程／研究）與 `./docs/USER_GUIDE.md`（現場操作）。

#### 4. `研究方法與流程規劃.md` (Modify)
*   **Type / Scope**: 研究方法與實測基準文件
*   **Proposed Changes**: 移除第 4 行指向舊設計檔 `./docs/designs/jnc-aiot-phase1-rebaselining.md` 的連結，改連至 `./docs/TECHNICAL_GUIDE.md`（現行系統實作導讀）與本定案設計文件 `./docs/project-onboarding-dual-docs.md`。

#### 5. `solution-report.md` (Modify)
*   **Type / Scope**: Phase 1 定案解決方案紀錄
*   **Proposed Changes**: 移除第 6、12、53 行指向已刪除 `./adversarial-audit-report.md` 的 Markdown 超連結，改為純文字標註（註明該份 2026-12-12 舊版審查紀錄已由 Git 版控歷史保存），防止工作區出現斷鏈。

#### 6. `docs/USER_GUIDE.md` (Modify)
*   **Type / Scope**: 現場操作與數據判讀手冊
*   **Proposed Changes**: 於檔頭導覽補充連結至 `./PROJECT_BRIEF.md`（理解系統安全原則與邊界）與 `./TECHNICAL_GUIDE.md`（工程架構背景），形成雙向互連。

#### 7. `docs/designs/jnc-aiot-phase1-rebaselining.md` (Delete)
*   **Type / Scope**: 過時系統設計規格
*   **Proposed Changes**: 刪除檔案。理由：內容停留在初期 3 場域規劃、以單檔 Streamlit (`ui/app.py`) 為主力前端，且未反映 Starlette + `console/` 與 2026-12-16 評測拆解，已由 `docs/TECHNICAL_GUIDE.md` 與本設計取代。

#### 8. `primprove.md` (Delete)
*   **Type / Scope**: 簡報畫面檢核臨時筆記
*   **Proposed Changes**: 刪除檔案。理由：僅為早期簡報樣式與版面修復之臨時備忘，非正式專案文件且與現行結構無關。

#### 9. `adversarial-audit-report.md` (Delete)
*   **Type / Scope**: 舊版程式碼（`src/*.py`、`dashboard-web/`）審查報告
*   **Proposed Changes**: 刪除檔案。理由：審查對象早已全面刪除，保留於工作區易誤導新進同事；歷史追溯已保存於 Git 提交紀錄。

*(註：`presentation.md` 與 `presentation.html` 列為保留，待新的處理腳本演算出最新 `outputs/` 檔案後再另案統一更新簡報數據。)*

### Verification Plan

*   **靜態文字與禁令檢查**：搜尋 `docs/PROJECT_BRIEF.md` 與 `docs/TECHNICAL_GUIDE.md`，確認「不偷看未來有憑有據」、「七大場景驗證」、「三段安全護欄」、「感測器健康防火牆」等禁止詞彙出現次數為 0，且 `docs/PROJECT_BRIEF.md` 不含 Python/JS 檔案路徑或程式碼變數名。
*   **斷鏈與殘留舊詞檢查**：檢查所有 `.md` 檔案中的相對路徑連結目標皆真實存在，且不存在誤指 `jnc-aiot-phase1-rebaselining.md`、`adversarial-audit-report.md`、`primprove.md`、`dashboard-web/` 或 `19/19` 之過時敘述。
*   **數據單一真相核對**：逐欄比對 `docs/PROJECT_BRIEF.md`、`docs/TECHNICAL_GUIDE.md` 與 `outputs/*/eval_report.md`（7 場域 Recall、隔離率、保留率、Stage B FP/wk、Stage A Bg/wk）及 `pytest` 實測結果（23/23 通過、覆蓋率 88.15%），確認數值完全一致。
*   **既有機制回歸確認**：確認 `git status` 未改動任何 `aiot_engine/`、`console/`、`configs/` 或 `tests/` 程式，且 `ruff check aiot_engine tests ui` 與 `python -m pytest tests/ -q -W error` 仍全數通過。

--------------------------------------------------------------------------------

*Drafted with EGM*
