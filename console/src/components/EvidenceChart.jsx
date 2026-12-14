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
import { formatDeviceName, isGroupDevice } from '../utils/eventNarrative.js'

const SERIES_COLORS = ['#38BDF8', '#A78BFA', '#22C55E', '#F59E0B']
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
      <div className="rounded-lg border border-border-subtle bg-canvas/60 p-6 text-center text-sm text-muted-foreground">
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
            <span className="inline-flex items-center gap-1.5 text-foreground-secondary">
              <span className="inline-block h-2.5 w-0.5 bg-destructive" aria-hidden="true" />
              多探頭群組同時異常（紅線為異常時間點）
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 text-foreground-secondary">
              <span className="inline-block size-2.5 rounded-full bg-destructive" aria-hidden="true" />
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
        className="h-64 w-full rounded-lg border border-border-subtle bg-canvas/80 p-3"
      >
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart
            data={chartData}
            margin={{ top: 18, right: hasRightAxis ? 12 : 20, left: 4, bottom: 4 }}
          >
            <CartesianGrid stroke="#334155" strokeDasharray="3 3" opacity={0.4} />
            <XAxis
              dataKey="label"
              tick={{ fill: '#94A3B8', fontSize: 11, fontFamily: 'Fira Code' }}
              minTickGap={28}
              stroke="#475569"
            />
            <YAxis
              yAxisId="left"
              tick={{ fill: '#94A3B8', fontSize: 11, fontFamily: 'Fira Code' }}
              stroke="#475569"
              width={56}
            />
            {hasRightAxis && (
              <YAxis
                yAxisId="right"
                orientation="right"
                tick={{ fill: '#A78BFA', fontSize: 11, fontFamily: 'Fira Code' }}
                stroke="#475569"
                width={52}
              />
            )}
            <Tooltip
              contentStyle={{
                backgroundColor: '#1B2336',
                borderColor: '#475569',
                borderRadius: '8px',
                fontSize: '12px',
                fontFamily: 'Fira Code',
                color: '#F8FAFC',
              }}
              labelStyle={{ color: '#F8FAFC', marginBottom: '4px' }}
            />
            <Legend wrapperStyle={{ fontSize: '12px' }} />

            {!groupMode && (
              <Line
                yAxisId="left"
                type="monotone"
                dataKey="__baseline"
                name="過去一週同時段參考值"
                stroke="#94A3B8"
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
              return (
                <Line
                  key={ch}
                  yAxisId={onRight ? 'right' : 'left'}
                  type="monotone"
                  dataKey={ch}
                  name={legendName}
                  stroke={SERIES_COLORS[idx % SERIES_COLORS.length]}
                  strokeDasharray={
                    isPrimary ? undefined : SERIES_DASH[groupMode ? idx % SERIES_DASH.length : (idx % (SERIES_DASH.length - 1)) + 1]
                  }
                  strokeWidth={isPrimary ? 2.4 : 1.8}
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
            {!groupMode && triggerVal !== null && triggerVal !== undefined && (
              <ReferenceDot
                yAxisId="left"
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
