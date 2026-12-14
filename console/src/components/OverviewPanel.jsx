import React, { useState } from 'react'
import { ArrowRight, ChevronDown, ChevronRight, Info } from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

const MODE_META = {
  RAW: { label: '正常數據', color: '#22C55E', textCls: 'text-accent' },
  TMR_2OF3_DEGRADED: { label: '自動備援運作中', color: '#F59E0B', textCls: 'text-warning-soft' },
  UNTRUSTED_FALLBACK: { label: '已隔離／斷線缺值', color: '#EF4444', textCls: 'text-destructive-text' },
}

const SEV_LABEL = {
  borderline: '輕微異常',
  clear: '明顯異常',
}

function describeMethod(site) {
  if (site.has_tmr) return '透過三支同質探頭互相驗證，單支故障時自動改採另兩支均值'
  if (site.has_physics) return '透過水質物理公式檢核數據合理性，並比對歷史走勢'
  if (site.has_telemetry) return '短天期監測站，著重追蹤主機異常重啟與訊號中斷'
  if (site.has_spatial_peers) return '透過歷史走勢偵測異常，並提供鄰近測站讀數作為交叉對照'
  return '透過各感測器自身過去一週同時段的歷史走勢偵測異常'
}

export default function OverviewPanel({ site, onGoEvents }) {
  const [showBench, setShowBench] = useState(false)

  if (!site) return null

  const modeCounts = site.source_mode_counts || {}
  const totalPoints = Object.values(modeCounts).reduce((a, b) => a + b, 0) || 1
  const modeData = Object.entries(MODE_META).map(([key, meta]) => {
    const pct = Number((((modeCounts[key] || 0) / totalPoints) * 100).toFixed(1))
    return {
      key,
      name: meta.label,
      pct,
      pctLabel: `${pct}%`,
      count: modeCounts[key] || 0,
      color: meta.color,
      textCls: meta.textCls,
    }
  })

  const fallbackPct = modeData.find((m) => m.key === 'UNTRUSTED_FALLBACK')?.pct || 0
  const ev = site.eval_summary
  const pendingCount = Math.max(0, (site.decision_count || 0) - (site.reviewed_count || 0))
  const hitlCount = site.hitl_count ?? 0

  return (
    <div className="space-y-5">
      {/* Site Summary Header */}
      <section className="rounded-xl border border-border-subtle bg-surface p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="min-w-0">
            <h2 className="text-xl font-semibold text-foreground">{site.display_name}</h2>
            <p className="mt-1 max-w-prose text-sm leading-relaxed text-foreground-secondary">
              {describeMethod(site)}
            </p>
            {site.ingestion_audit && (
              <p className="mt-1.5 text-xs text-muted-foreground">
                資料期間：
                <span className="font-mono-data text-foreground-secondary">
                  {site.ingestion_audit.start_timestamp?.slice(0, 10)} 至{' '}
                  {site.ingestion_audit.end_timestamp?.slice(0, 10)}
                </span>
                {' ｜ '}共收錄{' '}
                <span className="font-mono-data text-foreground-secondary">
                  {site.ingestion_audit.raw_row_count?.toLocaleString()}
                </span>{' '}
                筆有效小時紀錄
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onGoEvents}
            className="inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-lg bg-accent px-4 py-2.5 text-sm font-semibold text-canvas transition-colors hover:bg-accent-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
          >
            處理異常事件（{pendingCount} 筆待確認）
            <ArrowRight className="size-4" aria-hidden="true" />
          </button>
        </div>

        {site.unverified_assumptions?.length > 0 && (
          <div className="mt-4 rounded-lg border border-border-strong/70 bg-canvas/60 p-3.5 text-xs text-foreground-secondary">
            <div className="mb-1 flex items-center gap-1.5 font-medium text-warning-soft">
              <Info className="size-4 shrink-0" aria-hidden="true" />
              場域判讀注意事項
            </div>
            <ul className="list-disc space-y-1 pl-5 leading-relaxed text-muted-foreground">
              {site.unverified_assumptions.map((a, i) => (
                <li key={i}>{a}</li>
              ))}
            </ul>
          </div>
        )}
      </section>

      {/* 5 Action-Oriented KPI Cards (totals match: fallback + hitl + auto_degrade = decision_count) */}
      <section aria-label="場域關鍵指標" className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <div className="rounded-xl border border-border-subtle bg-surface p-4">
          <div className="text-xs font-medium text-muted-foreground">異常事件總計</div>
          <div className="mt-1.5 font-mono-data text-2xl font-bold text-foreground">
            {site.decision_count}
          </div>
          <div className="mt-1 text-xs text-muted-foreground">
            已確認 {site.reviewed_count} / {site.decision_count}
          </div>
        </div>
        <div className="rounded-xl border border-border-subtle bg-surface p-4">
          <div className="text-xs font-medium text-destructive-text">需立即派修</div>
          <div className="mt-1.5 font-mono-data text-2xl font-bold text-foreground">
            {site.fallback_count}
          </div>
          <div className="mt-1 text-xs text-muted-foreground">已隔離不可信通道</div>
        </div>
        <div className="rounded-xl border border-border-subtle bg-surface p-4">
          <div className="text-xs font-medium text-signal-soft">請確認現場</div>
          <div className="mt-1.5 font-mono-data text-2xl font-bold text-foreground">
            {hitlCount}
          </div>
          <div className="mt-1 text-xs text-muted-foreground">待人工確認真偽</div>
        </div>
        <div className="rounded-xl border border-border-subtle bg-surface p-4">
          <div className="text-xs font-medium text-warning-soft">排程保養</div>
          <div className="mt-1.5 font-mono-data text-2xl font-bold text-foreground">
            {site.auto_degrade_count}
          </div>
          <div className="mt-1 text-xs text-muted-foreground">已自動切至備援探頭</div>
        </div>
        <div className="col-span-2 rounded-xl border border-border-subtle bg-surface p-4 sm:col-span-1">
          <div className="text-xs font-medium text-accent">人工確認進度</div>
          <div className="mt-1.5 font-mono-data text-2xl font-bold text-foreground">
            {site.decision_count > 0
              ? `${Math.round(((site.reviewed_count || 0) / site.decision_count) * 100)}%`
              : '100%'}
          </div>
          <div className="mt-1 text-xs text-muted-foreground">
            {pendingCount === 0 ? '已全數確認' : `尚餘 ${pendingCount} 筆待標記`}
          </div>
        </div>
      </section>

      {/* Data Quality Breakdown */}
      <section className="rounded-xl border border-border-subtle bg-surface p-5">
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
          <h3 className="text-sm font-semibold text-foreground">整體感測數據健康比例</h3>
          <span className="text-xs text-muted-foreground">
            統計基準：小時 × 感測通道時序點位（共{' '}
            <span className="font-mono-data text-foreground-secondary">
              {totalPoints.toLocaleString()}
            </span>{' '}
            點，含斷線缺值時段）
          </span>
        </div>

        {fallbackPct >= 50 && (
          <p className="mb-3 rounded-lg border border-warning/40 bg-warning/10 px-3 py-2 text-xs text-warning-soft">
            此場域「已隔離／斷線缺值」比例偏高（{fallbackPct}%），主要包含主機離線或未回傳資料之時段，並非全數為感測器硬體損壞。
          </p>
        )}

        {/* Mobile-friendly accessible progress list (< 640px) */}
        <div className="space-y-3 sm:hidden">
          {modeData.map((item) => (
            <div key={item.key} className="space-y-1.5">
              <div className="flex items-baseline justify-between gap-2 text-xs">
                <span className="font-medium text-foreground">{item.name}</span>
                <span className="font-mono-data text-muted-foreground">
                  <strong className={item.textCls}>{item.pct}%</strong>（{item.count.toLocaleString()} 點）
                </span>
              </div>
              <div className="h-2.5 w-full overflow-hidden rounded-full bg-canvas">
                <div
                  className="h-full rounded-full"
                  style={{
                    width: `${Math.min(100, Math.max(item.pct, item.count > 0 ? 2 : 0))}%`,
                    backgroundColor: item.color,
                  }}
                />
              </div>
            </div>
          ))}
        </div>

        {/* Desktop horizontal bar chart with direct percentage labels (>= 640px) */}
        <div className="hidden h-44 w-full sm:block">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={modeData} layout="vertical" margin={{ top: 4, right: 56, left: 10, bottom: 4 }}>
              <CartesianGrid stroke="#334155" strokeDasharray="3 3" opacity={0.35} />
              <XAxis
                type="number"
                domain={[0, 100]}
                unit="%"
                tick={{ fill: '#94A3B8', fontSize: 12, fontFamily: 'Fira Code' }}
                stroke="#475569"
              />
              <YAxis
                type="category"
                dataKey="name"
                width={150}
                tick={{ fill: '#E2E8F0', fontSize: 12 }}
                stroke="#475569"
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#0F172A',
                  borderColor: '#475569',
                  borderRadius: '8px',
                  fontSize: '12px',
                  color: '#F8FAFC',
                }}
                formatter={(v, _n, p) => [`${v}%（${p.payload.count.toLocaleString()} 個小時×通道點位）`, '比例']}
              />
              <Bar dataKey="pct" radius={[0, 4, 4, 0]} isAnimationActive={false}>
                {modeData.map((entry) => (
                  <Cell key={entry.key} fill={entry.color} />
                ))}
                <LabelList
                  dataKey="pctLabel"
                  position="right"
                  fill="#E2E8F0"
                  fontSize={12}
                  fontFamily="Fira Code"
                />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>

      {/* Collapsible System Accuracy Verification Table */}
      <section className="rounded-xl border border-border-subtle bg-surface">
        <button
          type="button"
          aria-expanded={showBench}
          aria-controls="benchmark-panel"
          onClick={() => setShowBench((v) => !v)}
          className="flex min-h-11 w-full cursor-pointer items-center justify-between rounded-xl px-5 py-3.5 text-left text-sm font-semibold text-foreground transition-colors hover:bg-surface-hover/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-signal"
        >
          <span>系統壓力測試結果（與傳統門檻方法對照）</span>
          {showBench ? (
            <ChevronDown className="size-4 text-muted-foreground" aria-hidden="true" />
          ) : (
            <ChevronRight className="size-4 text-muted-foreground" aria-hidden="true" />
          )}
        </button>

        {showBench && (
          <div id="benchmark-panel" className="space-y-3 border-t border-border-subtle p-5">
            {!ev || ev.skipped ? (
              <p className="text-sm text-muted-foreground">
                此場域有效連續觀測天數不足，系統已自動採用保守門檻運作，不進行模擬壓力測試對照。
              </p>
            ) : (
              <>
                <p className="rounded-lg border border-border-subtle bg-canvas/60 px-3.5 py-2.5 text-xs leading-relaxed text-muted-foreground">
                  <strong className="text-foreground-secondary">判讀說明：</strong>
                  傳統統計門檻的每週告警數較低，是因為它漏抓了多數真實異常（抓出率偏低）且<strong className="text-foreground-secondary">不具備感測器故障隔離能力（0.0%）</strong>；本系統的每週背景告警數包含探頭故障隔離與自動切換備援等維運通知。
                </p>
                <div className="overflow-x-auto">
                  <table className="w-full border-collapse text-left text-xs sm:text-sm">
                    <thead>
                      <tr className="border-b border-border-strong text-muted-foreground">
                        <th scope="col" className="py-2.5 pr-3">模擬異常強度</th>
                        <th scope="col" className="py-2.5 pr-3">方法</th>
                        <th scope="col" className="py-2.5 pr-3">異常抓出率（95% 區間）</th>
                        <th scope="col" className="py-2.5 pr-3">平均發現時間</th>
                        <th scope="col" className="py-2.5 pr-3">感測器故障正確隔離率</th>
                        <th scope="col" className="py-2.5">每週背景告警數</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border-subtle/70 font-mono-data">
                      {Object.entries(ev.results || {}).map(([sev, block]) =>
                        [
                          ['production_engine', '本系統', true],
                          ['fair_rolling_3sigma_baseline', '傳統統計門檻', false],
                        ].map(([k, label, isProd]) => {
                          const m = block[k]
                          return (
                            <tr
                              key={`${sev}-${k}`}
                              className={isProd ? 'bg-canvas/40 text-foreground' : 'text-muted-foreground'}
                            >
                              <td className="py-2.5 pr-3 font-sans">{SEV_LABEL[sev] || sev}</td>
                              <td className="py-2.5 pr-3 font-sans font-medium">{label}</td>
                              <td className="py-2.5 pr-3">
                                <span className={isProd ? 'font-semibold text-accent' : ''}>
                                  {(m.event_recall.mean * 100).toFixed(1)}%
                                </span>{' '}
                                ({(m.event_recall.ci95_low * 100).toFixed(0)}%~
                                {(m.event_recall.ci95_high * 100).toFixed(0)}%)
                              </td>
                              <td className="py-2.5 pr-3">{m.mean_detection_delay_h.mean.toFixed(1)} 小時</td>
                              <td className="py-2.5 pr-3">
                                <span className={isProd ? 'font-semibold text-foreground' : 'text-destructive-text'}>
                                  {(m.sensor_fault_isolation_rate.mean * 100).toFixed(1)}%
                                </span>
                              </td>
                              <td className="py-2.5">{m.realized_fp_per_week.mean.toFixed(1)} 次/週</td>
                            </tr>
                          )
                        }),
                      )}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </div>
        )}
      </section>
    </div>
  )
}
