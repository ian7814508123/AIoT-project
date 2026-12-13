import React from 'react'
import { AlertTriangle, CheckCircle2, Info, ShieldAlert, ShieldCheck } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

const MODE_META = {
  RAW: { label: '原始可信讀數 (RAW)', color: '#22C55E' },
  TMR_2OF3_DEGRADED: { label: '資訊層 2-of-3 自動降級', color: '#F59E0B' },
  UNTRUSTED_FALLBACK: { label: '不可信隔離 / 退回 PLC', color: '#EF4444' },
}

export default function OverviewPanel({ site, onGoEvents }) {
  if (!site) return null

  const modeCounts = site.source_mode_counts || {}
  const totalPoints = Object.values(modeCounts).reduce((a, b) => a + b, 0) || 1
  const modeData = Object.entries(MODE_META).map(([key, meta]) => ({
    key,
    name: meta.label,
    pct: Number((((modeCounts[key] || 0) / totalPoints) * 100).toFixed(2)),
    count: modeCounts[key] || 0,
    color: meta.color,
  }))

  const ev = site.eval_summary

  return (
    <div className="space-y-5">
      {/* Site Header + Capability Badges */}
      <div className="rounded-xl border border-[#475569]/70 bg-[#1B2336] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-xl font-semibold text-[#F8FAFC]">{site.display_name}</h2>
              <span className="rounded-md border border-[#475569] bg-[#0F172A] px-2 py-0.5 font-mono-data text-xs text-[#94A3B8]">
                {site.site_id}
              </span>
              <span className="rounded-md bg-[#38BDF8]/15 px-2 py-0.5 font-mono-data text-xs text-[#38BDF8]">
                信心上限：{site.max_confidence_tier}
              </span>
            </div>
            <p className="mt-1.5 text-xs text-[#94A3B8]">
              來源檔案：<span className="font-mono-data text-[#F8FAFC]">{site.csv_filename}</span>
              {site.ingestion_audit && (
                <>
                  {' ｜ '}區間：
                  <span className="font-mono-data text-[#F8FAFC]">
                    {site.ingestion_audit.start_timestamp?.slice(0, 10)} ~ {site.ingestion_audit.end_timestamp?.slice(0, 10)}
                  </span>
                  {' ｜ '}實測有效列：
                  <span className="font-mono-data text-[#F8FAFC]">{site.ingestion_audit.raw_row_count}</span>
                  {' / 網格 '}
                  <span className="font-mono-data text-[#F8FAFC]">{site.ingestion_audit.grid_row_count}</span>
                </>
              )}
            </p>
          </div>
          <button
            type="button"
            onClick={onGoEvents}
            className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-[#22C55E] px-3.5 py-2 text-xs font-semibold text-[#0F172A] transition-colors hover:bg-[#16A34A]"
          >
            <ShieldCheck className="h-4 w-4" aria-hidden="true" />
            前往事件審計與 HITL 回饋
          </button>
        </div>

        {/* Unverified Assumptions */}
        {site.unverified_assumptions?.length > 0 && (
          <div className="mt-4 rounded-lg border border-[#F59E0B]/40 bg-[#F59E0B]/10 p-3 text-xs text-[#FDE68A]">
            <div className="mb-1 flex items-center gap-1.5 font-semibold">
              <Info className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              待場域規格書確認假設（不作為確定性硬故障定性）
            </div>
            <ul className="list-disc space-y-0.5 pl-5">
              {site.unverified_assumptions.map((a, i) => (
                <li key={i}>{a}</li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div className="rounded-xl border border-[#475569]/60 bg-[#1B2336] p-4">
          <div className="text-xs text-[#94A3B8]">總決策事件（已持續去重）</div>
          <div className="mt-1 font-mono-data text-2xl font-bold text-[#F8FAFC]">{site.decision_count}</div>
          <div className="mt-1 text-[11px] text-[#94A3B8]">全部通過 Pydantic 安全契約</div>
        </div>
        <div className="rounded-xl border border-[#F59E0B]/40 bg-[#1B2336] p-4">
          <div className="flex items-center gap-1.5 text-xs text-[#F59E0B]">
            <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
            資訊層自動降級
          </div>
          <div className="mt-1 font-mono-data text-2xl font-bold text-[#F8FAFC]">{site.auto_degrade_count}</div>
          <div className="mt-1 text-[11px] text-[#94A3B8]">僅切換融合讀數、不寫入 PLC</div>
        </div>
        <div className="rounded-xl border border-[#EF4444]/40 bg-[#1B2336] p-4">
          <div className="flex items-center gap-1.5 text-xs text-[#EF4444]">
            <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
            安全退回 PLC (Fallback)
          </div>
          <div className="mt-1 font-mono-data text-2xl font-bold text-[#F8FAFC]">{site.fallback_count}</div>
          <div className="mt-1 text-[11px] text-[#94A3B8]">感測硬故障或失去冗餘共識</div>
        </div>
        <div className="rounded-xl border border-[#22C55E]/40 bg-[#1B2336] p-4">
          <div className="flex items-center gap-1.5 text-xs text-[#22C55E]">
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
            本場域人工已審核
          </div>
          <div className="mt-1 font-mono-data text-2xl font-bold text-[#F8FAFC]">
            {site.reviewed_count === 0 ? '尚無回饋' : `${site.reviewed_count} / ${site.decision_count}`}
          </div>
          <div className="mt-1 text-[11px] text-[#94A3B8]">真實落盤至 feedback_log.jsonl</div>
        </div>
      </div>

      {/* Source Mode Distribution (Zero-based Y axis!) */}
      <div className="rounded-xl border border-[#475569]/60 bg-[#1B2336] p-5">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-[#F8FAFC]">感測資料來源模式分布（`source_mode`，Y 軸從 0% 起算）</h3>
          <span className="font-mono-data text-xs text-[#94A3B8]">總計 {totalPoints.toLocaleString()} 通道·小時</span>
        </div>
        <div className="h-44 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={modeData} layout="vertical" margin={{ top: 4, right: 24, left: 10, bottom: 4 }}>
              <CartesianGrid stroke="#334155" strokeDasharray="3 3" opacity={0.4} />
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
                width={190}
                tick={{ fill: '#F8FAFC', fontSize: 12 }}
                stroke="#475569"
              />
              <Tooltip
                contentStyle={{ backgroundColor: '#0F172A', borderColor: '#475569', fontSize: '12px' }}
                formatter={(v, _n, p) => [`${v}% (${p.payload.count.toLocaleString()} 筆)`, '佔比']}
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

      {/* 20-Seed Benchmark Table */}
      <div className="rounded-xl border border-[#475569]/60 bg-[#1B2336] p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-[#F8FAFC]">20-Seed 解耦合成故障評測 vs. 同等前處理 3σ 公平基線</h3>
          {ev && !ev.skipped && (
            <span className="font-mono-data text-xs text-[#94A3B8]">
              校準截止：{ev.calibration_end_timestamp?.slice(0, 10)} ｜ 門檻 z = {ev.production_threshold_z}
            </span>
          )}
        </div>

        {!ev || ev.skipped ? (
          <div className="rounded-lg border border-[#475569] bg-[#0F172A]/70 p-4 text-xs text-[#94A3B8]">
            {ev?.skipped_reason || '尚未執行基準評測。'}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-[#475569] text-[#94A3B8]">
                  <th className="py-2 pr-3">強度</th>
                  <th className="py-2 pr-3">引擎</th>
                  <th className="py-2 pr-3">Event Recall (95% CI)</th>
                  <th className="py-2 pr-3">平均延遲 h (95% CI)</th>
                  <th className="py-2 pr-3">感測故障正確隔離率</th>
                  <th className="py-2">Test 實測未匹配告警 / 週</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#334155]/70 font-mono-data">
                {Object.entries(ev.results || {}).map(([sev, block]) =>
                  [
                    ['production_engine', 'Production Engine', true],
                    ['fair_rolling_3sigma_baseline', 'Fair 3σ Baseline', false],
                  ].map(([k, label, isProd]) => {
                    const m = block[k]
                    return (
                      <tr key={`${sev}-${k}`} className={isProd ? 'bg-[#0F172A]/40 text-[#F8FAFC]' : 'text-[#94A3B8]'}>
                        <td className="py-2 pr-3">{sev}</td>
                        <td className="py-2 pr-3 font-sans font-medium">{label}</td>
                        <td className="py-2 pr-3">
                          <span className={isProd ? 'font-semibold text-[#22C55E]' : ''}>
                            {m.event_recall.mean.toFixed(3)}
                          </span>{' '}
                          [{m.event_recall.ci95_low.toFixed(3)}, {m.event_recall.ci95_high.toFixed(3)}]
                        </td>
                        <td className="py-2 pr-3">
                          {m.mean_detection_delay_h.mean.toFixed(2)} [{m.mean_detection_delay_h.ci95_low.toFixed(2)},{' '}
                          {m.mean_detection_delay_h.ci95_high.toFixed(2)}]
                        </td>
                        <td className="py-2 pr-3">{(m.sensor_fault_isolation_rate.mean * 100).toFixed(1)}%</td>
                        <td className="py-2">{m.realized_fp_per_week.mean.toFixed(2)}</td>
                      </tr>
                    )
                  }),
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
