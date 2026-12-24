# JNC AIoT Phase 1：因果可解釋異常診斷與安全決策分流系統

本專案對齊 JNC Technology（銘祥科技）「`AI 提出決策 ｜ SCADA 呈現與管理 ｜ PLC 保留安全連鎖`」安全控制原則，完成全 7 個獨立場域之因果異常診斷、資訊層安全分流與本機人工確認控制台。

### 專案導讀入口（依讀者角色分流）

- **非技術同事 / 主管 / PM / 現場維運**：請見 [docs/PROJECT_BRIEF.md](./docs/PROJECT_BRIEF.md)（系統痛點、三種安全分流路線、7 場域能力與誠實限制、HITL 長期價值）。
- **工程師 / 研究員 / 審計人員**：請見 [docs/TECHNICAL_GUIDE.md](./docs/TECHNICAL_GUIDE.md)（Pydantic 契約、端對端因果資料流、Stage A/B/C、Starlette API 與 React 控制台架構、20-seed 評測與驗證指令）。
- **現場操作與數據判讀**：請見 [docs/USER_GUIDE.md](./docs/USER_GUIDE.md)（控制台日常 3 步驟與圖表判讀手冊）。
- **全 7 場域實測分析與 Phase 2 主動預測維護規劃**：請見 [docs/analysis/PHASE1_ANALYSIS_AND_PHASE2_PLAN.md](./docs/analysis/PHASE1_ANALYSIS_AND_PHASE2_PLAN.md)（7 份 CSV 盤點表、Missingno／EDA／異常診斷／因果預測實測圖表、SCADA/I6 整合與 SaaS 升級路線圖）。

> **精度與安全邊界聲明**：本系統**僅偵測相對歷史基線偏離，不保證絕對精度**；Phase 1 全面停用對實體設備／PLC 之自動寫入（`plc_write_enabled = False`），且不輸出無法量化之控制「幅度」欄位。

---

## 1. 環境需求

- **Python**：`3.11+`（建議 `3.12`）
- **Node.js**（選用，僅在需要重新建置前端 `console/` 時使用；本 repo 若已含 `console/dist` 可直接透過 Python 啟動）：`20+`
- **場域資料**：私人場域 CSV（UTF-16LE / Tab 分隔），請放置於專案根目錄下的 `./data/`（已列入 `.gitignore`，不納入 Git 版控），或於執行時透過 `--data-dir <資料目錄路徑>` 指定相對／外部路徑。

---

## 2. 快速開始（Quick Start）

### 步驟 1：建立虛擬環境並安裝 Python 相依套件

```powershell
# 於專案根目錄執行（AIoT-project/）
# 建立虛擬環境
python -m venv .venv

# 方式 A：使用 requirements.txt 安裝並以 editable 模式掛載本套件
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\pip.exe install -e . --no-deps

# （或方式 B：直接從 pyproject.toml 一次安裝）
# .\.venv\Scripts\pip.exe install -e ".[dev]"
```

### 步驟 2：執行全 7 場域因果回放、20-Seed 評測與契約驗證 (新一版資料於 data/ , 直接依步驟執行產出 outputs/ + 開啟console)

透過 `--data-dir` 掛載資料： 

```powershell
# 執行全部 7 個場域（魚塭 C22、工地、羊舍、東北角、三爺宮溪、育成一廠、育成北側）
.\.venv\Scripts\python.exe -m aiot_engine run-all --data-dir ./data --output-dir ./outputs

# 驗證全部產出檔與每一筆 DecisionRecord 是否通過 Pydantic 安全契約
.\.venv\Scripts\python.exe -m aiot_engine verify-outputs --output-dir ./outputs
```

執行完成後，各場域產出將隔離存放於 `outputs/<site_id>/`（含 `decisions.jsonl`、`trust_trace.csv`、`ingestion_audit.json`、`eval_summary.json`、`eval_report.md`）。

*(若只要執行單一場域：)*
```powershell
.\.venv\Scripts\python.exe -m aiot_engine run-site --config ./configs/sites/c22_aquaculture.yaml --data-dir ./data --output-dir ./outputs
```

