# JNC AIoT Phase 1 Re-baselining：因果可解釋診斷與安全決策分流引擎

* **Author:** Ian
* **Date:** 2026-12-13
* **狀態：** Brainstorm 定案（已鎖定 5 項核心工程決策）
* **依據文件：** 2026-12-12 舊版程式碼審查紀錄（`adversarial-audit-report.md`，已自工作區清除並由 Git 版控歷史保存）、[研究主題.md](./研究主題.md)、[研究方法與流程規劃.md](./研究方法與流程規劃.md)、JNC AIoT 系統閉環與安全控制架構

---

## Overview

本方案針對 2026-12-12 舊版審查紀錄（已由 Git 版控歷史保存）揭露的 64 項審查問題（含 25 項致命問題），全面淘汰既有缺陷作法，重新定義 Phase 1 的研究方法與工程實作邊界。

在「私人公司實測感測資料、欄位高度不對稱、環境干擾多、且缺乏歷史維修工單（CMMS）與儀器規格書」的真實條件下，本階段**暫緩多步未來預測、剩餘壽命（RUL）估計與財務金額節省宣稱**，聚焦於兩個可被嚴格驗證的核心能力：

1. **過去資料的因果可解釋性**：對每個時間點的異常判斷，輸出可追溯的基準值、殘差、冗餘對照證據與規則命中路徑。
2. **可套用到未來新資料的決策形成機制**：嚴格遵守 JNC 安全控制原則（`AI 提出決策 | SCADA 呈現、告警與管理流程 | PLC 保留安全連鎖與緊急控制`），將不對稱且含干擾的感測資料轉化為精簡後的標準決策紀錄，並依可信度安全分流至「資訊層自動降級（明載演算法）」、「人工確認」或「Fallback 降級保護」，同時透過 SCADA/HITL 回饋累積第一批真實維修標籤。

執行策略採**獨立場域分治**：先以資料最完整的 `data/專家系統.csv`（2,698 小時，具 TMR 三重冗餘水質探頭、微氣候與 CPM 電表）打穿端對端因果管線，再以 `data/三爺宮溪.csv`（物理守恆）與 `data/育成一厰.csv`（跨站空間對照）驗證同一套決策引擎在缺乏硬體冗餘時的自動降級能力。技術棧開放採用標準 Python 科學運算與測試套件（`numpy`、`pandas`、`scipy`、`scikit-learn`、`pytest`）。

---

## Analysis

### 1. 架構契約與安全邊界（對齊 JNC 三層分級）

管線強制切分為三個單向、不可逆的因果階段：

`Raw Stream (≤ t)` → **Stage A：感測器可信度層（Sensor Trust）** → **Stage B：因果異常診斷層（Causal Diagnosis）** → **Stage C：JNC 決策與安全分流層（Decision & Safety Router）**

- **訊號隔離鐵律**：凡在 Stage A 被判定為「不可信／疑似感測器故障」（如凍結、量程越界、單探頭離群）的訊號，**禁止**進入 Stage B 被誤診為環境或製程災害；它只能觸發「資料層降級」與「感測器檢修建議」。
- **Phase 1 精簡版 JNC 決策欄位（移除無意義的「幅度」欄位）**：
  - 由於 Phase 1 暫緩預測模型且無歷史控制介入紀錄，無法推算物理上成立的致動器控制「幅度」。為避免保留空殼欄位造成誤導，Phase 1 直接**刪除 `幅度` 欄位**，標準決策輸出鎖定為 8 欄：
    `設備 (device) / 動作 (action) / 時間 (timestamp) / 理由 (rationale) / 預期效果 (expected_effect) / 風險 (risk) / 人工確認 (human_confirm) / Fallback (fallback)`。
  - 動作限縮為三類：**資料層切換**、**維運檢修建議**、**操作員查核告警**；`預期效果` 限縮為可核對的資料品質或風險隔離說明。
