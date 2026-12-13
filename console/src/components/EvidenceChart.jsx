import React, { useMemo } from 'react'
import {
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

const SERIES_COLORS = ['#38BDF8', '#A78BFA', '#22C55E', '#F59E0B']

function shortTs(iso) {
  if (!iso) return ''
  return iso.slice(5, 16).replace('T', ' ')
}

export default function EvidenceChart({ traceRows, decision }) {
  const { chartData, channels, primaryCh, triggerVal } = useMemo(() => {
    const chSet = new Set()
    const byTs = new Map()
    for (const r of traceRows || []) {
      chSet.add(r.channel)
      if (!byTs.has(r.timestamp)) {
        byTs.set(r.timestamp, { timestamp: r.timestamp, label: shortTs(r.timestamp) })
      }
      const entry = byTs.get(r.timestamp)
      entry[r.channel] = r.raw_value
      if (r.channel === decision.device || chSet.size === 1) {
        entry.__baseline = r.baseline
      }
    }
    const chList = Array.from(chSet)
    const primary = chList.includes(decision.device) ? decision.device : chList[0]
    const data = Array.from(byTs.values()).sort((a, b) => a.timestamp.localeCompare(b.timestamp))
    const trigRow = data.find((d) => d.timestamp === decision.timestamp)
    return {
      chartData: data,
      channels: chList,
      primaryCh: primary,
      triggerVal: trigRow && primary ? trigRow[primary] : null,
    }
  }, [traceRows, decision])

  if (!chartData.length) {
    return (
      <div className="rounded-lg border border-[#334155] bg-[#0F172A]/60 p-6 text-center text-sm text-[#94A3B8]">
        這段時間沒有可顯示的趨勢數據。
      </div>
    )
  }

  return (
    <div className="space-y-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#94A3B8]">
        <span>
          觀察區間：
          <span className="font-mono-data text-[#E2E8F0]">{shortTs(decision.evidence_snapshot.window_start)}</span>
          {' 至 '}
          <span className="font-mono-data text-[#E2E8F0]">{shortTs(decision.timestamp)}</span>
        </span>
        <span className="inline-flex items-center gap-1.5 text-[#CBD5E1]">
          <span className="inline-block h-2.5 w-2.5 rounded-full bg-[#EF4444]" aria-hidden="true" />
          紅點為異常發生時間點
        </span>
      </div>

      <div className="h-64 w-full rounded-lg border border-[#334155] bg-[#0F172A]/80 p-3">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={chartData} margin={{ top: 10, right: 16, left: 4, bottom: 4 }}>
            <CartesianGrid stroke="#334155" strokeDasharray="3 3" opacity={0.4} />
            <XAxis
              dataKey="label"
              tick={{ fill: '#94A3B8', fontSize: 11, fontFamily: 'Fira Code' }}
              minTickGap={28}
              stroke="#475569"
            />
            <YAxis
              tick={{ fill: '#94A3B8', fontSize: 11, fontFamily: 'Fira Code' }}
              stroke="#475569"
              width={52}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: '#1B2336',
                borderColor: '#475569',
                borderRadius: '8px',
                fontSize: '12px',
                fontFamily: 'Fira Code',
              }}
              labelStyle={{ color: '#F8FAFC', marginBottom: '4px' }}
            />
            <Legend wrapperStyle={{ fontSize: '12px' }} />

            <Line
              type="monotone"
              dataKey="__baseline"
              name="過去一週同時段參考值"
              stroke="#94A3B8"
              strokeWidth={1.5}
              strokeDasharray="5 4"
              dot={false}
              isAnimationActive={false}
            />

            {channels.map((ch, idx) => (
              <Line
                key={ch}
                type="monotone"
                dataKey={ch}
                name={ch}
                stroke={SERIES_COLORS[idx % SERIES_COLORS.length]}
                strokeWidth={ch === primaryCh ? 2.2 : 1.5}
                dot={false}
                isAnimationActive={false}
              />
            ))}

            <ReferenceLine
              x={shortTs(decision.timestamp)}
              stroke="#EF4444"
              strokeDasharray="3 3"
              strokeWidth={1.5}
            />
            {triggerVal !== null && triggerVal !== undefined && (
              <ReferenceDot
                x={shortTs(decision.timestamp)}
                y={triggerVal}
                r={5.5}
                fill="#EF4444"
                stroke="#F8FAFC"
                strokeWidth={1.5}
              />
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}
