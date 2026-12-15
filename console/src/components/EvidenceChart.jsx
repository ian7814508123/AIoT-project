import React, { useMemo } from 'react'
import {
  Area,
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
import { formatDeviceName, isGroupDevice } from '../utils/eventNarrative.js'

const SERIES_COLORS = ['#7CE8F8', '#A78BFA', '#34D399', '#FBBF24']
const SERIES_DASH = [undefined, '8 4', '2 3', '10 4 2 4']

function shortTs(iso) {
  if (!iso) return ''
  return iso.slice(5, 16).replace('T', ' ')
}

export default function EvidenceChart({ traceRows, decision }) {
  const {
    chartData,
    channels,
    primaryCh,
    groupMode,
    rightAxisChannels,
    triggerVal,
    baselineVal,
  } = useMemo(() => {
    const chSet = new Set()
    const byTs = new Map()
    for (const r of traceRows || []) {
      chSet.add(r.channel)
      if (!byTs.has(r.timestamp)) {
        byTs.set(r.timestamp, { timestamp: r.timestamp, label: shortTs(r.timestamp) })
      }
      const entry = byTs.get(r.timestamp)
      entry[r.channel] = r.raw_value
      if (r.channel === decision.device) {
        entry.__baseline = r.baseline
      }
    }

    const chList = Array.from(chSet)
    const isGroup = isGroupDevice(decision.device) || !chList.includes(decision.device)
    const primary = isGroup ? null : decision.device
    const data = Array.from(byTs.values()).sort((a, b) => a.timestamp.localeCompare(b.timestamp))
    const trigRow = data.find((d) => d.timestamp === decision.timestamp)

    // Detect if secondary channels have a vastly different numeric scale than primaryCh (e.g. DO vs DO%)
    const rightSet = new Set()
    if (!isGroup && primary && chList.length > 1) {
      const maxAbs = (key) => {
        let m = 0
        for (const row of data) {
          const v = Math.abs(Number(row[key]))
          if (Number.isFinite(v) && v > m) m = v
        }
        return m
      }
      const pMax = Math.max(maxAbs(primary), 1e-6)
      for (const ch of chList) {
        if (ch === primary) continue
        const cMax = maxAbs(ch)
        if (cMax > 0 && (cMax / pMax >= 3 || pMax / cMax >= 3)) {
          rightSet.add(ch)
        }
      }
    }

    return {
      chartData: data,
      channels: chList,
      primaryCh: primary,
      groupMode: isGroup,
      rightAxisChannels: rightSet,
      triggerVal: trigRow && primary ? trigRow[primary] : null,
      baselineVal: !isGroup && trigRow ? trigRow.__baseline : null,
    }
  }, [traceRows, decision])

  if (!chartData.length) {
    return (
      <div className="rounded-2xl border border-white/[0.07] bg-canvas/60 p-6 text-center text-sm text-muted-foreground">
        這段時間沒有可顯示的趨勢數據。
      </div>
    )
  }

  const hasRightAxis = rightAxisChannels.size > 0
  const triggerText =
    triggerVal !== null && triggerVal !== undefined ? Number(triggerVal).toFixed(2) : null
  const baselineText =
    baselineVal !== null && baselineVal !== undefined ? Number(baselineVal).toFixed(2) : null

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
        <span>
          觀察區間：
          <span className="font-mono-data text-foreground-secondary">
            {shortTs(decision.evidence_snapshot.window_start)}
          </span>
          {' 至 '}
          <span className="font-mono-data text-foreground-secondary">
            {shortTs(decision.timestamp)}
          </span>
        </span>

        <div className="flex flex-wrap items-center gap-3">
          {groupMode ? (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-destructive/30 bg-destructive/10 px-2.5 py-0.5 text-foreground-secondary">
              <span className="inline-block h-2.5 w-0.5 bg-destructive" aria-hidden="true" />
              多探頭群組同時異常（紅線為異常時間點）
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-canvas/60 px-3 py-0.5 text-foreground-secondary">
              <span
                className="inline-block size-2 rounded-full bg-destructive shadow-[0_0_8px_rgba(239,68,68,0.85)]"
                aria-hidden="true"
              />
              異常點讀數：
              <strong className="font-mono-data text-destructive-soft">{triggerText ?? '—'}</strong>
              {baselineText && (
                <span className="font-mono-data text-muted-foreground">
                  （參考值 {baselineText}）
                </span>
              )}
            </span>
          )}
        </div>
      </div>

      {hasRightAxis && (
        <p className="text-xs text-muted-foreground">
          已自動啟用雙 Y 軸：主測項「{primaryCh}」對照左側刻度，輔助對照通道對照右側刻度，避免不同單位壓縮曲線。
        </p>
      )}

      <div
        role="img"
        aria-label={`${formatDeviceName(decision.device)} 從 ${shortTs(decision.evidence_snapshot.window_start)} 至 ${shortTs(decision.timestamp)} 的感測走勢圖${triggerText ? `，異常點讀數為 ${triggerText}` : ''}${baselineText ? `，參考值為 ${baselineText}` : ''}`}
        className="dot-matrix-bg h-68 w-full rounded-2xl border border-white/[0.08] bg-canvas/75 p-3"
      >
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart
            data={chartData}
            margin={{ top: 18, right: hasRightAxis ? 12 : 20, left: 4, bottom: 4 }}
          >
            <defs>
              <linearGradient id="haloraPrimaryArea" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#7CE8F8" stopOpacity={0.28} />
                <stop offset="85%" stopColor="#7CE8F8" stopOpacity={0.02} />
                <stop offset="100%" stopColor="#7CE8F8" stopOpacity={0} />
              </linearGradient>
            </defs>

            <CartesianGrid stroke="rgba(139, 163, 178, 0.16)" strokeDasharray="3 4" />
            <XAxis
              dataKey="label"
              tick={{ fill: '#8BA3B2', fontSize: 11, fontFamily: 'Fira Code' }}
              minTickGap={28}
              stroke="rgba(139, 163, 178, 0.25)"
            />
            <YAxis
              yAxisId="left"
              tick={{ fill: '#8BA3B2', fontSize: 11, fontFamily: 'Fira Code' }}
              stroke="rgba(139, 163, 178, 0.25)"
              width={56}
            />
            {hasRightAxis && (
              <YAxis
                yAxisId="right"
                orientation="right"
                tick={{ fill: '#A78BFA', fontSize: 11, fontFamily: 'Fira Code' }}
                stroke="rgba(139, 163, 178, 0.25)"
                width={52}
              />
            )}
            <Tooltip
              contentStyle={{
                backgroundColor: 'rgba(13, 23, 29, 0.94)',
                borderColor: 'rgba(124, 232, 248, 0.28)',
                borderRadius: '14px',
                fontSize: '12px',
                fontFamily: 'Fira Code',
                color: '#F1F7FA',
                boxShadow: '0 12px 28px -8px rgba(0, 0, 0, 0.65)',
              }}
              labelStyle={{ color: '#B8F3FC', marginBottom: '4px' }}
            />
            <Legend wrapperStyle={{ fontSize: '12px', paddingTop: '6px' }} />

            {!groupMode && (
              <Line
                yAxisId="left"
                type="monotone"
                dataKey="__baseline"
                name="過去一週同時段參考值"
                stroke="#8BA3B2"
                strokeWidth={1.5}
                strokeDasharray="5 4"
                dot={false}
                isAnimationActive={false}
              />
            )}

            {channels.map((ch, idx) => {
              const isPrimary = !groupMode && ch === primaryCh
              const onRight = rightAxisChannels.has(ch)
              let legendName = ch
              if (hasRightAxis) {
                legendName = onRight ? `${ch}（右軸）` : `${ch}（左軸）`
              } else if (isPrimary && channels.length > 1) {
                legendName = `${ch}（主測項）`
              }
              const strokeColor = SERIES_COLORS[idx % SERIES_COLORS.length]

              if (isPrimary) {
                return (
                  <Area
                    key={ch}
                    yAxisId={onRight ? 'right' : 'left'}
                    type="monotone"
                    dataKey={ch}
                    name={legendName}
                    stroke={strokeColor}
                    strokeWidth={2.5}
                    fill="url(#haloraPrimaryArea)"
                    dot={false}
                    activeDot={{ r: 5, fill: '#7CE8F8', stroke: '#07161C', strokeWidth: 2 }}
                    isAnimationActive={false}
                  />
                )
              }

              return (
                <Line
                  key={ch}
                  yAxisId={onRight ? 'right' : 'left'}
                  type="monotone"
                  dataKey={ch}
                  name={legendName}
                  stroke={strokeColor}
                  strokeDasharray={
                    SERIES_DASH[groupMode ? idx % SERIES_DASH.length : (idx % (SERIES_DASH.length - 1)) + 1]
                  }
                  strokeWidth={1.8}
                  dot={false}
                  isAnimationActive={false}
                />
              )
            })}

            <ReferenceLine
              yAxisId="left"
              x={shortTs(decision.timestamp)}
              stroke="#EF4444"
              strokeDasharray="3 3"
              strokeWidth={1.5}
              label={{
                value: '異常點',
                position: 'top',
                fill: '#FCA5A5',
                fontSize: 11,
              }}
            />

            {/* Halora dual-ring glowing anomaly target node */}
            {!groupMode && triggerVal !== null && triggerVal !== undefined && (
              <>
                <ReferenceDot
                  yAxisId="left"
                  x={shortTs(decision.timestamp)}
                  y={triggerVal}
                  r={11}
                  fill="rgba(239, 68, 68, 0.2)"
                  stroke="rgba(252, 165, 165, 0.55)"
                  strokeWidth={1.25}
                />
                <ReferenceDot
                  yAxisId="left"
                  x={shortTs(decision.timestamp)}
                  y={triggerVal}
                  r={5}
                  fill="#EF4444"
                  stroke="#F1F7FA"
                  strokeWidth={1.75}
                />
              </>
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}