- **實體設備自動執行硬鎖與「資訊層自動降級」明確演算法**：
  - Phase 1 對**任何實體設備／PLC 寫入**強制鎖死為 `DISABLED`。
  - 唯一允許自動執行的低風險動作限於**純資訊層降級**，其演算法必須完全確定且可審計：
    1. **TMR 三重冗餘自動降級演算法（適用 `專家系統.csv` 同質三探頭 $x_1, x_2, x_3$）**：
       - 在時刻 $t$，僅使用 $t$ 當下有效讀數與過去歷史視窗 $[t-W, t]$（嚴格因果，預設 $W=168\text{h}$）：
         - 計算即時三通道中位數 $m(t) = \text{median}(x_1(t), x_2(t), x_3(t))$ 與各通道偏差 $\delta_i(t) = |x_i(t) - m(t)|$。
         - 計算三通道成對差值的因果穩健尺度 $\hat{\sigma}_{\text{pair}}(t) = 1.4826 \cdot \text{MAD}_{[t-W, t-1]}(x_a - x_b)$（排除已標記凍結／缺失點）。
         - **單探頭離群條件**：僅有一支探頭 $i^*$ 滿足「Stage A 標記硬故障（凍結／歸零／越界）**或** $\delta_{i^*}(t) > k \cdot \hat{\sigma}_{\text{pair}}(t)$ 連續達 $P$ 小時（如 $P=3\text{h}$）」，同時**其餘兩支探頭互差** $|x_j(t) - x_l(t)| \le k_{\text{agree}} \cdot \hat{\sigma}_{\text{pair}}(t)$。
         - **自動降級動作（Info-Layer Auto-Exec）**：將融合輸出 $\hat{x}_{\text{fused}}(t)$ 切換為 $\frac{1}{2}(x_j(t) + x_l(t))$，標記 `source_mode = "TMR_2OF3_DEGRADED"`、`excluded_channel = i*`，並同步產生「感測器檢修工單（人工確認）」。
         - **保護性升級（Fallback）**：若兩支以上探頭同時異常，或剩餘兩支探頭互差超標，**禁止自動降級**，改標記 `source_mode = "UNTRUSTED_FALLBACK"`，回退維持 PLC 既有安全邏輯並發出高優先人工查核告警。
    2. **空間鄰站對照機制（適用 `育成一厰.csv` 等具鄰站對照場域）**：
       - 註記：Phase 1 最終實作採行更保守之零依賴原則，不引入 `scikit-learn` Huber 回歸補值，改於 Stage B `EvidenceSnapshot.corroboration_summary` 並列呈現同時刻鄰站讀數與差值（`spatial_peer_compare`）供操作員人工比對，**不產出替代數值、嚴禁作為自動控制輸入**（回歸補值列為 Phase 2 評估項）。

### 2. 既有程式碼全面刪除與重建紀律

舊管線（`src/etl.py`、`src/diag_l1_l2.py`、`src/diag_l3_rca.py`、`src/pred_trajectories.py`、`src/benchmark_injection.py`、`src/decision_engine.py`、`src/sim_replay.py` 與舊前端假預測／假底數元件）累積 25 項致命問題，修補成本高於重建且極易殘留隱性洩漏。

- **全面刪除舊作法**：刪除舊 `src/*.py` 管線與舊 `dashboard-web/` 中的 RUL、多步預測、財務節省試算及假底數（`baseTp=16, baseFp=1`），從乾淨模組架構重建：`contracts/`、`causal_features/`、`trust/`、`diagnosis/`、`decision/`、`evaluation/`、`tests/`，並以 `console/` 實作精簡版 Ops Console。（執行刪除前已確認 Git 提交紀錄完整，2026-12-12 舊版審查紀錄之歷史追溯已由 Git 版控保存。）
- **自動化因果測試（`tests/`）為合入門檻**：
  1. **Prefix Invariance Test**：對任一截斷時間點 $t$，將 $X_{t+1..T}$ 替換為極端雜訊或直接截斷，斷言 $1..t$ 的 Sensor Trust、異常分數與決策輸出完全一致（誤差為 0）。
  2. **Online Replay Equivalence Test**：逐小時（step-by-step）餵入與批次因果回放的輸出必須完全一致。

### 3. 獨立場域分治與能力降級（Site Capability Manifest）

為避免把 `專家系統.csv` 的 TMR 特例綁死成全系統假設，引擎將證據來源抽象為四層可插拔的 **Evidence Providers**：
1. `hardware_tmr`（硬體冗餘投票：`專家系統.csv`）
2. `physics_conservation`（物理守恆殘差：`三爺宮溪.csv`）
3. `spatial_peer`（跨站空間對照：`育成一厰.csv`）
4. `single_series_sanity`（單點時序檢查：量程、凍值、突變率、復電冷卻窗——所有場域保底層）

每個場域透過設定檔宣告自身可用證據層；缺乏高階冗餘時，引擎自動降低診斷可信度上限並保守分流至「人工確認」或「維持 PLC 原邏輯」。

### 4. 可解釋性設計（單一事件可審計）

每一筆決策紀錄必附結構化 **Evidence Snapshot**：
- 觸發時刻 $t$ 原始值與因果參考視窗區間；
- 當時基準值、殘差、尺度估計與門檻；
- 冗餘／物理／空間對照原始數值；
- 安全分流與自動降級演算法追蹤（Policy Trace）。

### 5. 防堵循環驗證與正式驗收標準