### 步驟 3：啟動 JNC AIoT Ops Console（互動審計與 HITL 回饋控制台）

```powershell
# 若尚未建置前端或有修改前端程式碼，先建置一次：
cd console
npm install
npm run build
cd ..

# 單一指令啟動本機 API 與前端控制台（強制綁定 127.0.0.1:8000）
.\.venv\Scripts\python.exe -m aiot_engine serve --host 127.0.0.1 --port 8000
```

啟動後以瀏覽器開啟 **`http://127.0.0.1:8000`**，即可：
1. 切換檢視全部 7 個獨立場域的能力宣告、`source_mode` 分布與 20-seed 公平基線對照；
2. 篩選決策事件、檢視互動因果視窗圖（實測實線＋因果基準虛線＋異常觸發紅點）與展開 `EvidenceSnapshot`；
3. 點選 4 類 HITL 回饋按鈕（真實落盤至 `outputs/feedback_log.jsonl`），並一鍵匯出 CSV。

*(備用輕量看板：`.\.venv\Scripts\streamlit.exe run ui/app.py --server.address 127.0.0.1`)*

### 步驟 4（選用）：靜態網頁建置與 GitHub Pages 自動託管

本控制台支援純靜態模式（無須啟動 Python 後端），推上 `main` 分支後會透過 [`.github/workflows/deploy-pages.yml`](./.github/workflows/deploy-pages.yml) 自動建置並部署至 GitHub Pages（首次啟用需至 Repo `Settings → Pages → Source` 選擇 **GitHub Actions**）：

```powershell
# 本機預覽純靜態模式（模擬 GitHub Pages，回饋暫存於瀏覽器 localStorage）
.\.venv\Scripts\python.exe -m aiot_engine export-static --config-dir configs/sites --output-dir outputs --out-dir console/public/data
cd console
npm run build:pages
npm run preview
```

---

## 3. 開發與自動化測試

```powershell
# 1. 靜態檢查（應回傳 All checks passed!）
.\.venv\Scripts\ruff.exe check aiot_engine tests ui

# 2. 完整單元、因果不變性（Prefix Invariance）、離線／逐筆等價與 API 測試
.\.venv\Scripts\pytest.exe tests/ -v -W error

# 3. 核心模組測試覆蓋率檢查（須 >= 85%）
.\.venv\Scripts\pytest.exe --cov=aiot_engine.contracts --cov=aiot_engine.ingestion --cov=aiot_engine.causal_features --cov=aiot_engine.trust --cov=aiot_engine.diagnosis --cov=aiot_engine.decision --cov-report=term-missing --cov-fail-under=85
```

---

## 4. 專案目錄結構

```text
AIoT-project/
├── pyproject.toml           # 套件與工具組態
├── requirements.txt         # Python 相依套件清單
├── README.md                # 本操作手冊
├── configs/sites/           # 7 個獨立場域能力宣告 YAML
├── aiot_engine/
│   ├── contracts/           # Pydantic v2 安全與決策契約（禁止 magnitude / PLC 寫入）
│   ├── ingestion/           # UTF-16LE / UTF-8 CSV 攝取與 +08:00 整點標準化
│   ├── causal_features/     # 向量化嚴格單向 [t-W, t-1] 因果特徵
│   ├── trust/               # Stage A：單點檢查、TMR 2-of-3 自動降級、硬體重啟偵測
│   ├── diagnosis/           # Stage B：顯式凍結校準、Benson-Krause 物理公式、鄰站對照
│   ├── decision/            # Stage C：JNC 安全分流路由與持續事件去重
│   ├── evaluation/          # 獨立 20-seed 故障注入與同等前處理公平基線
│   ├── api/                 # 本機 ASGI API（Starlette + Uvicorn）
│   └── cli.py               # 單一 CLI 入口（run-site / run-all / verify-outputs / serve）
├── console/                 # React + Tailwind + Recharts 產品級 Ops Console
├── ui/app.py                # 備用單檔 Streamlit 審計看板
├── tests/                   # 23 項自動化因果、安全契約、TMR 與 API 測試
└── outputs/                 # 執行產出（分場域隔離，不進 Git 版控）
```
