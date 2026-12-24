# 分析與圖表重現指南（`scripts/analysis/`）

本目錄收錄用於產出 [Phase 1 全 7 場域實測分析與 Phase 2 升級規劃報告](../../docs/analysis/PHASE1_ANALYSIS_AND_PHASE2_PLAN.md) 中全部視覺化圖表的可重現腳本。

## 額外相依套件

核心引擎（`requirements.txt`）維持輕量零額外依賴；若需重新繪製分析圖表或重跑樣本外因果預測基準，請於虛擬環境額外安裝分析繪圖套件：

```bash
pip install matplotlib seaborn scikit-learn
```

> 若需重新擷取 `08a_dashboard_overview.png` / `08b_dashboard_event_inspector.png` 實機控制台截圖，請先建置前端（`cd console && npm ci && npm run build`）並安裝 `playwright` 與 Chromium。

## 重現指令

於專案根目錄執行：

```bash
# 1. 重新產出圖表 01 ~ 07 與 09（寫入 docs/analysis/figures/）
python scripts/analysis/generate_figures.py

# 2. （選用）同時啟動本機控制台並重新擷取 08a / 08b 高解析度實機截圖
python scripts/analysis/generate_figures.py --capture-console
```

## 版控與後續 Phase 2 PR 切分原則

- **本文件分支（`docs/phase1-analysis-and-phase2-plan`）**：鎖定 Phase 1 實測分析基準、11 張驗證圖表與 Phase 2 8 大構面升級規劃，與後續程式碼修改完全解耦，便於審閱與回溯。
- **Phase 2 功能 PR 建議切分順序**（依報告 Part II 優先級）：
  1. `feat/phase2-forecast-features`：衍生因果預測特徵（變化率、滑動統計、日夜溫差、短斷線因果遮罩）與 Prefix Invariance 測試。
  2. `feat/phase2-causal-forecast-engine`：`aiot_engine/forecast/`（Causal Ridge / LightGBM Direct Multi-Horizon `1h/3h/6h` ＋ Adaptive Conformal 95% 區間）與 Rolling-Origin CV 評測。
  3. `feat/phase2-slow-drift-and-proactive-router`：CUSUM 慢漂移檢定器、`DecisionRecord` 預測快照與紅／黃／藍綠／綠燈行動建議矩陣。
  4. `feat/phase2-console-forecast-ui`：`console/` 預測曲線與信心帶展示、主動預警建議卡與 SCADA/I6 Webhook 對接端點。
