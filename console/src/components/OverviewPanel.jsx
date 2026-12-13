import React, { useState } from 'react'
import { ArrowRight, ChevronDown, ChevronRight, Info } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

const MODE_META = {
  RAW: { label: '正常數據', color: '#22C55E' },
  TMR_2OF3_DEGRADED: { label: '已自動切換備援數據', color: '#F59E0B' },
  UNTRUSTED_FALLBACK: { label: '異常隔離（交由現場保護）', color: '#EF4444' },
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
  const modeData = Object.entries(MODE_META).map(([key, meta]) => ({
    key,
    name: meta.label,
    pct: Number((((modeCounts[key] || 0) / totalPoints) * 100).toFixed(1)),
    count: modeCounts[key] || 0,
    color: meta.color,
  }))

  const ev = site.eval_summary
  const pendingCount = Math.max(0, (site.decision_count || 0) - (site.reviewed_count || 0))

  return (
    <div className="space-y-5">
      {/* Site Summary Header */}
      <div className="rounded-xl border border-[#334155] bg-[#1B2336] p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-xl font-semibold text-[#F8FAFC]">{site.display_name}</h2>
            <p className="mt-1 text-sm text-[#CBD5E1]">{describeMethod(site)}</p>
            {site.ingestion_audit && (
              <p className="mt-1.5 text-xs text-[#94A3B8]">
                資料期間：
                <span className="font-mono-data text-[#E2E8F0]">
                  {site.ingestion_audit.start_timestamp?.slice(0, 10)} 至 {site.ingestion_audit.end_timestamp?.slice(0, 10)}
                </span>
                {' ｜ '}共收錄{' '}
                <span className="font-mono-data text-[#E2E8F0]">
                  {site.ingestion_audit.raw_row_count?.toLocaleString()}
                </span>{' '}
                筆小時紀錄
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onGoEvents}
            className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-[#22C55E] px-4 py-2.5 text-sm font-semibold text-[#0F172A] transition-colors hover:bg-[#16A34A]"
          >
            處理異常事件（{pendingCount} 筆待確認）
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        {site.unverified_assumptions?.length > 0 && (
          <div className="mt-4 rounded-lg border border-[#475569]/70 bg-[#0F172A]/60 p-3 text-xs text-[#CBD5E1]">
            <div className="mb-1 flex items-center gap-1.5 font-medium text-[#FDE68A]">
              <Info className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              解讀提醒
            </div>
            <ul className="list-disc space-y-0.5 pl-5 text-[#94A3B8]">
              {site.unverified_assumptions.map((a, i) => (
                <li key={i}>{a}</li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {/* 4 Clean KPI Cards */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div className="rounded-xl border border-[#334155] bg-[#1B2336] p-4">
          <div className="text-xs text-[#94A3B8]">偵測到的異常事件</div>
          <div className="mt-1.5 font-mono-data text-2xl font-bold text-[#F8FAFC]">{site.decision_count}</div>
        </div>
        <div className="rounded-xl border border-[#334155] bg-[#1B2336] p-4">
          <div className="text-xs text-[#F59E0B]">已自動切換備援讀數</div>
          <div className="mt-1.5 font-mono-data text-2xl font-bold text-[#F8FAFC]">{site.auto_degrade_count}</div>
        </div>
        <div className="rounded-xl border border-[#334155] bg-[#1B2336] p-4">
          <div className="text-xs text-[#EF4444]">已交由現場保護／需檢修</div>
          <div className="mt-1.5 font-mono-data text-2xl font-bold text-[#F8FAFC]">{site.fallback_count}</div>
        </div>
        <div className="rounded-xl border border-[#334155] bg-[#1B2336] p-4">
          <div className="text-xs text-[#22C55E]">現場人員已完成確認</div>
          <div className="mt-1.5 font-mono-data text-2xl font-bold text-[#F8FAFC]">
            {site.reviewed_count === 0 ? '尚未標記' : `${site.reviewed_count} / ${site.decision_count}`}
          </div>
        </div>
      </div>

      {/* Data Quality Breakdown */}
      <div className="rounded-xl border border-[#334155] bg-[#1B2336] p-5">
        <h3 className="mb-3 text-sm font-semibold text-[#F8FAFC]">整體感測數據健康比例</h3>
        <div className="h-40 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={modeData} layout="vertical" margin={{ top: 4, right: 24, left: 10, bottom: 4 }}>
              <CartesianGrid stroke="#334155" strokeDasharray="3 3" opacity={0.35} />
              <XAxis
                type="number"
                domain={[0, 100]}
                unit="%"
                tick={{ fill: '#94A3B8', fontSize: 11, fontFamily: 'Fira Code' }}
                stroke="#475569"
              />
              <YAxis
                type="category"
                dataKey="name"
                width={175}
                tick={{ fill: '#E2E8F0', fontSize: 12 }}
                stroke="#475569"
              />
              <Tooltip
                contentStyle={{ backgroundColor: '#0F172A', borderColor: '#475569', fontSize: '12px' }}
                formatter={(v, _n, p) => [`${v}%（${p.payload.count.toLocaleString()} 筆感測讀數）`, '比例']}
              />
              <Bar dataKey="pct" radius={[0, 4, 4, 0]} isAnimationActive={false}>
                {modeData.map((entry) => (
                  <Cell key={entry.key} fill={entry.color} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Collapsible System Accuracy Verification Table */}
      <div className="rounded-xl border border-[#334155] bg-[#1B2336]">
        <button
          type="button"
          onClick={() => setShowBench((v) => !v)}
          className="flex w-full cursor-pointer items-center justify-between px-5 py-3.5 text-left text-sm font-semibold text-[#F8FAFC] hover:bg-[#272F42]/40"
        >
          <span>系統壓力測試結果（與傳統門檻方法對照）</span>
          {showBench ? <ChevronDown className="h-4 w-4 text-[#94A3B8]" /> : <ChevronRight className="h-4 w-4 text-[#94A3B8]" />}
        </button>

        {showBench && (
          <div className="border-t border-[#334155] p-5">
            {!ev || ev.skipped ? (
              <p className="text-xs text-[#94A3B8]">
                {ev?.skipped_reason || '此場域有效資料天數不足，不進行模擬壓力測試。'}
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#475569] text-[#94A3B8]">
                      <th className="py-2 pr-3">模擬異常強度</th>
                      <th className="py-2 pr-3">方法</th>
                      <th className="py-2 pr-3">異常抓出率（95% 區間）</th>
                      <th className="py-2 pr-3">平均發現時間</th>
                      <th className="py-2 pr-3">感測器故障正確隔離率</th>
                      <th className="py-2">每週背景告警數</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#334155]/70 font-mono-data">
                    {Object.entries(ev.results || {}).map(([sev, block]) =>
                      [
                        ['production_engine', '本系統', true],
                        ['fair_rolling_3sigma_baseline', '傳統統計門檻', false],
                      ].map(([k, label, isProd]) => {
                        const m = block[k]
                        return (
                          <tr key={`${sev}-${k}`} className={isProd ? 'bg-[#0F172A]/40 text-[#F8FAFC]' : 'text-[#94A3B8]'}>
                            <td className="py-2 pr-3 font-sans">{SEV_LABEL[sev] || sev}</td>
                            <td className="py-2 pr-3 font-sans font-medium">{label}</td>
                            <td className="py-2 pr-3">
                              <span className={isProd ? 'font-semibold text-[#22C55E]' : ''}>
                                {(m.event_recall.mean * 100).toFixed(1)}%
                              </span>{' '}
                              ({(m.event_recall.ci95_low * 100).toFixed(0)}%~{(m.event_recall.ci95_high * 100).toFixed(0)}%)
                            </td>
                            <td className="py-2 pr-3">{m.mean_detection_delay_h.mean.toFixed(1)} 小時</td>
                            <td className="py-2 pr-3">{(m.sensor_fault_isolation_rate.mean * 100).toFixed(1)}%</td>
                            <td className="py-2">{m.realized_fp_per_week.mean.toFixed(1)} 次/週</td>
                          </tr>
                        )
                      }),
                    )}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