1. **注入器與偵測器解耦**：獨立故障注入規格涵蓋感測故障（`spike` 單點突波、`freeze` 凍值、`nonlinear_drift` 非線性緩慢漂移、`tmr_common_mode` 雙探頭共模干擾）與真實製程事件（`process_event` 平滑鐘形偏移），並區分邊界（`borderline`）與明顯（`clear`）兩種強度。
2. **同等前處理公平基線**：基線（滾動 $3\sigma$＋濾波）必須與主方法使用完全一致的因果去季節前處理。若主方法在多種子（≥ 20 seeds）95% 信賴區間內未優於基線，直接採用較簡潔者；且基線不支援的歸因指標須明載 `N/A（不支援）`。
3. **正式驗收指標**：採用**固定每週誤報上限（Alarm Budget）下的事件檢出率（Event Recall）、平均檢出延遲（Detection Delay）與歸因正確率（感測器故障 vs. 環境／製程異常）**，取代易失真的點對點 F1。

### 6. 核心矛盾與結構性消解

| 核心矛盾 | 傳統妥協（為何失敗） | 本方案的結構性消解 |
| :--- | :--- | :--- |
| **無歷史維修標籤** vs. **需要驗證閉環決策** | 用自家規則標記真值（循環驗證） | **HITL 標籤飛輪**：SCADA 人工確認提供 4 類單鍵回饋碼（`感測器故障` / `真實環境或製程事件` / `正常波動誤報` / `現場保養中`），寫入 `feedback_log` 累積第一批真實標籤。 |
| **7 場域欄位不對稱** vs. **可複用決策機制** | 硬做跨領域遷移或各寫一套硬編碼腳本 | **Site Capability Manifest**：統一核心引擎，由場域宣告可用證據層並自動降級信心上限與安全分流。 |
| **告警疲勞** vs. **漏報失信** | 憑感覺調魔術常數 | **誤報預算校準**：在嚴格訓練期依每週最大可承受告警數反推門檻，並搭配遲滯與冷卻窗（Cooldown / Hysteresis）。 |

### 7. 明確揭露之精度與語義邊界

- **無規格書之絕對偏置邊界**：系統所有輸出與文件必須明示「**僅偵測相對歷史基線偏離，不保證絕對精度**」（在無校正紀錄下，僅能假設感測器初始基線為準確；TMR 與物理守恆僅能檢出單探頭相對偏離或跨欄位物理矛盾，無法檢出多探頭自第一天起同步漂移之共模絕對偏置）。
- **未確認編碼假設**：`羊舍.csv` `2/4` 狀態碼、`專家系統.csv` 水車功率降載是否為正常節電排程、`SC1~3` 單位等，在場域確認前一律標示為「待確認假設」。

---

## Goals vs. Non-Goals

* **In-Scope Goals（Phase 1 必達目標）：**
  1. 全面清除舊有缺陷管線與假預測元件，重建乾淨模組與 `pytest` 因果驗證套件（Prefix Invariance + Online Replay Equivalence）。
  2. 以 `專家系統.csv` 完成端對端因果異常診斷、Evidence Snapshot、明載演算法之資訊層 TMR 自動降級與精簡版 8 欄 JNC 決策輸出（含 4 類 HITL 回饋欄位）。
  3. 以同一核心引擎搭配 `SiteCapabilityManifest`，在 `三爺宮溪.csv` 與 `育成一厰.csv` 驗證無 TMR 時的能力降級與 Fallback 保護。
  4. 建立去耦合公平基線與多種子（≥ 20 seeds）獨立合成故障評測，報告固定每週誤報上限下的事件檢出率、檢出延遲、歸因正確率與 95% 信賴區間。
  5. 同步建置精簡版 `console/` Ops Console（僅保留可解釋診斷、證據快照、安全分流與 HITL 審核匯出），達成程式碼、輸出與畫面單一真相來源。

* **Out-of-Scope Non-Goals（Phase 1 明確暫緩）：**
  1. 多步未來趨勢預測、感測器 RUL 預測與反事實 What-If 模擬。
  2. 決策輸出中的「幅度」欄位，以及對任何實體設備／PLC 的自動控制寫入。
  3. 任何財務節省金額（NTD）、ROI 或未經實證的成本降幅宣稱。
  4. 7 場域跨領域遷移學習、深度學習時序模型與分散式串流叢集。

---

## Alternatives Weighed

1. **原地修補既有 `src/*.py` 或移至 `legacy/` 保留（Rejected by author）**
   - *理由*：舊作法存在 25 項致命問題（因果洩漏、硬編碼劇本、無據經濟乘數、前端假底數）；作者明確決定全面刪除舊作法以徹底切斷舊債與口徑污染（由 Git 版本紀錄保留歷史追溯）。
