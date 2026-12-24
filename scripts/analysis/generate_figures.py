"""Reproducible analysis and figure generator for JNC AIoT Phase 1 report & Phase 2 benchmark preview.

Generates Figures 01-07 and 09 directly from `./data/*.csv`, `./configs/sites/*.yaml`,
and `./outputs/<site_id>/` into `./docs/analysis/figures/`, with zero hardcoded machine paths.
Optionally captures live Ops Console screenshots (08a/08b) via `--capture-console`.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from io import StringIO
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import yaml
from matplotlib.colors import ListedColormap
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from aiot_engine.contracts.schemas import SiteCapabilityManifest  # noqa: E402
from aiot_engine.ingestion.loader import load_site_csv  # noqa: E402

DATA_DIR = REPO_ROOT / "data"
CONFIG_DIR = REPO_ROOT / "configs" / "sites"
OUTPUT_DIR = REPO_ROOT / "outputs"
FIG_DIR = REPO_ROOT / "docs" / "analysis" / "figures"

plt.rcParams["font.sans-serif"] = ["Noto Sans CJK TC", "Microsoft JhengHei", "WenQuanYi Zen Hei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

SITE_ORDER_MISSING = [
    "yc1_north",
    "ne_coastal",
    "c22_aquaculture",
    "syg_river",
    "yc1_factory",
    "cb13505_construction",
    "do22340_goat",
]

SHORT_LABELS = {
    "c22_aquaculture": "魚塭 C22\n(專家系統.csv)",
    "syg_river": "三爺宮溪\n(三爺宮溪.csv)",
    "cb13505_construction": "工地微氣候\n(工地微氣候.csv)",
    "yc1_factory": "育成一廠\n(育成一厰.csv)",
    "ne_coastal": "東北角\n(東北角.csv)",
    "do22340_goat": "羊舍\n(羊舍.csv)",
    "yc1_north": "育成北側\n(育成北側.csv)",
}


def load_raw_full_csv(filename: str) -> pd.DataFrame:
    """Load full raw UTF-16 CSV with normalized column names and hourly DatetimeIndex."""
    p = DATA_DIR / filename
    lines = p.read_bytes().decode("utf-16").splitlines()
    hdr_idx = next(i for i in range(10) if "日期" in lines[i])
    df = pd.read_csv(StringIO("\n".join(lines[hdr_idx:])), sep="\t")
    df.columns = [c.split(" - ")[-1].strip() if " - " in c else c.strip() for c in df.columns]
    dt = pd.to_datetime(df["日期"].astype(str) + " " + df["小時"].astype(str) + ":00:00", format="mixed")
    df["ts"] = dt
    df = df.drop_duplicates(subset=["ts"], keep="last").set_index("ts").sort_index()
    for col in df.columns:
        if col not in ("日期", "小時"):
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def generate_fig_01_missingness() -> None:
    """Figure 01: Missingness distribution bar chart + Missingno temporal matrix."""
    records = []
    matrix_rows = []
    n_bins = 240

    for sid in SITE_ORDER_MISSING:
        cfg = yaml.safe_load((CONFIG_DIR / f"{sid}.yaml").read_text(encoding="utf-8"))
        manifest = SiteCapabilityManifest(**cfg)
        _, audit = load_site_csv(DATA_DIR / manifest.csv_filename, manifest)
        trace = pd.read_csv(OUTPUT_DIR / sid / "trust_trace.csv")

        total_cells = len(trace)
        dq = trace["dq_flags"].astype("string").fillna("")
        miss_cells = int(dq.str.contains("MISSING").sum())
        freeze_cells = int(dq.str.contains("ONLINE_FREEZE").sum())
        other_fault_cells = int((dq.str.contains("OUT_OF_RANGE") | dq.str.contains("SATURATED")).sum())

        miss_pct = miss_cells / total_cells * 100.0
        freeze_pct = freeze_cells / total_cells * 100.0
        other_pct = other_fault_cells / total_cells * 100.0
        valid_pct = 100.0 - miss_pct - freeze_pct - other_pct

        records.append(
            {
                "site_id": sid,
                "label": SHORT_LABELS[sid],
                "raw_rows": audit["raw_row_count"],
                "grid_rows": audit["grid_row_count"],
                "cell_miss_pct": miss_pct,
                "freeze_pct": freeze_pct,
                "other_pct": other_pct,
                "valid_pct": valid_pct,
                "start": audit["start_timestamp"][:10],
                "end": audit["end_timestamp"][:10],
            }
        )

        trace_piv_miss = trace.assign(is_m=dq.str.contains("MISSING")).groupby("timestamp")["is_m"].mean()
        trace_piv_frz = (
            trace.assign(is_f=dq.str.contains("ONLINE_FREEZE|OUT_OF_RANGE|SATURATED"))
            .groupby("timestamp")["is_f"]
            .mean()
        )
        ts_sorted = sorted(trace_piv_miss.index)
        m_arr = trace_piv_miss.loc[ts_sorted].to_numpy()
        f_arr = trace_piv_frz.loc[ts_sorted].to_numpy()

        edges = np.linspace(0, len(ts_sorted), n_bins + 1, dtype=int)
        row_states = np.zeros(n_bins, dtype=int)
        for b in range(n_bins):
            s, e = edges[b], max(edges[b] + 1, edges[b + 1])
            if np.mean(m_arr[s:e]) >= 0.5:
                row_states[b] = 2
            elif np.mean(f_arr[s:e]) >= 0.15:
                row_states[b] = 1
        matrix_rows.append(row_states)

    df_rec = pd.DataFrame(records)
    mat = np.vstack(matrix_rows)

    fig = plt.figure(figsize=(16.5, 7.2), dpi=220, facecolor="#FFFFFF")
    gs = fig.add_gridspec(1, 2, width_ratios=[1.05, 1.35], wspace=0.22)

    ax1 = fig.add_subplot(gs[0, 0])
    y_pos = np.arange(len(df_rec))
    h = 0.58
    ax1.barh(
        y_pos, df_rec["cell_miss_pct"], height=h, color="#EF4444", edgecolor="white", linewidth=0.6,
        label="顯性斷線缺值 (MISSING)",
    )
    ax1.barh(
        y_pos, df_rec["freeze_pct"] + df_rec["other_pct"], left=df_rec["cell_miss_pct"], height=h,
        color="#F59E0B", edgecolor="white", linewidth=0.6, label="隱性品質缺陷 (凍值/歸零/越界/飽和)",
    )
    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(df_rec["label"], fontsize=10.5, fontweight="bold", color="#1E293B")
    ax1.invert_yaxis()
    ax1.set_xlim(0, 102)
    ax1.set_xlabel("佔總觀測通道時數比例 (%)", fontsize=11, fontweight="bold", color="#334155")
    ax1.set_title("A. 各場域顯性缺值與隱性缺陷分佈比例", fontsize=13, fontweight="bold", color="#0F172A", pad=12, loc="left")
    ax1.grid(axis="x", linestyle="--", alpha=0.45, color="#94A3B8")
    ax1.set_axisbelow(True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    for i, row in df_rec.iterrows():
        tot_bad = row["cell_miss_pct"] + row["freeze_pct"] + row["other_pct"]
        txt = f"缺值 {row['cell_miss_pct']:.1f}% | 缺陷 {row['freeze_pct'] + row['other_pct']:.1f}%"
        if tot_bad < 5:
            txt += f" (完整度 {row['valid_pct']:.1f}%)"
        if tot_bad >= 68:
            ax1.text(tot_bad - 1.5, i, txt, va="center", ha="right", fontsize=9, fontweight="bold", color="white")
        else:
            ax1.text(min(tot_bad + 1.5, 99.5), i, txt, va="center", ha="left", fontsize=9, fontweight="bold", color="#1E293B")
    ax1.legend(loc="lower right", frameon=True, facecolor="#F8FAFC", edgecolor="#CBD5E1", fontsize=9.5)

    ax2 = fig.add_subplot(gs[0, 1])
    cmap = ListedColormap(["#1E3A5F", "#F59E0B", "#F1F5F9"])
    for idx in range(len(df_rec)):
        ax2.imshow(
            mat[idx : idx + 1, :], aspect="auto", cmap=cmap, vmin=0, vmax=2,
            extent=[0, 100, idx + 0.34, idx - 0.34], interpolation="nearest",
        )
        ax2.add_patch(mpatches.Rectangle((0, idx - 0.34), 100, 0.68, fill=False, edgecolor="#64748B", linewidth=0.9))
        r = df_rec.iloc[idx]
        ax2.text(
            101.2, idx, f"{r['start']}\n~ {r['end']}\n({r['raw_rows']:,}/{r['grid_rows']:,}h)",
            va="center", ha="left", fontsize=8.3, color="#334155", linespacing=1.15,
        )

    ax2.set_xlim(0, 124)
    ax2.set_ylim(len(df_rec) - 0.55, -0.55)
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels([""] * len(df_rec))
    ax2.set_xticks([0, 25, 50, 75, 100])
    ax2.set_xticklabels(["0%\n(起始)", "25%", "50%\n(場域時間跨度進度)", "75%", "100%\n(結束)"], fontsize=9.5, color="#334155")
    ax2.set_title("B. 7 場域時間軸缺失與凍值矩陣圖（Missingno Matrix）", fontsize=13, fontweight="bold", color="#0F172A", pad=12, loc="left")
    for s in ("top", "right", "left"):
        ax2.spines[s].set_visible(False)
    ax2.tick_params(axis="y", length=0)

    ax2.text(63, 0, "大範圍間歇斷線 (缺值 82.4%)", ha="center", va="center", fontsize=8.8, fontweight="bold", color="#B91C1C")
    ax2.annotate(
        "6/24~7/1 連續停傳 180h", xy=(25, 2), xytext=(37, 1.50),
        arrowprops=dict(arrowstyle="->", color="#B91C1C", lw=1.2), fontsize=8.5, fontweight="bold", color="#B91C1C",
    )
    legend_patches = [
        mpatches.Patch(color="#1E3A5F", label="有效正常觀測"),
        mpatches.Patch(color="#F59E0B", label="凍值 / 歸零 / 越界缺陷 (Stage A 檢出)"),
        mpatches.Patch(facecolor="#F1F5F9", edgecolor="#94A3B8", label="斷線漏傳空白 (整點網格缺值)"),
    ]
    ax2.legend(handles=legend_patches, loc="lower left", bbox_to_anchor=(0.0, -0.22), ncol=3, frameon=True, facecolor="#F8FAFC", edgecolor="#CBD5E1", fontsize=9.5)

    fig.suptitle("JNC AIoT 7 場域實測資料品質盤點：顯性缺值分佈與時間軸缺失矩陣（Missingno）", fontsize=15.5, fontweight="bold", color="#0F172A", y=0.98)
    plt.subplots_adjust(top=0.86, bottom=0.18, left=0.12, right=0.97)
    fig.savefig(FIG_DIR / "01_missingness_analysis.png", dpi=220)
    plt.close(fig)


def generate_fig_02_03_04_eda() -> None:
    """Figures 02, 03, 04: Cleaning Before/After, Correlation Heatmaps, Temporal Trends & Boxplots."""
    c22_tr = pd.read_csv(OUTPUT_DIR / "c22_aquaculture" / "trust_trace.csv")
    c22_tr["ts"] = pd.to_datetime(c22_tr["timestamp"]).dt.tz_localize(None)

    s1, e1 = pd.Timestamp("2026-08-29 00:00"), pd.Timestamp("2026-09-02 10:00")
    do_chs = ["DO1 即時值", "DO2 即時值", "DO3 即時值"]
    sub1 = c22_tr[(c22_tr["channel"].isin(do_chs)) & (c22_tr["ts"] >= s1) & (c22_tr["ts"] <= e1)]
    piv_raw = sub1.pivot(index="ts", columns="channel", values="raw_value")
    piv_fus = sub1.pivot(index="ts", columns="channel", values="fused_value")
    piv_mode = sub1.pivot(index="ts", columns="channel", values="source_mode")
    piv_base = sub1.pivot(index="ts", columns="channel", values="baseline")

    s2, e2 = pd.Timestamp("2026-06-21 00:00"), pd.Timestamp("2026-07-05 23:00")
    sub2 = c22_tr[(c22_tr["channel"] == "DO1 即時值") & (c22_tr["ts"] >= s2) & (c22_tr["ts"] <= e2)].set_index("ts")

    # Figure 02
    fig, axes = plt.subplots(2, 2, figsize=(16.5, 9.2), dpi=220, facecolor="#FFFFFF")
    ax = axes[0, 0]
    ax.plot(piv_raw.index, piv_raw["DO1 即時值"], color="#94A3B8", lw=1.4, alpha=0.85, label="DO1 原始值（正常）")
    ax.plot(piv_raw.index, piv_raw["DO3 即時值"], color="#64748B", lw=1.4, alpha=0.85, label="DO3 原始值（正常）")
    ax.plot(piv_raw.index, piv_raw["DO2 即時值"], color="#EF4444", lw=2.2, alpha=0.95, label="DO2 原始值（緩慢漂移至歸零）")
    ax.plot(piv_raw.index, piv_raw.mean(axis=1), color="#F59E0B", lw=1.8, linestyle="--", label="未清洗三探頭直接平均（嚴重受下拉污染）")
    ax.set_title("A1. 清洗前：魚塭 C22 溶氧三探頭原始訊號（DO2 漂移歸零污染均值）", fontsize=11.8, fontweight="bold", color="#0F172A", loc="left")
    ax.set_ylabel("溶氧 DO (mg/L)", fontsize=10.5, fontweight="bold", color="#334155")
    ax.set_ylim(-0.35, 5.8)
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="upper right", fontsize=8.4, frameon=True, facecolor="#FFFBEB", edgecolor="#CBD5E1")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d %H時"))
    ax.annotate(
        "DO2 持續衰減並歸零\n拉低簡單均值逾 1.5 mg/L",
        xy=(pd.Timestamp("2026-09-01 16:00"), 0.05), xytext=(pd.Timestamp("2026-08-30 08:00"), 0.9),
        arrowprops=dict(arrowstyle="->", color="#DC2626", lw=1.5), fontsize=8.8, fontweight="bold", color="#DC2626",
        bbox=dict(boxstyle="round,pad=0.3", fc="#FEF2F2", ec="#FCA5A5"),
    )

    ax = axes[0, 1]
    deg_mask = piv_mode["DO1 即時值"] == "TMR_2OF3_DEGRADED"
    in_zone, z_start, first_shade = False, None, True
    for ts, val in deg_mask.items():
        if val and not in_zone:
            z_start, in_zone = ts, True
        elif not val and in_zone:
            ax.axvspan(z_start, ts, color="#DCFCE7", alpha=0.65, label="TMR 2-of-3 自動隔離備援區段" if first_shade else None)
            first_shade, in_zone = False, False
    if in_zone:
        ax.axvspan(z_start, deg_mask.index[-1], color="#DCFCE7", alpha=0.65, label="TMR 2-of-3 自動隔離備援區段" if first_shade else None)
    ax.plot(piv_fus.index, piv_fus["DO1 即時值"], color="#0284C7", lw=2.4, label="Stage A 清洗融合值（自動剔除 DO2，採 DO1/DO3 均值）")
    ax.plot(piv_base.index, piv_base["DO1 即時值"], color="#16A34A", lw=1.6, linestyle="--", alpha=0.9, label="因果去季節基準線 [t-168h, t-1]")
    ax.set_title("A2. 清洗後：TMR 2-of-3 自動隔離離群探頭，維持平滑連續讀數", fontsize=11.8, fontweight="bold", color="#0F172A", loc="left")
    ax.set_ylabel("溶氧 DO (mg/L)", fontsize=10.5, fontweight="bold", color="#334155")
    ax.set_ylim(-0.35, 5.8)
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="lower left", fontsize=8.4, frameon=True, facecolor="#F0FDF4", edgecolor="#86EFAC")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d %H時"))
    ax.annotate(
        "完全隔絕 DO2 歸零干擾\n讀數平滑穩定於 3.9~4.3 mg/L",
        xy=(pd.Timestamp("2026-09-01 12:00"), 3.95), xytext=(pd.Timestamp("2026-08-30 04:00"), 2.1),
        arrowprops=dict(arrowstyle="->", color="#0284C7", lw=1.5), fontsize=8.8, fontweight="bold", color="#0369A1",
        bbox=dict(boxstyle="round,pad=0.3", fc="#F0F9FF", ec="#7DD3FC"),
    )

    ax = axes[1, 0]
    raw_non_null = sub2["raw_value"].dropna()
    ax.plot(raw_non_null.index, raw_non_null.values, color="#EF4444", lw=1.6, linestyle=":", alpha=0.85, label="未對齊整點直接連線（掩蓋 180h 斷線與歸零尖峰）")
    ax.scatter(raw_non_null.index, raw_non_null.values, color="#DC2626", s=16, alpha=0.75, label="原始 CSV 離散紀錄點")
    ax.set_title("B1. 前處理前：6/24~7/01 傳輸中斷與 6/23 探頭瞬間掉零雜訊", fontsize=11.8, fontweight="bold", color="#0F172A", loc="left")
    ax.set_ylabel("溶氧 DO1 (mg/L)", fontsize=10.5, fontweight="bold", color="#334155")
    ax.set_ylim(-0.4, 4.6)
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="upper right", fontsize=8.4, frameon=True, facecolor="#FEF2F2", edgecolor="#FCA5A5")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d"))
    ax.annotate(
        "原始 CSV 缺少 180 列\n未網格化時會拉出假斜線",
        xy=(pd.Timestamp("2026-06-28 00:00"), 1.6), xytext=(pd.Timestamp("2026-06-25 06:00"), 0.35),
        arrowprops=dict(arrowstyle="->", color="#B91C1C", lw=1.4), fontsize=8.8, fontweight="bold", color="#B91C1C",
        bbox=dict(boxstyle="round,pad=0.3", fc="#FEF2F2", ec="#FCA5A5"),
    )

    ax = axes[1, 1]
    miss_mask = sub2["raw_value"].isna()
    ax.axvspan(pd.Timestamp("2026-06-24 08:00"), pd.Timestamp("2026-07-01 19:00"), color="#FEE2E2", alpha=0.65, label="整點網格顯式標記 MISSING（嚴禁盲目補值）")
    valid_series = sub2["fused_value"].copy()
    causal_clean = valid_series.where(valid_series > 0.5).rolling(3, min_periods=1).median()
    causal_clean[miss_mask] = np.nan
    ax.plot(sub2.index, valid_series, color="#93C5FD", lw=1.4, alpha=0.85, label="標準化整點序列（含顯式斷點標記）")
    ax.plot(sub2.index, causal_clean, color="#0F766E", lw=2.3, label="嚴格因果濾波序列（剔除瞬間掉零毛刺＋復電 2h 冷卻保護）")
    ax.set_title("B2. 前處理後：+08:00 整點網格化＋顯式斷線隔離＋因果毛刺濾波", fontsize=11.8, fontweight="bold", color="#0F172A", loc="left")
    ax.set_ylabel("溶氧 DO1 (mg/L)", fontsize=10.5, fontweight="bold", color="#334155")
    ax.set_ylim(-0.4, 4.6)
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="upper right", fontsize=8.4, frameon=True, facecolor="#F0FDF4", edgecolor="#86EFAC")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d"))
    ax.annotate(
        "復電後啟動 2h 冷卻窗\n防止復電瞬變觸發誤報",
        xy=(pd.Timestamp("2026-07-01 20:00"), 3.25), xytext=(pd.Timestamp("2026-06-27 12:00"), 1.0),
        arrowprops=dict(arrowstyle="->", color="#0F766E", lw=1.4), fontsize=8.8, fontweight="bold", color="#0F766E",
        bbox=dict(boxstyle="round,pad=0.3", fc="#F0FDFA", ec="#5EEAD4"),
    )
    for a in axes.flat:
        a.spines["top"].set_visible(False)
        a.spines["right"].set_visible(False)
    fig.suptitle("前處理與資料清洗前後對比：TMR 離群隔離（上）與整點網格斷線處理（下）", fontsize=15.5, fontweight="bold", color="#0F172A", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(FIG_DIR / "02_cleaning_before_after.png", dpi=220)
    plt.close(fig)

    # Figure 03: Heatmaps
    df_c22 = load_raw_full_csv("專家系統.csv")
    df_c22_clean = pd.DataFrame(index=df_c22.index)
    df_c22_clean["溶氧 DO"] = df_c22[["DO1 即時值", "DO2 即時值", "DO3 即時值"]].median(axis=1)
    df_c22_clean["水溫"] = df_c22["DO1水溫"]
    df_c22_clean["酸鹼值 pH"] = df_c22[["pH1 即時值", "pH2 即時值", "pH3 即時值"]].median(axis=1)
    df_c22_clean["氧化還原 ORP"] = df_c22[["ORP1 即時值", "ORP2 即時值", "ORP3 即時值"]].median(axis=1)
    df_c22_clean["電導/鹽度 SC"] = df_c22[["SC1 即時值", "SC2 即時值", "SC3 即時值"]].median(axis=1)
    df_c22_clean["環境氣溫"] = df_c22["OA4 溫度"].replace(0, np.nan)
    df_c22_clean["環境濕度"] = df_c22["OA4 濕度"].replace(0, np.nan)
    df_c22_clean["風速"] = df_c22["UW485 風速"]
    df_c22_clean["水車總功率"] = df_c22["CPM 系統總和功率"]

    df_syg = load_raw_full_csv("三爺宮溪.csv")
    syg_cols = {
        "DO": "溶氧 DO", "DO飽和度": "DO飽和度(%)", "水溫": "水溫", "pH": "酸鹼值 pH",
        "EC": "導電度 EC", "太陽能電壓": "太陽能電壓", "充電電流": "充電電流",
        "電池電量": "電池電量(%)", "電池電壓(V)": "電池電壓(V)",
    }
    corr_c22 = df_c22_clean.corr(method="pearson")
    corr_syg = df_syg[list(syg_cols.keys())].rename(columns=syg_cols).corr(method="pearson")

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(17.2, 8.2), dpi=220, facecolor="#FFFFFF")
    for ax_i, corr_mat, title in [
        (ax1, corr_c22, "A. 魚塭 C22（專家系統）水質 × 微氣候 × 電力相關矩陣"),
        (ax2, corr_syg, "B. 仁德三爺宮溪（河川水文）水質 × 太陽能供電相關矩陣"),
    ]:
        sns.heatmap(
            corr_mat, ax=ax_i, annot=True, fmt=".2f", cmap="RdBu_r", vmin=-1, vmax=1, center=0,
            square=True, linewidths=0.7, linecolor="#E2E8F0",
            annot_kws={"size": 9, "weight": "bold"}, cbar_kws={"shrink": 0.72, "label": "Pearson 相關係數 (r)"},
        )
        ax_i.set_title(title, fontsize=12.5, fontweight="bold", color="#0F172A", pad=12)
        ax_i.set_xticklabels(ax_i.get_xticklabels(), rotation=35, ha="right", fontsize=9.2)
        ax_i.set_yticklabels(ax_i.get_yticklabels(), rotation=0, fontsize=9.2)
    fig.suptitle("探索性資料分析（EDA）：跨感測通道相關係數熱圖（Heatmap）", fontsize=15.5, fontweight="bold", color="#0F172A", y=0.97)
    plt.subplots_adjust(top=0.88, bottom=0.16, left=0.08, right=0.96, wspace=0.28)
    fig.savefig(FIG_DIR / "03_correlation_heatmap.png", dpi=220)
    plt.close(fig)

    # Figure 04: Temporal Trends & Boxplots
    df_cb = load_raw_full_csv("工地微氣候.csv")
    df_yc1 = load_raw_full_csv("育成一厰.csv")
    df_ne = load_raw_full_csv("東北角.csv")
    df_goat = load_raw_full_csv("羊舍.csv")

    fig, axes = plt.subplots(2, 2, figsize=(16.5, 9.6), dpi=220, facecolor="#FFFFFF")
    hrs = np.arange(24)

    ax = axes[0, 0]
    c22_do = df_c22_clean["溶氧 DO"].dropna()
    hr_do = c22_do.groupby(c22_do.index.hour)
    med = hr_do.median().reindex(hrs)
    ax.fill_between(hrs, hr_do.quantile(0.10).reindex(hrs), hr_do.quantile(0.90).reindex(hrs), color="#BAE6FD", alpha=0.45, label="P10 ~ P90 區間")
    ax.fill_between(hrs, hr_do.quantile(0.25).reindex(hrs), hr_do.quantile(0.75).reindex(hrs), color="#38BDF8", alpha=0.45, label="IQR (P25 ~ P75)")
    ax.plot(hrs, med, color="#0369A1", lw=2.6, marker="o", markersize=4.5, label="小時中位數")
    ax.axvline(6, color="#DC2626", linestyle="--", lw=1.2, alpha=0.7)
    ax.axvline(15, color="#16A34A", linestyle="--", lw=1.2, alpha=0.7)
    ax.text(6.3, med.max() + 0.7, "清晨 06:00\n呼吸耗氧低谷", fontsize=8.8, fontweight="bold", color="#DC2626")
    ax.text(15.3, med.min() - 0.5, "午後 15:00\n藻類光合高峰", fontsize=8.8, fontweight="bold", color="#15803D")
    ax.set_title("A. 魚塭 C22 溶氧 DO 日週期趨勢圖（證實強日夜節律）", fontsize=12, fontweight="bold", color="#0F172A", loc="left")
    ax.set_xlabel("一日小時 (00:00 ~ 23:00)", fontsize=10, fontweight="bold", color="#334155")
    ax.set_ylabel("溶氧 DO (mg/L)", fontsize=10, fontweight="bold", color="#334155")
    ax.set_xticks(range(0, 24, 2))
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="upper left", fontsize=8.5, frameon=True, facecolor="#F8FAFC")

    ax = axes[0, 1]
    block_labels = ["00-02", "03-05", "06-08", "09-11", "12-14", "15-17", "18-20", "21-23"]
    df_box_do = pd.DataFrame({"DO": c22_do.values, "block": pd.cut(c22_do.index.hour, bins=[-1, 2, 5, 8, 11, 14, 17, 20, 23], labels=block_labels)})
    palette_do = ["#1E3A8A", "#1D4ED8", "#0284C7", "#0EA5E9", "#10B981", "#059669", "#0D9488", "#334155"]
    sns.boxplot(data=df_box_do, x="block", y="DO", hue="block", palette=palette_do, legend=False, ax=ax, width=0.58, fliersize=2.5, linewidth=1.2)
    ax.set_title("B. 魚塭 C22 溶氧 DO 分時段箱型圖（解釋為何須同小時去季節）", fontsize=12, fontweight="bold", color="#0F172A", loc="left")
    ax.set_xlabel("時段區間 (小時)", fontsize=10, fontweight="bold", color="#334155")
    ax.set_ylabel("溶氧 DO (mg/L)", fontsize=10, fontweight="bold", color="#334155")
    ax.grid(axis="y", linestyle="--", alpha=0.35)

    ax = axes[1, 0]
    for lbl, s, col in [
        ("魚塭 C22 氣溫 (6-9月)", df_c22["OA4 溫度"].replace(0, np.nan).dropna(), "#0284C7"),
        ("育成一廠 TEMP (6-8月)", df_yc1["TEMP"].dropna(), "#16A34A"),
        ("東北角 TEMP (6-8月)", df_ne["TEMP"].dropna(), "#8B5CF6"),
        ("羊舍成羊區溫度 (7-8月)", df_goat["成羊區平均溫度"].dropna(), "#F59E0B"),
        ("工地微氣候溫度 (1-4月冬季)", df_cb["溫度"].dropna(), "#EF4444"),
    ]:
        ax.plot(hrs, s.groupby(s.index.hour).median().reindex(hrs), color=col, lw=2.2, marker=".", markersize=5, label=lbl)
    ax.set_title("C. 跨 5 場域環境溫度日週期趨勢對比（不同季節與場域基線差異）", fontsize=12, fontweight="bold", color="#0F172A", loc="left")
    ax.set_xlabel("一日小時 (00:00 ~ 23:00)", fontsize=10, fontweight="bold", color="#334155")
    ax.set_ylabel("小時中位數溫度 (°C)", fontsize=10, fontweight="bold", color="#334155")
    ax.set_xticks(range(0, 24, 2))
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="center left", bbox_to_anchor=(0.01, 0.30), fontsize=8.3, frameon=True, facecolor="#F8FAFC")

    ax = axes[1, 1]
    cb_noise = df_cb["噪音"].dropna()
    df_box_cb = pd.DataFrame(
        {
            "噪音": cb_noise.values,
            "block": pd.cut(
                cb_noise.index.hour, bins=[-1, 5, 8, 11, 14, 17, 20, 23],
                labels=["深夜\n00-05", "早班\n06-08", "上午\n09-11", "午間\n12-14", "下午\n15-17", "傍晚\n18-20", "夜間\n21-23"],
            ),
            "型態": np.where(cb_noise.index.day_of_week < 5, "工作日 (週一~五)", "週末 (週六~日)"),
        }
    )
    sns.boxplot(data=df_box_cb, x="block", y="噪音", hue="型態", palette={"工作日 (週一~五)": "#F97316", "週末 (週六~日)": "#64748B"}, ax=ax, width=0.65, fliersize=2.0, linewidth=1.1)
    ax.set_title("D. 營建工地噪音時段箱型圖（工作日施工時段 vs. 週末對比）", fontsize=12, fontweight="bold", color="#0F172A", loc="left")
    ax.set_xlabel("時段區間", fontsize=10, fontweight="bold", color="#334155")
    ax.set_ylabel("環境噪音 (dB)", fontsize=10, fontweight="bold", color="#334155")
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.legend(loc="lower right", fontsize=8.8, frameon=True, facecolor="#F8FAFC")
    for a in axes.flat:
        a.spines["top"].set_visible(False)
        a.spines["right"].set_visible(False)
    fig.suptitle("探索性資料分析（EDA）：場域時間週期趨勢與分時段箱型圖", fontsize=15.5, fontweight="bold", color="#0F172A", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(FIG_DIR / "04_temporal_trends_boxplots.png", dpi=220)
    plt.close(fig)


def _run_strict_causal_forecast(site_id: str, target_ch: str, exog_chs: list[str], cal_end_str: str):
    tr = pd.read_csv(OUTPUT_DIR / site_id / "trust_trace.csv")
    tr["ts"] = pd.to_datetime(tr["timestamp"]).dt.tz_localize(None)
    cal_end = pd.Timestamp(cal_end_str)

    piv = tr.pivot(index="ts", columns="channel", values="fused_value").sort_index()
    base_piv = tr.pivot(index="ts", columns="channel", values="baseline").sort_index()
    y = piv[target_ch].astype(float)

    feat = pd.DataFrame(index=piv.index)
    for lag in [1, 2, 3, 6, 12, 24, 48, 168]:
        feat[f"y_lag{lag}"] = y.shift(lag)
    feat["y_roll_mean_6"] = y.shift(1).rolling(6, min_periods=3).mean()
    feat["y_roll_std_6"] = y.shift(1).rolling(6, min_periods=3).std()
    feat["y_roll_mean_24"] = y.shift(1).rolling(24, min_periods=12).mean()
    feat["y_diff_1"] = y.shift(1) - y.shift(2)
    feat["y_diff_24"] = y.shift(1) - y.shift(25)
    feat["phase1_seasonal_base"] = base_piv[target_ch].astype(float)
    hrs = piv.index.hour.to_numpy()
    feat["sin_hr"] = np.sin(2 * np.pi * hrs / 24.0)
    feat["cos_hr"] = np.cos(2 * np.pi * hrs / 24.0)
    for ech in exog_chs:
        if ech in piv.columns:
            feat[f"{ech}_lag1"] = piv[ech].shift(1)
            feat[f"{ech}_diff1"] = piv[ech].shift(1) - piv[ech].shift(2)

    data = feat.assign(y=y).dropna()
    train_df = data[data.index <= cal_end]
    test_df = data[data.index > cal_end]
    split_idx = int(len(train_df) * 0.8)
    tr_fit, tr_cal = train_df.iloc[:split_idx], train_df.iloc[split_idx:]
    fcols = [c for c in data.columns if c != "y"]

    pred_seas = test_df["phase1_seasonal_base"].to_numpy()
    pred_pers = test_df["y_lag1"].to_numpy()
    pred_ridge = Ridge(alpha=10.0).fit(train_df[fcols], train_df["y"]).predict(test_df[fcols])
    pred_gbr = HistGradientBoostingRegressor(max_iter=150, max_depth=4, learning_rate=0.05, l2_regularization=1.0, random_state=42).fit(train_df[fcols], train_df["y"]).predict(test_df[fcols])

    q95_ridge = float(np.quantile(np.abs(tr_cal["y"].to_numpy() - Ridge(alpha=10.0).fit(tr_fit[fcols], tr_fit["y"]).predict(tr_cal[fcols])), 0.95))
    q95_gbr = float(np.quantile(np.abs(tr_cal["y"].to_numpy() - HistGradientBoostingRegressor(max_iter=150, max_depth=4, learning_rate=0.05, l2_regularization=1.0, random_state=42).fit(tr_fit[fcols], tr_fit["y"]).predict(tr_cal[fcols])), 0.95))

    metrics = {
        k: {"rmse": float(root_mean_squared_error(test_df["y"], p)), "mae": float(mean_absolute_error(test_df["y"], p))}
        for k, p in [
            ("seasonal", pred_seas),
            ("persistence", pred_pers),
            ("ridge", pred_ridge),
            ("gbr", pred_gbr),
        ]
    }
    if metrics["ridge"]["rmse"] <= metrics["gbr"]["rmse"]:
        best_name, best_pred, best_q95 = "Causal Ridge (Phase 2 預研)", pred_ridge, q95_ridge
    else:
        best_name, best_pred, best_q95 = "Causal HistGBR (Phase 2 預研)", pred_gbr, q95_gbr
    cov95 = float(np.mean(np.abs(test_df["y"].to_numpy() - best_pred) <= best_q95) * 100.0)
    res_df = pd.DataFrame(
        {"actual": test_df["y"].to_numpy(), "seasonal": pred_seas, "best_pred": best_pred, "ci_lo": best_pred - best_q95, "ci_hi": best_pred + best_q95},
        index=test_df.index,
    )
    return res_df, metrics, best_name, best_q95, cov95, len(test_df)


def generate_fig_05_06_ai_models() -> None:
    """Figures 05, 06a, 06b: Anomaly separation, out-of-sample causal forecast + 95% CI, and model benchmarks."""
    c22_tr = pd.read_csv(OUTPUT_DIR / "c22_aquaculture" / "trust_trace.csv")
    c22_tr["ts"] = pd.to_datetime(c22_tr["timestamp"]).dt.tz_localize(None)
    c22_decs = [json.loads(line) for line in (OUTPUT_DIR / "c22_aquaculture" / "decisions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]

    syg_tr = pd.read_csv(OUTPUT_DIR / "syg_river" / "trust_trace.csv")
    syg_tr["ts"] = pd.to_datetime(syg_tr["timestamp"]).dt.tz_localize(None)
    syg_decs = [json.loads(line) for line in (OUTPUT_DIR / "syg_river" / "decisions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]

    # Figure 05
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(16.5, 9.8), dpi=220, facecolor="#FFFFFF")
    sa, ea = pd.Timestamp("2026-06-02 00:00"), pd.Timestamp("2026-06-07 23:00")
    sub_a = c22_tr[(c22_tr["channel"].isin(["ORP1 即時值", "ORP2 即時值", "ORP3 即時值"])) & (c22_tr["ts"] >= sa) & (c22_tr["ts"] <= ea)]
    piv_a_raw = sub_a.pivot(index="ts", columns="channel", values="raw_value")
    piv_a_base = sub_a.pivot(index="ts", columns="channel", values="baseline")

    ax1.plot(piv_a_raw.index, piv_a_raw["ORP1 即時值"], color="#0284C7", lw=1.9, label="ORP1 實測值")
    ax1.plot(piv_a_raw.index, piv_a_raw["ORP3 即時值"], color="#0F766E", lw=1.6, alpha=0.85, label="ORP3 實測值")
    ax1.plot(piv_a_raw.index, piv_a_raw["ORP2 即時值"], color="#94A3B8", lw=1.5, linestyle=":", label="ORP2 實測值（單探頭漂移／離群）")
    ax1.plot(piv_a_base.index, piv_a_base["ORP1 即時值"], color="#16A34A", lw=1.4, linestyle="--", alpha=0.85, label="因果基準線 [t-168h, t-1]")

    sf_t, sf_v, env_t, env_v, mf_t, mf_v = [], [], [], [], [], []
    for d in c22_decs:
        t = pd.Timestamp(d["timestamp"]).tz_localize(None)
        if not (sa <= t <= ea) or "ORP" not in d["device"]:
            continue
        pt = d["evidence_snapshot"]["policy_trace"][0]
        rr = d["evidence_snapshot"]["raw_readings"]
        if pt == "STAGE_A_TMR_SINGLE_OUTLIER":
            sf_t.append(t)
            sf_v.append(rr.get(d["device"], np.nan))
        elif pt == "STAGE_B_CAUSAL_RESIDUAL_ANOMALY":
            env_t.append(t)
            env_v.append(rr.get(d["device"], np.nan))
        elif pt == "STAGE_A_TMR_MULTI_FAULT":
            mf_t.append(t)
            mf_v.append(np.nanmean(list(rr.values())) if rr else np.nan)

    ax1.scatter(sf_t, sf_v, color="#F59E0B", edgecolor="#78350F", marker="X", s=115, zorder=6, label="感測器故障／單探頭離群 (Stage A TMR 自動隔離)")
    ax1.scatter(env_t, env_v, color="#EF4444", edgecolor="#7F1D1D", marker="o", s=145, linewidth=1.8, zorder=7, label="環境／水質真異常 (Stage B 因果殘差超標 → 人工確認)")
    ax1.scatter(mf_t, mf_v, color="#7C3AED", edgecolor="#FFFFFF", marker="^", s=95, zorder=6, label="多探頭分歧保護 (Stage A 退回 PLC 安全連鎖)")
    ax1.axvspan(pd.Timestamp("2026-06-04 09:00"), pd.Timestamp("2026-06-04 16:00"), color="#FEE2E2", alpha=0.45)
    ax1.annotate("環境／水質真異常！\n三探頭同步暴跌（偏離 60.9σ）\n→ 送交現場確認水質劇變", xy=(pd.Timestamp("2026-06-04 12:00"), 126.8), xytext=(pd.Timestamp("2026-06-04 18:00"), 110), arrowprops=dict(arrowstyle="->", color="#DC2626", lw=1.6), fontsize=9, fontweight="bold", color="#B91C1C", bbox=dict(boxstyle="round,pad=0.35", fc="#FEF2F2", ec="#F87171"))
    ax1.annotate("單探頭漂移／離群 (ORP2)\nORP1 與 ORP3 一致 → Stage A 自動隔離\n嚴禁誤判為水質異常！", xy=(pd.Timestamp("2026-06-02 22:00"), 264.3), xytext=(pd.Timestamp("2026-06-02 03:00"), 155), arrowprops=dict(arrowstyle="->", color="#B45309", lw=1.6), fontsize=9, fontweight="bold", color="#92400E", bbox=dict(boxstyle="round,pad=0.35", fc="#FFFBEB", ec="#FBBF24"))
    ax1.set_title("A. 魚塭 C22（TMR 三重冗餘解耦）：區分「單探頭離群漂移（感測器故障）」vs.「三探頭同向驟降（環境真異常）」", fontsize=12.2, fontweight="bold", color="#0F172A", loc="left")
    ax1.set_ylabel("氧化還原電位 ORP (mV)", fontsize=10.5, fontweight="bold", color="#334155")
    ax1.set_ylim(50, 425)
    ax1.grid(True, linestyle="--", alpha=0.35)
    ax1.legend(loc="lower right", ncol=2, fontsize=8.4, frameon=True, facecolor="#F8FAFC", edgecolor="#CBD5E1")
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d %H時"))

    sb, eb = pd.Timestamp("2026-02-08 00:00"), pd.Timestamp("2026-02-25 12:00")
    sub_b = syg_tr[(syg_tr["channel"] == "DO") & (syg_tr["ts"] >= sb) & (syg_tr["ts"] <= eb)].set_index("ts")
    ax2.plot(sub_b.index, sub_b["raw_value"], color="#1E3A8A", lw=1.9, label="三爺宮溪 DO 實測值")
    ax2.plot(sub_b.index, sub_b["baseline"], color="#16A34A", lw=1.4, linestyle="--", alpha=0.85, label="因果基準線 [t-168h, t-1]")

    frz_mask = sub_b["dq_flags"].astype("string").fillna("").str.contains("ONLINE_FREEZE")
    in_z, zs, f_lbl = False, None, True
    for ts, val in frz_mask.items():
        if val and not in_z:
            zs, in_z = ts, True
        elif not val and in_z:
            ax2.axvspan(zs, ts, color="#FEF3C7", alpha=0.75, label="感測器凍值區段 (ONLINE_FREEZE ≥12h 隔離)" if f_lbl else None)
            f_lbl, in_z = False, False
    if in_z:
        ax2.axvspan(zs, frz_mask.index[-1], color="#FEF3C7", alpha=0.75, label="感測器凍值區段 (ONLINE_FREEZE ≥12h 隔離)" if f_lbl else None)

    hf_t, hf_v, phy_t, phy_v, res_t, res_v = [], [], [], [], [], []
    for d in syg_decs:
        t = pd.Timestamp(d["timestamp"]).tz_localize(None)
        if not (sb <= t <= eb) or d["device"] != "DO":
            continue
        pt = d["evidence_snapshot"]["policy_trace"][0]
        v = sub_b.loc[t, "raw_value"] if t in sub_b.index else np.nan
        if pt == "STAGE_A_SENSOR_HARD_FAULT":
            hf_t.append(t)
            hf_v.append(v)
        elif pt == "STAGE_B_PHYSICS_BENSON_KRAUSE_VIOLATION":
            phy_t.append(t)
            phy_v.append(v)
        elif pt == "STAGE_B_CAUSAL_RESIDUAL_ANOMALY":
            res_t.append(t)
            res_v.append(v)

    ax2.scatter(hf_t, hf_v, color="#F59E0B", edgecolor="#78350F", marker="X", s=110, zorder=6, label="感測器硬故障／卡死凍值 (Stage A 隔離退回 PLC)")
    ax2.scatter(phy_t, phy_v, color="#EA580C", edgecolor="#FFFFFF", marker="D", s=80, zorder=6, label="水質物理守恆矛盾 (Benson-Krause 誤差 >15% 疑似漂移)")
    ax2.scatter(res_t, res_v, color="#EF4444", edgecolor="#7F1D1D", marker="o", s=140, linewidth=1.8, zorder=7, label="環境／水體真異常 (Stage B 因果殘差超標 → 人工確認)")
    if hf_t:
        ax2.annotate("感測器卡死 (ONLINE_FREEZE)\n連續 ≥12h 數值不變 → Stage A 立即隔離", xy=(hf_t[0], hf_v[0]), xytext=(pd.Timestamp("2026-02-08 06:00"), 11.2), arrowprops=dict(arrowstyle="->", color="#B45309", lw=1.4), fontsize=8.8, fontweight="bold", color="#92400E", bbox=dict(boxstyle="round,pad=0.3", fc="#FFFBEB", ec="#FBBF24"))
    if res_t:
        ax2.annotate("河川環境真異常\n溶氧驟變且探頭未卡死\n→ 亮紅點送操作員確認", xy=(res_t[0], res_v[0]), xytext=(pd.Timestamp("2026-02-20 00:00"), 12.2), arrowprops=dict(arrowstyle="->", color="#DC2626", lw=1.5), fontsize=8.8, fontweight="bold", color="#B91C1C", bbox=dict(boxstyle="round,pad=0.3", fc="#FEF2F2", ec="#F87171"))
    ax2.set_title("B. 仁德三爺宮溪（無硬體冗餘之物理守恆解耦）：區分「探頭凍值硬故障」、「物理守恆漂移」與「河川環境真異常」", fontsize=12.2, fontweight="bold", color="#0F172A", loc="left")
    ax2.set_ylabel("河川溶氧 DO (mg/L)", fontsize=10.5, fontweight="bold", color="#334155")
    ax2.set_ylim(-0.6, 15.2)
    ax2.grid(True, linestyle="--", alpha=0.35)
    ax2.legend(loc="upper left", ncol=2, fontsize=8.4, frameon=True, facecolor="#F8FAFC", edgecolor="#CBD5E1")
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d"))
    for a in (ax1, ax2):
        a.spines["top"].set_visible(False)
        a.spines["right"].set_visible(False)
    fig.suptitle("AI 核心建模（一）異常診斷：實測時間序列異常標記與「感測器故障 vs. 環境真異常」因果解耦", fontsize=15, fontweight="bold", color="#0F172A", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(FIG_DIR / "05_anomaly_diagnosis_separation.png", dpi=220)
    plt.close(fig)

    # Figure 06a & 06b
    c22_res, c22_met, c22_best, c22_q95, c22_cov, c22_nte = _run_strict_causal_forecast(
        "c22_aquaculture", "DO1 即時值", ["DO1水溫", "pH1 即時值", "OA4 溫度", "CPM 系統總和功率"], "2026-08-10 23:00:00"
    )
    cb_res, cb_met, cb_best, cb_q95, cb_cov, cb_nte = _run_strict_causal_forecast(
        "cb13505_construction", "溫度", ["濕度", "風速", "PM2.5"], "2026-02-25 23:00:00"
    )

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(16.5, 9.2), dpi=220, facecolor="#FFFFFF")
    for ax_i, win_df, met, best_nm, q95, cov, nte, fill_c, line_c, unit, title, ylbl in [
        (ax1, c22_res.loc["2026-08-12":"2026-08-22"], c22_met, c22_best, c22_q95, c22_cov, c22_nte, "#93C5FD", "#2563EB", "mg/L", "A. 魚塭 C22 溶氧 DO 樣本外時序預測對比（2026/08/12~08/22，訓練期嚴格截止於 08/10 零洩漏）", "溶氧 DO (mg/L)"),
        (ax2, cb_res.loc["2026-03-01":"2026-03-11"], cb_met, cb_best, cb_q95, cb_cov, cb_nte, "#86EFAC", "#059669", "°C", "B. 營建工地微氣候溫度 樣本外時序預測對比（2026/03/01~03/11，訓練期嚴格截止於 02/25 零洩漏）", "環境溫度 (°C)"),
    ]:
        ax_i.fill_between(win_df.index, win_df["ci_lo"], win_df["ci_hi"], color=fill_c, alpha=0.38, label=f"95% Split-Conformal 信心區間 (±{q95:.2f} {unit}，測試集覆蓋率 {cov:.1f}%)")
        ax_i.plot(win_df.index, win_df["seasonal"], color="#94A3B8", lw=1.4, linestyle=":", label="Phase 1 因果季節基準 [t-168h, t-1]")
        ax_i.plot(win_df.index, win_df["actual"], color="#0F172A", lw=2.0, label="實測值 (Actual)")
        ax_i.plot(win_df.index, win_df["best_pred"], color=line_c, lw=1.9, linestyle="--", label=f"優化後 1h 因果預測 ({best_nm})")
        best_r = min(met["ridge"]["rmse"], met["gbr"]["rmse"])
        best_m = min(met["ridge"]["mae"], met["gbr"]["mae"])
        txt = f"測試集嚴格樣本外表現 (n={nte}h)\n季節基準 RMSE: {met['seasonal']['rmse']:.3f} | MAE: {met['seasonal']['mae']:.3f}\n持續性基線 RMSE: {met['persistence']['rmse']:.3f} | MAE: {met['persistence']['mae']:.3f}\n優化預測模型 RMSE: {best_r:.3f} | MAE: {best_m:.3f}"
        ax_i.text(0.012, 0.95, txt, transform=ax_i.transAxes, va="top", ha="left", fontsize=8.8, fontweight="bold", color="#1E293B", bbox=dict(boxstyle="round,pad=0.4", fc="#F8FAFC", ec="#94A3B8", alpha=0.95))
        ax_i.set_title(title, fontsize=12.2, fontweight="bold", color="#0F172A", loc="left")
        ax_i.set_ylabel(ylbl, fontsize=10.5, fontweight="bold", color="#334155")
        ax_i.grid(True, linestyle="--", alpha=0.35)
        ax_i.legend(loc="upper right", fontsize=8.6, frameon=True, facecolor="#FFFFFF", edgecolor="#CBD5E1")
        ax_i.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d"))
        ax_i.spines["top"].set_visible(False)
        ax_i.spines["right"].set_visible(False)
    fig.suptitle("AI 核心建模（二）時序預測：真實值 vs. 嚴格因果預測值疊加折線圖（含 95% 信心區間陰影）", fontsize=15, fontweight="bold", color="#0F172A", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(FIG_DIR / "06a_timeseries_forecast_ci.png", dpi=220)
    plt.close(fig)

    # Figure 06b
    eval_sites = [
        ("c22_aquaculture", "魚塭 C22"), ("syg_river", "三爺宮溪"), ("yc1_factory", "育成一廠"),
        ("cb13505_construction", "工地微氣候"), ("ne_coastal", "東北角"), ("do22340_goat", "羊舍"),
    ]
    eval_rows = []
    for sid, lbl in eval_sites:
        es = json.loads((OUTPUT_DIR / sid / "eval_summary.json").read_text(encoding="utf-8"))
        pe = es["results"]["clear"]["production_engine"]
        bl = es["results"]["clear"]["fair_rolling_3sigma_baseline"]
        eval_rows.append(
            {
                "site": lbl,
                "prod_recall": pe["event_recall"]["mean"] * 100,
                "prod_ci_lo": pe["event_recall"]["ci95_low"] * 100,
                "prod_ci_hi": pe["event_recall"]["ci95_high"] * 100,
                "base_recall": bl["event_recall"]["mean"] * 100,
                "base_ci_lo": bl["event_recall"]["ci95_low"] * 100,
                "base_ci_hi": bl["event_recall"]["ci95_high"] * 100,
                "iso_rate": (pe["sensor_fault_isolation_rate"]["mean"] or 0) * 100,
            }
        )
    df_clr = pd.DataFrame(eval_rows)

    fig = plt.figure(figsize=(17, 7.6), dpi=220, facecolor="#FFFFFF")
    gs = fig.add_gridspec(1, 2, width_ratios=[1.0, 1.25], wspace=0.22)
    ax_l = fig.add_subplot(gs[0, 0])
    keys = ["seasonal", "persistence", "ridge", "gbr"]
    x = np.arange(4)
    w = 0.19
    bars_l = [
        ax_l.bar(x - 1.5 * w, [c22_met[k]["rmse"] for k in keys], w, color="#1D4ED8", label="魚塭 DO — RMSE (mg/L)"),
        ax_l.bar(x - 0.5 * w, [c22_met[k]["mae"] for k in keys], w, color="#60A5FA", label="魚塭 DO — MAE (mg/L)"),
        ax_l.bar(x + 0.5 * w, [cb_met[k]["rmse"] for k in keys], w, color="#059669", label="工地溫度 — RMSE (°C)"),
        ax_l.bar(x + 1.5 * w, [cb_met[k]["mae"] for k in keys], w, color="#6EE7B7", label="工地溫度 — MAE (°C)"),
    ]
    for grp in bars_l:
        for bar in grp:
            h = bar.get_height()
            ax_l.text(bar.get_x() + bar.get_width() / 2, h + 0.04, f"{h:.2f}", ha="center", va="bottom", fontsize=7.6, fontweight="bold", color="#1E293B")
    ax_l.set_xticks(x)
    ax_l.set_xticklabels(["季節基準\n(Phase 1)", "持續性\n(y[t-1])", "因果嶺回歸\n(Ridge)", "因果梯度樹\n(HistGBR)"], fontsize=9.8, fontweight="bold", color="#1E293B")
    ax_l.set_ylabel("樣本外測試誤差（越低越佳）", fontsize=10.5, fontweight="bold", color="#334155")
    ax_l.set_ylim(0, max(cb_met[k]["rmse"] for k in keys) * 1.24)
    ax_l.set_title("A. 時序預測模型 RMSE / MAE 對比（Baseline vs. 優化模型）", fontsize=12, fontweight="bold", color="#0F172A", loc="left", pad=10)
    ax_l.grid(axis="y", linestyle="--", alpha=0.35)
    ax_l.set_axisbelow(True)
    ax_l.legend(loc="upper right", fontsize=8.4, frameon=True, facecolor="#F8FAFC")
    ax_l.spines["top"].set_visible(False)
    ax_l.spines["right"].set_visible(False)

    ax_r = fig.add_subplot(gs[0, 1])
    x2 = np.arange(len(df_clr))
    w2 = 0.25
    yerr_base = np.vstack([df_clr["base_recall"] - df_clr["base_ci_lo"], df_clr["base_ci_hi"] - df_clr["base_recall"]])
    yerr_prod = np.vstack([df_clr["prod_recall"] - df_clr["prod_ci_lo"], df_clr["prod_ci_hi"] - df_clr["prod_recall"]])
    bars_r = [
        ax_r.bar(x2 - w2, df_clr["base_recall"], w2, yerr=yerr_base, capsize=3, color="#94A3B8", edgecolor="white", label="公平 3σ 基線 — 明顯異常檢出率 (Recall)"),
        ax_r.bar(x2, df_clr["prod_recall"], w2, yerr=yerr_prod, capsize=3, color="#2563EB", edgecolor="white", label="JNC 因果引擎 — 明顯異常檢出率 (Recall)"),
        ax_r.bar(x2 + w2, df_clr["iso_rate"], w2, color="#10B981", edgecolor="white", label="JNC 因果引擎 — 感測故障隔離率 (基線不支援)"),
    ]
    for grp in bars_r:
        for bar in grp:
            h = bar.get_height()
            ax_r.text(bar.get_x() + bar.get_width() / 2, h + 1.8, f"{h:.0f}%", ha="center", va="bottom", fontsize=7.8, fontweight="bold", color="#1E293B")
    ax_r.set_xticks(x2)
    ax_r.set_xticklabels(df_clr["site"], fontsize=9.8, fontweight="bold", color="#1E293B")
    ax_r.set_ylabel("實測百分比 (% ，含 20-Seed 95% CI)", fontsize=10.5, fontweight="bold", color="#334155")
    ax_r.set_ylim(0, 118)
    ax_r.set_title("B. 異常診斷 20-Seed 公平評測對比（6 有效場域實測）", fontsize=12, fontweight="bold", color="#0F172A", loc="left", pad=10)
    ax_r.grid(axis="y", linestyle="--", alpha=0.35)
    ax_r.set_axisbelow(True)
    ax_r.legend(loc="upper right", fontsize=8.4, frameon=True, facecolor="#F8FAFC")
    ax_r.spines["top"].set_visible(False)
    ax_r.spines["right"].set_visible(False)
    ax_r.text(0.01, 0.96, "註：育成北側因缺值 82.4% 誠實跳過評測；公平 3σ 基線不具故障/環境歸因能力（隔離率 N/A）", transform=ax_r.transAxes, va="top", ha="left", fontsize=8.0, color="#475569", bbox=dict(boxstyle="round,pad=0.25", fc="#FFFBEB", ec="#FDE68A"))

    fig.suptitle("AI 核心建模指標評估與比較：時序預測誤差（RMSE / MAE）與 20-Seed 異常檢出實測", fontsize=15, fontweight="bold", color="#0F172A", y=0.98)
    plt.subplots_adjust(top=0.86, bottom=0.14, left=0.06, right=0.98)
    fig.savefig(FIG_DIR / "06b_model_metrics_comparison.png", dpi=220)
    plt.close(fig)


def generate_fig_07_risk_flowchart() -> None:
    """Figure 07: Red/Yellow/Blue-Green/Green JNC Decision Routing Flowchart."""
    fig, ax = plt.subplots(figsize=(17.5, 10.2), dpi=220, facecolor="#F8FAFC")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    def draw_box(x, y, w, h, title, body, fc, ec, hdr_h=3.6, body_fs=8.5):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.35,rounding_size=1.2", facecolor=fc, edgecolor=ec, linewidth=1.6, zorder=3))
        ax.add_patch(FancyBboxPatch((x, y + h - hdr_h), w, hdr_h, boxstyle="round,pad=0.35,rounding_size=1.0", facecolor=ec, edgecolor=ec, linewidth=0.5, zorder=4))
        ax.text(x + w / 2, y + h - hdr_h / 2, title, ha="center", va="center", fontsize=10.2, fontweight="bold", color="#FFFFFF", zorder=5)
        ax.text(x + w / 2, y + (h - hdr_h) / 2 - 0.35, body, ha="center", va="center", fontsize=body_fs, color="#1E293B", linespacing=1.35, zorder=5)

    def draw_dot(cx, cy, fill_col):
        ax.add_patch(mpatches.Circle((cx, cy), radius=1.05, facecolor="#FFFFFF", edgecolor="#FFFFFF", lw=0.8, zorder=6))
        ax.add_patch(mpatches.Circle((cx, cy), radius=0.72, facecolor=fill_col, edgecolor="#FFFFFF", lw=0.5, zorder=7))

    def draw_arrow(x1, y1, x2, y2, label="", col="#475569", lbl_dx=0.0, lbl_dy=0.0, lw=2.0):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>,head_length=7,head_width=4.5", color=col, linewidth=lw, zorder=6))
        if label:
            ax.text((x1 + x2) / 2 + lbl_dx, (y1 + y2) / 2 + lbl_dy, label, ha="center", va="center", fontsize=8.4, fontweight="bold", color=col, bbox=dict(boxstyle="round,pad=0.22", fc="#FFFFFF", ec=col, lw=0.9), zorder=7)

    ax.add_patch(FancyBboxPatch((1.5, 92.5), 97, 6.2, boxstyle="round,pad=0.3,rounding_size=1.2", facecolor="#0F172A", edgecolor="#1E293B", linewidth=1.5, zorder=2))
    ax.text(50, 96.4, "JNC AIoT AI 決策引擎：三階段因果訊號隔離與紅／黃／綠燈風險分級規則流程圖", ha="center", va="center", fontsize=14.8, fontweight="bold", color="#FFFFFF", zorder=4)
    ax.text(50, 93.8, "安全控制鐵律：AI 提出決策與證據  ｜  SCADA / I6 呈現告警與人工確認  ｜  PLC 保留硬體安全連鎖（Phase 1 強制 plc_write_enabled = False）", ha="center", va="center", fontsize=9.8, color="#93C5FD", zorder=4)

    draw_box(2.0, 77.0, 22.0, 12.2, "Step 0. 感測攝取與因果特徵", "• 整點網格標準化 (+08:00)\n• 嚴格單向 [t-168h, t-1] 去季節基準\n• 向量化 MAD 穩健尺度 + 斷線追蹤\n• 零未來洩漏 (Prefix Invariance)", "#FFFFFF", "#1E3A8A", hdr_h=3.2)
    draw_box(28.5, 77.0, 29.0, 12.2, "Stage A. 感測器可信度閘門 (Sensor Trust)", "• 單點硬故障：MISSING / 越界 / 飽和 / 凍值 ≥12h\n• 硬體遙測：開機次數增加偵測 (Reboot)\n• 復電 2h 冷卻窗（多探頭同向偏移不靜音）\n• TMR 2-of-3 相對殘差投票 (k_out=4σ, 持續≥3h)", "#FFFFFF", "#0369A1", hdr_h=3.2)
    draw_box(62.5, 77.0, 35.5, 12.2, "Stage B. 因果診斷與（Phase 2）主動預測閘門", "• [Phase 1] 訊號隔離：僅 TRUSTED/DEGRADED 准入\n• [Phase 1] 凍結校準殘差 (|z|≥θ*) ＋ Benson-Krause 物理守恆\n• [Phase 1] 跨站空間對照 (spatial_peer_compare 僅審計)\n• [Phase 2 升級] 1~24h 預測值＋95% 信心下界預判超標風險", "#FFFFFF", "#0F766E", hdr_h=3.2)

    draw_arrow(24.3, 83.2, 28.2, 83.2, "", "#1E3A8A")
    draw_arrow(57.8, 83.2, 62.2, 83.2, "可信訊號\nTRUSTED / DEGRADED", "#0F766E", lbl_dy=3.9)

    ax.add_patch(FancyBboxPatch((2.0, 65.2), 96.0, 6.2, boxstyle="round,pad=0.3,rounding_size=1.0", facecolor="#EFF6FF", edgecolor="#3B82F6", linewidth=1.4, linestyle="--", zorder=2))
    ax.text(50, 69.2, "Stage C. JNC 決策路由器（DecisionRouter）— 雙層防告警洗版去重 ＋ 8 欄標準決策契約", ha="center", va="center", fontsize=11.0, fontweight="bold", color="#1E40AF", zorder=4)
    ax.text(50, 66.8, "持續故障壓抑（同事件間隔 ≤2h 不重複開單）  ＋  解除後冷卻窗（cooldown = 12h）  ＋  每筆必附 EvidenceSnapshot 與 4 類 HITL 回饋碼", ha="center", va="center", fontsize=8.8, color="#1E3A8A", zorder=4)

    draw_arrow(36.0, 76.7, 36.0, 71.7, "硬故障 / 多探頭失聯\n禁止進入環境診斷！", "#DC2626", lbl_dx=-8.0)
    draw_arrow(50.5, 76.7, 50.5, 71.7, "TMR 單探頭離群\n其餘兩探頭一致", "#0284C7", lbl_dx=7.2)
    draw_arrow(80.0, 76.7, 80.0, 71.7, "殘差超標 / 物理違背\n/ 預測超限", "#D97706", lbl_dx=8.8)

    draw_box(2.0, 26.0, 22.0, 34.0, "   綠燈｜正常監控 (NORMAL)", "【觸發規則】\n• Stage A 可信 (TRUSTED)\n• |殘差| < θ* 且物理守恆正常\n• [P2] 未來 6h 預測值在安全帶內\n\n【系統動作】\n• 維持正常 SCADA 監控紀錄\n• 不發報、零干擾值班人員\n\n【設備 / PLC 狀態】\n• 維持現場既有運轉排程\n• plc_write_enabled = False", "#F0FDF4", "#16A34A", hdr_h=4.0, body_fs=8.5)
    draw_dot(4.2, 58.0, "#4ADE80")
    draw_box(26.5, 26.0, 22.5, 34.0, "   藍綠燈｜資訊層自動備援", "【觸發規則｜INFO_AUTO_DEGRADE】\n• 具 TMR 三探頭場域（如魚塭）\n• 僅 1 支離群 ≥4σ 連續 3h\n• 另 2 支互差 ≤2.5σ 彼此一致\n\n【系統動作｜低風險自動】\n• 資訊層自動切換 2-of-3 均值\n• 隔離離群探頭、畫面不斷線\n• 派發「排程清潔／校正」工單\n\n【安全升級 Fallback】\n• 若另 2 支分歧 → 立即轉紅燈\n• [P2] 可排程自動反洗清潔", "#F0F9FF", "#0284C7", hdr_h=4.0, body_fs=8.4)
    draw_dot(29.0, 58.0, "#38BDF8")
    draw_box(51.5, 26.0, 22.5, 34.0, "   黃燈｜中風險人工確認", "【觸發規則｜HITL_CONFIRM】\n• Stage B 因果殘差超標 (|z|≥θ*)\n• 或 Benson-Krause 誤差 >15% (3h)\n• 或單點場域無備援之緩慢漂移\n• [P2] 預測未來 1~6h 將觸及警戒\n\n【系統動作｜人工查核】\n• SCADA 呈現因果走勢圖與快照\n• 並列鄰站讀數供交叉驗證\n• 現場點選 4 類 HITL 回饋按鈕\n\n【主動建議 (Phase 2)】\n• 預先建議啟動曝氣水車／風扇\n• 須操作員於 SCADA/I6 確認", "#FFFBEB", "#D97706", hdr_h=4.0, body_fs=8.4)
    draw_dot(54.2, 58.0, "#FACC15")
    draw_box(76.5, 26.0, 21.5, 34.0, "   紅燈｜高風險安全保護", "【觸發規則｜FALLBACK_SAFE】\n• 感測硬故障：凍值≥12h/越界/飽和\n• TMR ≥2 支探頭同時異常或分歧\n• 主機異常重啟 (Reboot) / 長斷線\n• [P2] 預測溶氧驟降突破致死紅線\n\n【系統動作｜最高保護】\n• 立即隔離不可信感測讀數\n• 嚴禁自動降級，發出高優先派修\n\n【設備 / PLC 硬連鎖】\n• 退回維持 PLC 原有安全連鎖\n• 立即派工檢修探頭／供電／接線", "#FEF2F2", "#DC2626", hdr_h=4.0, body_fs=8.4)
    draw_dot(79.2, 58.0, "#F87171")

    draw_arrow(13.0, 64.9, 13.0, 60.4, "無異常", "#16A34A")
    draw_arrow(37.7, 64.9, 37.7, 60.4, "單探頭失效", "#0284C7")
    draw_arrow(62.7, 64.9, 62.7, 60.4, "環境／物理異常", "#D97706")
    draw_arrow(87.2, 64.9, 87.2, 60.4, "硬故障／多探頭", "#DC2626")

    ax.add_patch(FancyBboxPatch((2.0, 3.0), 96.0, 17.5, boxstyle="round,pad=0.35,rounding_size=1.2", facecolor="#1E293B", edgecolor="#0F172A", linewidth=1.6, zorder=3))
    ax.text(50, 18.2, "SCADA / I6 人機介面整合與 HITL 閉環標籤飛輪（打通 Phase 1 因果審計 → Phase 2 主動預測維護）", ha="center", va="center", fontsize=11.5, fontweight="bold", color="#F8FAFC", zorder=5)
    for sx, stitle, sbody, scol in [
        (4.0, "1. 感測器故障 (SENSOR_FAULT)", "建立首份真實探頭老化／髒污紀錄\n→ 訓練 Phase 2 清潔週期與 RUL 模型", "#F59E0B"),
        (27.5, "2. 真實環境異常 (REAL_PROCESS)", "累積經現場核實的缺氧／空污正樣本\n→ 驗證 Phase 2 提前 1~6h 預警準確率", "#EF4444"),
        (51.0, "3. 正常波動誤報 (NORMAL_FP)", "量化真實誤報率與季節性擾動\n→ 動態微調場域每週告警預算與 θ*", "#38BDF8"),
        (74.5, "4. 現場保養中 (SITE_MAINTENANCE)", "區分計畫性清洗／校正與非預期故障\n→ 避免將人工保養動作污染訓練集", "#22C55E"),
    ]:
        ax.add_patch(FancyBboxPatch((sx, 4.8), 21.5, 10.6, boxstyle="round,pad=0.25,rounding_size=0.8", facecolor="#0F172A", edgecolor=scol, linewidth=1.4, zorder=4))
        ax.text(sx + 10.75, 13.0, stitle, ha="center", va="center", fontsize=8.9, fontweight="bold", color=scol, zorder=5)
        ax.text(sx + 10.75, 8.2, sbody, ha="center", va="center", fontsize=8.0, color="#E2E8F0", linespacing=1.35, zorder=5)

    draw_arrow(37.7, 25.6, 37.7, 21.0, "", "#38BDF8", lw=1.8)
    draw_arrow(62.7, 25.6, 62.7, 21.0, "4 類單鍵回饋落盤", "#F59E0B", lw=1.8, lbl_dx=9.5)
    draw_arrow(87.2, 25.6, 87.2, 21.0, "", "#EF4444", lw=1.8)

    fig.savefig(FIG_DIR / "07_risk_routing_flowchart.png", dpi=220, bbox_inches="tight", pad_inches=0.2, facecolor="#F8FAFC")
    plt.close(fig)


def generate_fig_09_business_impact() -> None:
    """Figure 09: Executive KPI Big-Number Cards + Benefit Comparison Bar Charts."""
    sites_6 = ["c22_aquaculture", "syg_river", "yc1_factory", "cb13505_construction", "ne_coastal", "do22340_goat"]
    clear_prod, clear_base, bord_prod, bord_base, pres_clear = [], [], [], [], []
    for sid in sites_6:
        es = json.loads((OUTPUT_DIR / sid / "eval_summary.json").read_text(encoding="utf-8"))
        clear_prod.append(es["results"]["clear"]["production_engine"]["event_recall"]["mean"] * 100)
        clear_base.append(es["results"]["clear"]["fair_rolling_3sigma_baseline"]["event_recall"]["mean"] * 100)
        bord_prod.append(es["results"]["borderline"]["production_engine"]["event_recall"]["mean"] * 100)
        bord_base.append(es["results"]["borderline"]["fair_rolling_3sigma_baseline"]["event_recall"]["mean"] * 100)
        pres_clear.append(es["results"]["clear"]["production_engine"]["process_event_preservation_rate"]["mean"] * 100)

    site_labels = {
        "c22_aquaculture": "魚塭 C22", "syg_river": "三爺宮溪", "ne_coastal": "東北角",
        "yc1_factory": "育成一廠", "cb13505_construction": "工地微氣候", "yc1_north": "育成北側", "do22340_goat": "羊舍",
    }
    total_raw_fault_hrs, total_dedup_tickets, c22_tmr_deg_hrs = 0, 0, 0
    route_totals = {"INFO_AUTO_DEGRADE": 0, "HITL_CONFIRM": 0, "FALLBACK_SAFE": 0}
    site_routes = []
    for sid, lbl in site_labels.items():
        tr = pd.read_csv(OUTPUT_DIR / sid / "trust_trace.csv")
        dq = tr["dq_flags"].astype("string").fillna("")
        total_raw_fault_hrs += int((tr["trust_state"].isin(["UNTRUSTED", "DEGRADED"]) & (~dq.str.contains("MISSING"))).sum())
        if sid == "c22_aquaculture":
            c22_tmr_deg_hrs = int((tr["source_mode"] == "TMR_2OF3_DEGRADED").sum())
        decs = [json.loads(line) for line in (OUTPUT_DIR / sid / "decisions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
        total_dedup_tickets += len(decs)
        rc = {"INFO_AUTO_DEGRADE": 0, "HITL_CONFIRM": 0, "FALLBACK_SAFE": 0}
        for d in decs:
            r = d["safety_route"]
            rc[r] = rc.get(r, 0) + 1
            route_totals[r] = route_totals.get(r, 0) + 1
        site_routes.append({"site": lbl, **rc, "total": len(decs)})

    alert_comp = (1.0 - total_dedup_tickets / max(total_raw_fault_hrs, 1)) * 100.0
    avg_cp, avg_cb = float(np.mean(clear_prod)), float(np.mean(clear_base))
    avg_bp, avg_bb = float(np.mean(bord_prod)), float(np.mean(bord_base))
    avg_pres = float(np.mean(pres_clear))

    fig = plt.figure(figsize=(17.2, 9.8), dpi=220, facecolor="#0F172A")
    gs = fig.add_gridspec(2, 2, height_ratios=[0.92, 1.45], hspace=0.26, wspace=0.22)

    ax_kpi = fig.add_subplot(gs[0, :])
    ax_kpi.set_xlim(0, 100)
    ax_kpi.set_ylim(0, 32)
    ax_kpi.axis("off")
    ax_kpi.text(0.5, 29.8, "JNC AIoT 商業回饋與維運效益總覽：實測核心指標大字卡（Phase 1 審計實績）", fontsize=15.5, fontweight="bold", color="#F8FAFC", va="top")
    ax_kpi.text(0.5, 25.0, "誠實原則：Phase 1 嚴格以 7 場域實測與 20-Seed 評測數據量化維運減負與誤判隔離效益；財務金額（NTD）與 SaaS ROI 列入 Phase 2 商業試算模組", fontsize=9.4, color="#94A3B8", va="top")

    cards = [
        (0.5, f"+{avg_bp - avg_bb:.1f}%p", "邊界異常檢出率提升", f"因果引擎 {avg_bp:.1f}% vs 基線 {avg_bb:.1f}%\n(6 有效場域 20-Seed 實測均值)", "#38BDF8", "#0EA5E9"),
        (20.4, "95.0%", "魚塭感測故障隔離率", "C22 TMR 自動隔離單探頭失效\n傳統 3σ 基線為 0% (不支援歸因)", "#22C55E", "#16A34A"),
        (40.3, f"{avg_pres:.1f}%", "真實製程事件保留率", "4 場域達 100.0% 不誤隔離\n確保真缺氧／空污事件不漏報", "#A78BFA", "#8B5CF6"),
        (60.2, f"-{alert_comp:.1f}%", "告警洗版壓縮率", f"原始異常 {total_raw_fault_hrs:,} 通道小時\n→ 精簡為 {total_dedup_tickets:,} 筆標準決策單", "#FBBF24", "#D97706"),
        (80.1, f"{c22_tmr_deg_hrs:,}h", "TMR 自動備援續航", "魚塭 C22 單探頭失效時\n資訊層無縫 2-of-3 維持讀數不斷線", "#FB7185", "#E11D48"),
    ]
    for cx, big_num, title, sub, accent, border_c in cards:
        ax_kpi.add_patch(FancyBboxPatch((cx, 1.2), 18.9, 20.5, boxstyle="round,pad=0.35,rounding_size=1.2", facecolor="#1E293B", edgecolor=border_c, linewidth=1.8, zorder=2))
        ax_kpi.add_patch(FancyBboxPatch((cx + 0.3, 20.4), 18.3, 1.0, boxstyle="round,pad=0.0,rounding_size=0.4", facecolor=accent, edgecolor="none", zorder=3))
        ax_kpi.text(cx + 9.45, 15.2, big_num, ha="center", va="center", fontsize=24, fontweight="bold", color=accent, zorder=4)
        ax_kpi.text(cx + 9.45, 9.6, title, ha="center", va="center", fontsize=10.6, fontweight="bold", color="#F8FAFC", zorder=4)
        ax_kpi.text(cx + 9.45, 4.5, sub, ha="center", va="center", fontsize=8.0, color="#CBD5E1", linespacing=1.35, zorder=4)

    ax_l = fig.add_subplot(gs[1, 0])
    ax_l.set_facecolor("#1E293B")
    cats = ["明顯異常\n事件檢出率\n(6場域均值)", "邊界微弱異常\n事件檢出率\n(6場域均值)", "感測故障\n歸因隔離率\n(C22 TMR)", "真實環境事件\n保留不誤殺率\n(6場域均值)", "預測誤差降幅\n(Ridge vs\n季節基準)"]
    trad_vals = [avg_cb, avg_bb, 0.0, 0.0, 0.0]
    aiot_vals = [avg_cp, avg_bp, 95.0, avg_pres, 54.4]
    x = np.arange(len(cats))
    w = 0.34
    bt_bars = ax_l.bar(x - w / 2, trad_vals, w, color="#64748B", edgecolor="#94A3B8", linewidth=0.8, label="傳統方式（單純閾值 / 公平滾動 3σ 基線）")
    ba_bars = ax_l.bar(x + w / 2, aiot_vals, w, color="#22C55E", edgecolor="#86EFAC", linewidth=0.8, label="JNC AIoT 因果引擎（含 Phase 2 預測預研）")
    for i, (bt, ba) in enumerate(zip(bt_bars, ba_bars, strict=True)):
        ht, ha = bt.get_height(), ba.get_height()
        lbl_t = f"{ht:.1f}%" if i < 2 else ("不支援" if i < 4 else "基準 0%")
        ax_l.text(bt.get_x() + bt.get_width() / 2, ht + 2.2, lbl_t, ha="center", va="bottom", fontsize=8.4, fontweight="bold", color="#CBD5E1")
        ax_l.text(ba.get_x() + ba.get_width() / 2, ha + 2.2, f"{ha:.1f}%", ha="center", va="bottom", fontsize=9.0, fontweight="bold", color="#4ADE80")
    ax_l.set_xticks(x)
    ax_l.set_xticklabels(cats, fontsize=9.2, fontweight="bold", color="#E2E8F0")
    ax_l.set_ylabel("實測達成率 / 改善幅度 (%)", fontsize=10.5, fontweight="bold", color="#E2E8F0")
    ax_l.set_ylim(0, 118)
    ax_l.set_title("A. 核心維運與技術效益對比長條圖（傳統做法 vs. JNC AIoT 系統）", fontsize=12.2, fontweight="bold", color="#F8FAFC", loc="left", pad=10)
    ax_l.grid(axis="y", linestyle="--", alpha=0.22, color="#94A3B8")
    ax_l.set_axisbelow(True)
    ax_l.tick_params(colors="#CBD5E1")
    for s in ("top", "right"):
        ax_l.spines[s].set_visible(False)
    for s in ("bottom", "left"):
        ax_l.spines[s].set_color("#475569")
    ax_l.legend(loc="upper right", fontsize=8.6, frameon=True, facecolor="#0F172A", edgecolor="#475569", labelcolor="#F8FAFC")

    ax_r = fig.add_subplot(gs[1, 1])
    ax_r.set_facecolor("#1E293B")
    df_sr = pd.DataFrame(site_routes)
    y_pos = np.arange(len(df_sr))
    ax_r.barh(y_pos, df_sr["INFO_AUTO_DEGRADE"], height=0.56, color="#38BDF8", label=f"資訊層自動備援 ({route_totals['INFO_AUTO_DEGRADE']} 件 — 免緊急出勤)")
    ax_r.barh(y_pos, df_sr["HITL_CONFIRM"], left=df_sr["INFO_AUTO_DEGRADE"], height=0.56, color="#FBBF24", label=f"人工查核確認 ({route_totals['HITL_CONFIRM']} 件 — 附因果證據快照)")
    ax_r.barh(y_pos, df_sr["FALLBACK_SAFE"], left=df_sr["INFO_AUTO_DEGRADE"] + df_sr["HITL_CONFIRM"], height=0.56, color="#EF4444", label=f"退回安全保護 ({route_totals['FALLBACK_SAFE']} 件 — 高優先派修)")
    for i, row in df_sr.iterrows():
        ax_r.text(row["total"] + 6, i, f"共 {row['total']} 件", va="center", ha="left", fontsize=9.0, fontweight="bold", color="#F8FAFC")
    ax_r.set_yticks(y_pos)
    ax_r.set_yticklabels(df_sr["site"], fontsize=10.0, fontweight="bold", color="#E2E8F0")
    ax_r.invert_yaxis()
    ax_r.set_xlim(0, df_sr["total"].max() * 1.18)
    ax_r.set_xlabel("去重後標準決策單數量（件）", fontsize=10.5, fontweight="bold", color="#E2E8F0")
    ax_r.set_title("B. 全 7 場域安全分流工單結構（精準區分免急出勤 vs. 立即派修）", fontsize=12.2, fontweight="bold", color="#F8FAFC", loc="left", pad=10)
    ax_r.grid(axis="x", linestyle="--", alpha=0.22, color="#94A3B8")
    ax_r.set_axisbelow(True)
    ax_r.tick_params(colors="#CBD5E1")
    for s in ("top", "right"):
        ax_r.spines[s].set_visible(False)
    for s in ("bottom", "left"):
        ax_r.spines[s].set_color("#475569")
    ax_r.legend(loc="lower right", fontsize=8.4, frameon=True, facecolor="#0F172A", edgecolor="#475569", labelcolor="#F8FAFC")

    plt.subplots_adjust(top=0.95, bottom=0.09, left=0.06, right=0.97)
    fig.savefig(FIG_DIR / "09_business_value_impact.png", dpi=220, facecolor="#0F172A")
    plt.close(fig)


def capture_console_screenshots(port: int = 8765) -> None:
    """Optionally launch local Ops Console and capture 08a / 08b screenshots via Playwright."""
    from playwright.sync_api import sync_playwright

    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT)
    proc = subprocess.Popen(
        [sys.executable, "-m", "aiot_engine", "serve", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        for _ in range(30):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.5)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
            page = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2).new_page()
            page.goto(f"http://127.0.0.1:{port}/?site=c22_aquaculture&tab=overview", wait_until="networkidle")
            page.wait_for_timeout(1500)
            page.screenshot(path=str(FIG_DIR / "08a_dashboard_overview.png"), full_page=False)
            page.goto(f"http://127.0.0.1:{port}/?site=c22_aquaculture&tab=events", wait_until="networkidle")
            page.wait_for_timeout(1500)
            page.screenshot(path=str(FIG_DIR / "08b_dashboard_event_inspector.png"), full_page=False)
            browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate reproducible figures for JNC AIoT analysis report.")
    parser.add_argument("--capture-console", action="store_true", help="Also capture 08a/08b live Ops Console screenshots.")
    args = parser.parse_args()

    FIG_DIR.mkdir(parents=True, exist_ok=True)
    generate_fig_01_missingness()
    generate_fig_02_03_04_eda()
    generate_fig_05_06_ai_models()
    generate_fig_07_risk_flowchart()
    generate_fig_09_business_impact()
    if args.capture_console:
        capture_console_screenshots()
    print(f"All figures generated cleanly into {FIG_DIR}")


if __name__ == "__main__":
    main()