2. **在 JNC 決策 Schema 中保留 `幅度` 欄位並填入 `N/A`（Rejected by author）**
   - *理由*：作者評估無法量化或無意義的欄位應直接刪除，避免保留空殼欄位造成審查與實作誤解。
3. **跨 7 場域統一無監督機器學習平台（Rejected）**
   - *理由*：在無標籤、極小樣本與感測結構高度不對稱條件下，黑盒分數無法提供單一事件審計證據，也無法安全區分感測器故障與真實環境事件。
4. **單場域垂直打穿＋場域能力宣告與明載演算法之資訊層降級（Selected）**
   - *理由*：兼顧工程可行性、嚴格因果可驗證性與 JNC SCADA/PLC 安全分界，並透過 HITL 回饋為 Phase 2 累積真實標籤。

---

## Key Decisions & Staging for Next Steps

### 已定案之關鍵決策（Resolved Key Decisions）

1. **JNC 決策欄位精簡**：Phase 1 直接刪除無意義／無法評估之「幅度」欄位；「預期效果」限縮為資料品質與風險隔離說明。
2. **低風險自動執行邊界與演算法透明化**：全面鎖死實體設備／PLC 自動寫入；僅開放「資訊層自動降級」（如 TMR 2-of-3 切換、空間鄰站展示補值），且演算法步驟、門檻與保護升級條件皆明載於規格與 Policy Trace。
3. **精度邊界聲明**：在文件與系統輸出明確標示「僅偵測相對歷史基線偏離，不保證絕對精度」（無規格書下僅能假設感測器初始基線準確）。
4. **正式驗收標準**：採固定每週誤報上限下之事件檢出率、檢出延遲與歸因正確率（多種子 ≥ 20 seeds 之 95% CI），且須優於同等因果前處理之公平基線。
5. **徹底清理舊作法**：全面刪除舊有缺陷 `src/*.py` 管線與 `dashboard-web/` 假預測／RUL／經濟試算／假底數元件，從乾淨模組重建，並以 `console/` 取代舊戰情室介面。

### 分階段實施藍圖（Staging）

- **Stage 0（確認 Git 備份、全面清理與契約凍結）**：確認 Git 狀態已留存紀錄後刪除舊缺陷程式碼與前端假元件；定義 8 欄 `DecisionRecord` Schema、`SiteCapabilityManifest` 與 4 類 HITL 回饋碼；建立 `tests/` 因果遮蔽（Prefix Invariance）與逐筆等價（Online Replay Equivalence）測試框架。
- **Stage 1（`專家系統.csv` 端對端打穿）**：實作嚴格因果前處理、TMR Sensor Trust 與 2-of-3 自動降級演算法、因果殘差診斷與 Evidence Snapshot、JNC 8 欄決策分流；完成去耦合公平基線與多種子獨立故障注入評測。
- **Stage 2（獨立場域能力降級驗證）**：不更動核心決策引擎，新增 `三爺宮溪.csv`（物理守恆）與 `育成一厰.csv`（跨站對照）的能力宣告檔與 Evidence Provider，驗證降級行為與因果測試全數通過。
- **Stage 3（Shadow Mode 與前端對齊）**：建置精簡版 `console/` Ops Console 僅呈現可解釋診斷、證據快照、安全分流與 HITL 審核匯出；明訂 Phase 2 解鎖預測模組與實體自動控制的量化前置門檻（累積真實 HITL 標籤數與實測誤報率門檻）。

---

## Phase 1 二次審計修訂紀錄（2026-12-16）

針對程式碼與評測腳本進行二次檢查後，已完成以下 4 項修正以確保工程誠信與指標透明：
1. **Stage B 校準通道一致性**：修正 `DiagnosisEngine.fit_calibration` 未過濾 TMR 副通道（導致 3 倍計數）的問題，並明確揭露 `c22_aquaculture` 校準門檻在 `15.0σ` 處飽和（`calibration_saturated = true`）。
2. **納入製程事件評測**：`injector.py` 新增 `process_event` 注入，與 `sensor_fault` 分開計分，同時驗證「感測故障正確隔離率」與「製程事件保留率（不被誤隔離）」。
3. **拆解同口徑誤報率與移除基線 0% 假設**：`benchmark.py` 將引擎誤報拆分為與基線同口徑之 `stage_b_fp_per_week` 與背景維運 `stage_a_alerts_per_week`（另附無注入測試段基準），並將基線不支援的歸因指標改標為 `N/A（不支援）`。
4. **前端與文件同步**：更新 `console/src/components/OverviewPanel.jsx` 表格、飽和提示與判讀說明，並對齊 `研究主題.md`、`研究方法與流程規劃.md` 與 `adversarial-audit-report.md` 之歷史標註。
