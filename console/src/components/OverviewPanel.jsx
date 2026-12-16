import React, { useMemo, useState } from 'react'
import {
  AlertTriangle,
  ArrowRight,
  ArrowUpRight,
  CheckCircle2,
  ChevronDown,
  Gauge,
  Info,
  Layers,
  ShieldAlert,
  Wrench,
} from 'lucide-react'

const MODE_META = {
  RAW: {
    label: '正常數據',
    color: '#7CE8F8',
    glow: 'rgba(124, 232, 248, 0.55)',
    textCls: 'text-signal',
    dotCls: 'bg-signal',
  },
  TMR_2OF3_DEGRADED: {
    label: '自動備援運作中',
    color: '#3B9BB8',
    glow: 'rgba(59, 155, 184, 0.45)',
    textCls: 'text-warning-soft',
    dotCls: 'bg-[#3B9BB8]',
  },
  UNTRUSTED_FALLBACK: {
    label: '已隔離／斷線缺值',
    color: '#F87171',
    glow: 'rgba(248, 113, 113, 0.45)',
    textCls: 'text-destructive-text',
    dotCls: 'bg-destructive-text',
  },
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

/** Halora-inspired Semi-Circular Tick Gauge (console4.jpg "Salt purity" style) */
function ReviewProgressGauge({ percent, reviewed, total }) {
  const clamped = Math.max(0, Math.min(100, percent))
  const cx = 100
  const cy = 92
  const r = 64
  const arcLen = Math.PI * r
  const dashOffset = arcLen * (1 - clamped / 100)

  const ticks = useMemo(() => {
    const count = 28
    return Array.from({ length: count + 1 }, (_, i) => {
      const angle = Math.PI + (i / count) * Math.PI
      const isMajor = i % 7 === 0
      const rIn = r + 10
      const rOut = r + (isMajor ? 18 : 14)
      return {
        x1: cx + rIn * Math.cos(angle),
        y1: cy + rIn * Math.sin(angle),
        x2: cx + rOut * Math.cos(angle),
        y2: cy + rOut * Math.sin(angle),
        isMajor,
      }
    })
  }, [])

  return (
    <div className="relative mx-auto flex w-full max-w-[210px] flex-col items-center">
      <svg
        viewBox="0 0 200 112"
        className="w-full overflow-visible"
        role="img"
        aria-label={`人工確認進度 ${clamped}%，已確認 ${reviewed} 筆，共 ${total} 筆`}
      >
        <defs>
          <linearGradient id="haloraGaugeGrad" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#4DD8EC" />
            <stop offset="55%" stopColor="#7CE8F8" />
            <stop offset="100%" stopColor="#B8F3FC" />
          </linearGradient>
          <filter id="haloraGaugeGlow" x="-20%" y="-20%" width="140%" height="140%">
            <feGaussianBlur stdDeviation="3.5" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {/* Outer tick marks */}
        {ticks.map((t, idx) => (
          <line
            key={idx}
            x1={t.x1}
            y1={t.y1}
            x2={t.x2}
            y2={t.y2}
            stroke={t.isMajor ? 'rgba(198,215,224,0.45)' : 'rgba(139,163,178,0.24)'}
            strokeWidth={t.isMajor ? 1.5 : 1}
            strokeLinecap="round"
          />
        ))}

        {/* Track arc */}
        <path
          d={`M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}`}
          fill="none"
          stroke="rgba(255,255,255,0.08)"
          strokeWidth="10"
          strokeLinecap="round"
        />

        {/* Active glowing cyan arc */}
        <path
          d={`M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}`}
          fill="none"
          stroke="url(#haloraGaugeGrad)"
          strokeWidth="10"
          strokeLinecap="round"
          strokeDasharray={arcLen}
          strokeDashoffset={dashOffset}
          filter="url(#haloraGaugeGlow)"
          style={{ transition: 'stroke-dashoffset 650ms cubic-bezier(0.22, 1, 0.36, 1)' }}
        />

        {/* Centered big metric */}
        <text
          x={cx}
          y={cy - 10}
          textAnchor="middle"
          className="font-mono-data fill-foreground text-[28px] font-bold"
        >
          {clamped}%
        </text>
        <text
          x={cx}
          y={cy + 9}
          textAnchor="middle"
          className="font-mono-data fill-muted-foreground text-[10px]"
        >
          {reviewed} / {total} 筆已確認
        </text>
      </svg>
    </div>
  )
}

/** Halora-inspired Concentric Radial Arcs (console5.jpg "Product Mix" style) */
function ConcentricHealthChart({ modeData, totalPoints }) {
  const [hoveredKey, setHoveredKey] = useState(null)
  const cx = 104
  const cy = 104
  const radii = [78, 59, 40]
  // 260-degree open sweep starting at 140deg (bottom-left) clockwise to 40deg
  const sweepRatio = 260 / 360

  return (
    <div className="flex flex-col items-center gap-6 sm:flex-row sm:items-center sm:justify-between">
      <div className="relative flex w-full max-w-[220px] shrink-0 items-center justify-center">
        <svg
          viewBox="0 0 208 208"
          className="w-full overflow-visible"
          role="img"
          aria-label={`感測數據健康比例同心環，共 ${totalPoints.toLocaleString()} 點：${modeData
            .map((m) => `${m.name} ${m.pct}%`)
            .join('、')}`}
        >
          <defs>
            <filter id="arcGlow" x="-30%" y="-30%" width="160%" height="160%">
              <feGaussianBlur stdDeviation="4" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          <g transform={`rotate(140 ${cx} ${cy})`}>
            {modeData.map((item, idx) => {
              const r = radii[idx] || 40
              const circumference = 2 * Math.PI * r
              const trackLen = circumference * sweepRatio
              const valuePct = item.pct > 0 ? Math.max(item.pct, 2.5) : 0
              const valueLen = trackLen * (Math.min(100, valuePct) / 100)
              const isDimmed = hoveredKey && hoveredKey !== item.key
              const isFocused = hoveredKey === item.key

              return (
                <g
                  key={item.key}
                  onMouseEnter={() => setHoveredKey(item.key)}
                  onMouseLeave={() => setHoveredKey(null)}
                  className="cursor-pointer"
                  style={{
                    opacity: isDimmed ? 0.35 : 1,
                    transition: 'opacity 200ms ease',
                  }}
                >
                  {/* Background concentric track */}
                  <circle
                    cx={cx}
                    cy={cy}
                    r={r}
                    fill="none"
                    stroke="rgba(255,255,255,0.065)"
                    strokeWidth="11"
                    strokeLinecap="round"
                    strokeDasharray={`${trackLen} ${circumference}`}
                  />
                  {/* Active glowing arc */}
                  {valueLen > 0 && (
                    <circle
                      cx={cx}
                      cy={cy}
                      r={r}
                      fill="none"
                      stroke={item.color}
                      strokeWidth={isFocused ? 12.5 : 11}
                      strokeLinecap="round"
                      strokeDasharray={`${valueLen} ${circumference}`}
                      filter={idx === 0 || isFocused ? 'url(#arcGlow)' : undefined}
                      style={{
                        transition:
                          'stroke-dasharray 650ms cubic-bezier(0.22, 1, 0.36, 1), stroke-width 180ms ease',
                      }}
                    />
                  )}
                </g>
              )
            })}
          </g>

          {/* Center total */}
          <text
            x={cx}
            y={cy - 2}
            textAnchor="middle"
            className="font-mono-data fill-foreground text-[20px] font-bold"
          >
            {totalPoints >= 10000
              ? `${(totalPoints / 1000).toFixed(1)}k`
              : totalPoints.toLocaleString()}
          </text>
          <text
            x={cx}
            y={cy + 15}
            textAnchor="middle"
            className="fill-muted-foreground text-[10px] tracking-wider"
          >
            時序點位
          </text>
        </svg>
      </div>

      {/* Right-hand Halora Product Mix Legend */}
      <div className="w-full flex-1 space-y-3.5">
        {modeData.map((item) => {
          const isFocused = hoveredKey === item.key
          return (
            <div
              key={item.key}
              onMouseEnter={() => setHoveredKey(item.key)}
              onMouseLeave={() => setHoveredKey(null)}
              className={`rounded-2xl border px-3.5 py-2.5 transition-all duration-200 ${isFocused
                ? 'border-signal/35 bg-white/[0.06]'
                : 'border-white/[0.05] bg-white/[0.02] hover:border-white/10'
                }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-2 text-xs font-medium text-foreground-secondary">
                  <span
                    className={`size-2.5 shrink-0 rounded-full ${item.dotCls}`}
                    style={{ boxShadow: `0 0 10px ${item.glow}` }}
                    aria-hidden="true"
                  />
                  {item.name}
                </span>
                <span className="font-mono-data text-xs text-muted-foreground">
                  {item.count.toLocaleString()} 點
                </span>
              </div>
              <div className="mt-1 flex items-baseline gap-2 pl-4.5">
                <span className="font-mono-data text-2xl font-bold tracking-tight text-foreground">
                  {item.pct}%
                </span>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

export default function OverviewPanel({ site, sites = [], onSelectSite, onGoEvents }) {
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
      count: modeCounts[key] || 0,
      color: meta.color,
      glow: meta.glow,
      textCls: meta.textCls,
      dotCls: meta.dotCls,
    }
  })

  const fallbackPct = modeData.find((m) => m.key === 'UNTRUSTED_FALLBACK')?.pct || 0
  const ev = site.eval_summary
  const pendingCount = Math.max(0, (site.decision_count || 0) - (site.reviewed_count || 0))
  const hitlCount = site.hitl_count ?? 0
  const reviewPct =
    site.decision_count > 0
      ? Math.round(((site.reviewed_count || 0) / site.decision_count) * 100)
      : 100

  // 4-segment progress blocks (Halora "Steps 3/4" visual)
  const filledSegments = Math.round((reviewPct / 100) * 4)

  const actionKpis = [
    {
      key: 'FALLBACK_SAFE',
      title: '需立即派修',
      value: site.fallback_count || 0,
      sub: '已隔離不可信通道',
      pill: (site.fallback_count || 0) > 0 ? '高優先' : 'All clear',
      pillCls:
        (site.fallback_count || 0) > 0
          ? 'border-destructive/35 bg-destructive/15 text-destructive-soft'
          : 'border-accent/30 bg-accent/10 text-accent',
      accentText: 'text-destructive-text',
      icon: ShieldAlert,
    },
    {
      key: 'HITL_CONFIRM',
      title: '請確認現場',
      value: hitlCount,
      sub: '待人工確認真偽',
      pill: hitlCount > 0 ? '待複核' : 'All clear',
      pillCls:
        hitlCount > 0
          ? 'border-signal/35 bg-signal/15 text-signal-soft'
          : 'border-accent/30 bg-accent/10 text-accent',
      accentText: 'text-signal',
      icon: Wrench,
    },
    {
      key: 'INFO_AUTO_DEGRADE',
      title: '排程保養',
      value: site.auto_degrade_count || 0,
      sub: '已自動切至備援探頭',
      pill: (site.auto_degrade_count || 0) > 0 ? '備援中' : '正常',
      pillCls:
        (site.auto_degrade_count || 0) > 0
          ? 'border-warning/35 bg-warning/15 text-warning-soft'
          : 'border-white/10 bg-white/[0.05] text-muted-foreground',
      accentText: 'text-warning-soft',
      icon: AlertTriangle,
    },
  ]

  return (
    <div className="space-y-5">
      {/* Site Summary Header */}
      <section className="glass-panel rounded-3xl p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-xl font-semibold tracking-tight text-foreground sm:text-2xl">
                {site.display_name}
              </h2>
              <span className="inline-flex items-center gap-1 rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-0.5 font-mono-data text-xs text-foreground-secondary">
                異常總計 {site.decision_count}
              </span>
            </div>
            <p className="mt-1.5 max-w-prose text-sm leading-relaxed text-foreground-secondary">
              {describeMethod(site)}
            </p>
            {site.ingestion_audit && (
              <p className="mt-2 text-xs text-muted-foreground">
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
            onClick={() => onGoEvents?.('ALL')}
            className="cyan-glow-pill inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-full px-5 py-2.5 text-sm font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal focus-visible:ring-offset-2 focus-visible:ring-offset-canvas"
          >
            處理異常事件（{pendingCount} 筆待確認）
            <ArrowRight className="size-4" aria-hidden="true" />
          </button>
        </div>

        {/* Halora Segmented Progress Strip (console1.jpg "Steps 3/4" style) */}
        <div className="mt-5 rounded-2xl border border-white/[0.06] bg-canvas/45 px-4 py-3">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="inline-flex items-center gap-1.5 font-medium text-foreground-secondary">
              <CheckCircle2 className="size-3.5 text-signal" aria-hidden="true" />
              場域人工複核進度（{site.reviewed_count || 0} / {site.decision_count || 0} 筆）
            </span>
            <span className="font-mono-data font-semibold text-signal-soft">{reviewPct}%</span>
          </div>
          <div className="grid grid-cols-4 gap-2" aria-hidden="true">
            {[0, 1, 2, 3].map((seg) => {
              const active = seg < filledSegments
              return (
                <div
                  key={seg}
                  className={`h-2 rounded-full transition-all duration-500 ${active
                    ? 'bg-gradient-to-r from-signal-strong to-signal shadow-[0_0_12px_-1px_rgba(124,232,248,0.65)]'
                    : 'bg-white/[0.08]'
                    }`}
                />
              )
            })}
          </div>
        </div>
      </section>

      {/* Main 2-Column Halora Bento Grid */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        {/* Left Bento: Site Overview 2x2 Action & Gauge Cards (console4.jpg style) */}
        <section
          aria-label="場域關鍵指標"
          className="glass-panel flex flex-col rounded-3xl p-5 xl:col-span-7"
        >
          <div className="mb-4 flex items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-semibold tracking-tight text-foreground">場域即時概覽</h3>
              <p className="text-xs text-muted-foreground">點選任一異常類別卡片，可直接篩選檢視事件</p>
            </div>
            <button
              type="button"
              onClick={() => onGoEvents?.('ALL')}
              aria-label="前往異常事件清單"
              title="前往異常事件清單"
              className="inline-flex size-9 cursor-pointer items-center justify-center rounded-xl border border-white/10 bg-white/[0.04] text-foreground-secondary transition-colors hover:border-signal/40 hover:bg-signal/15 hover:text-signal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
            >
              <ArrowUpRight className="size-4" aria-hidden="true" />
            </button>
          </div>

          <div className="grid flex-1 grid-cols-1 gap-4 sm:auto-rows-fr sm:grid-cols-2">
            {actionKpis.map((card) => {
              const Icon = card.icon
              return (
                <button
                  key={card.key}
                  type="button"
                  onClick={() => onGoEvents?.(card.key)}
                  className="glass-subcard glass-interactive dot-matrix-bg group flex h-full min-h-[164px] cursor-pointer flex-col justify-between rounded-2xl p-5 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-medium text-foreground-secondary">{card.title}</span>
                    <Icon
                      className={`size-4 opacity-80 transition-transform duration-200 group-hover:scale-110 ${card.accentText}`}
                      aria-hidden="true"
                    />
                  </div>

                  <div className="my-3 flex items-baseline justify-between gap-2">
                    <div className="flex items-baseline gap-1.5">
                      <span className="font-mono-data text-4xl font-bold tracking-tight text-foreground">
                        {card.value}
                      </span>
                      <span className="text-xs text-muted-foreground">件</span>
                    </div>
                    <span
                      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${card.pillCls}`}
                    >
                      {card.pill}
                    </span>
                  </div>

                  <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
                    <span>{card.sub}</span>
                    <ArrowRight
                      className="size-3.5 text-signal opacity-0 transition-all duration-200 group-hover:translate-x-0.5 group-hover:opacity-100"
                      aria-hidden="true"
                    />
                  </div>
                </button>
              )
            })}

            {/* 4th Quadrant: Halora Semi-Circular Gauge */}
            <div className="glass-subcard flex h-full min-h-[164px] flex-col justify-between rounded-2xl p-5">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-foreground-secondary">人工確認完成度</span>
                <Gauge className="size-4 text-signal opacity-80" aria-hidden="true" />
              </div>
              <div className="flex flex-1 items-center justify-center pt-2">
                <ReviewProgressGauge
                  percent={reviewPct}
                  reviewed={site.reviewed_count || 0}
                  total={site.decision_count || 0}
                />
              </div>
            </div>
          </div>
        </section>

        {/* Right Bento: Concentric Radial Health Breakdown (console5.jpg Product Mix style) */}
        <section className="glass-panel flex flex-col justify-between rounded-3xl p-5 xl:col-span-5">
          <div>
            <div className="mb-4 flex items-start justify-between gap-2">
              <div>
                <h3 className="text-base font-semibold tracking-tight text-foreground">
                  整體感測數據健康比例
                </h3>
                <p className="mt-0.5 text-xs text-muted-foreground">
                  小時 × 感測通道時序點位分佈（含斷線缺值時段）
                </p>
              </div>
              <Layers className="size-4 shrink-0 text-signal opacity-80" aria-hidden="true" />
            </div>

            {fallbackPct >= 50 && (
              <p className="mb-4 rounded-2xl border border-warning/35 bg-warning/10 px-3.5 py-2.5 text-xs leading-relaxed text-warning-soft">
                此場域「已隔離／斷線缺值」比例偏高（{fallbackPct}%），主要包含主機離線或未回傳資料之時段，並非全數為感測器硬體損壞。
              </p>
            )}

            <ConcentricHealthChart modeData={modeData} totalPoints={totalPoints} />
          </div>

          {site.unverified_assumptions?.length > 0 && (
            <div className="mt-5 rounded-2xl border border-white/[0.08] bg-canvas/50 p-3.5 text-xs text-foreground-secondary">
              <div className="mb-1.5 flex items-center gap-1.5 font-medium text-warning-soft">
                <Info className="size-3.5 shrink-0" aria-hidden="true" />
                場域判讀注意事項
              </div>
              <ul className="list-disc space-y-1 pl-4 leading-relaxed text-muted-foreground">
                {site.unverified_assumptions.map((a, i) => (
                  <li key={i}>{a}</li>
                ))}
              </ul>
            </div>
          )}
        </section>
      </div>

      {/* Collapsible System Accuracy Verification Table */}
      <section className="glass-panel overflow-hidden rounded-3xl">
        <button
          type="button"
          aria-expanded={showBench}
          aria-controls="benchmark-panel"
          onClick={() => setShowBench((v) => !v)}
          className="flex min-h-12 w-full cursor-pointer items-center justify-between px-5 py-3.5 text-left text-sm font-semibold text-foreground transition-colors hover:bg-white/[0.03] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-signal"
        >
          <span>系統壓力測試結果（與傳統門檻方法對照）</span>
          <span className="inline-flex size-8 items-center justify-center rounded-xl border border-white/10 bg-white/[0.04] text-muted-foreground transition-transform duration-200">
            <ChevronDown
              className={`size-4 transition-transform duration-200 ${showBench ? 'rotate-180 text-signal' : ''}`}
              aria-hidden="true"
            />
          </span>
        </button>

        {showBench && (
          <div
            id="benchmark-panel"
            className="animate-panel-enter space-y-3 border-t border-white/[0.07] p-5"
          >
            {!ev || ev.skipped ? (
              <p className="text-sm text-muted-foreground">
                此場域有效連續觀測天數不足，系統已自動採用保守門檻運作，不進行模擬壓力測試對照。
              </p>
            ) : (
              <>
                <p className="rounded-2xl border border-white/[0.07] bg-canvas/55 px-4 py-3 text-xs leading-relaxed text-muted-foreground">
                  <strong className="text-foreground-secondary">判讀說明：</strong>
                  傳統統計門檻不具備「感測故障 vs 製程異常」分流能力（標註「不支援」）；本系統的每週告警已拆分為
                  <strong className="text-foreground-secondary"> Stage B 殘差誤報（與傳統門檻同口徑比較）</strong>
                  與 Stage A 探頭隔離／備援切換等維運通知。
                </p>
                {ev.production_threshold_saturated && (
                  <p className="rounded-2xl border border-warning/40 bg-warning/10 px-4 py-2.5 text-xs leading-relaxed text-warning-soft">
                    <strong className="font-semibold">校準門檻飽和提示：</strong>
                    此場域校準期原生波動劇烈，Stage B 殘差門檻已達上限（{ev.production_threshold_z}σ）仍高於每週告警預算，目前主要仰賴 Stage A 硬故障與冗餘／物理檢核提供保護。
                  </p>
                )}
                <div className="overflow-x-auto">
                  <table className="w-full border-collapse text-left text-xs sm:text-sm">
                    <thead>
                      <tr className="border-b border-white/10 text-muted-foreground">
                        <th scope="col" className="py-2.5 pr-3 font-medium">模擬異常強度</th>
                        <th scope="col" className="py-2.5 pr-3 font-medium">方法</th>
                        <th scope="col" className="py-2.5 pr-3 font-medium">異常抓出率（95% 區間）</th>
                        <th scope="col" className="py-2.5 pr-3 font-medium">平均發現時間</th>
                        <th scope="col" className="py-2.5 pr-3 font-medium">感測故障隔離率</th>
                        <th scope="col" className="py-2.5 pr-3 font-medium">製程事件保留率</th>
                        <th scope="col" className="py-2.5 font-medium">每週背景告警（Stage B／Stage A）</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-white/[0.06] font-mono-data">
                      {Object.entries(ev.results || {}).map(([sev, block]) =>
                        [
                          ['production_engine', '本系統', true],
                          ['fair_rolling_3sigma_baseline', '傳統統計門檻', false],
                        ].map(([k, label, isProd]) => {
                          const m = block[k]
                          const attrSupported = m.attribution_supported !== false
                          const recMean = m.event_recall?.mean
                          const delayMean = m.mean_detection_delay_h?.mean
                          const isoMean = m.sensor_fault_isolation_rate?.mean
                          const presMean = m.process_event_preservation_rate?.mean
                          const stageBMean = m.stage_b_fp_per_week?.mean ?? m.realized_fp_per_week?.mean
                          const stageAMean = m.stage_a_alerts_per_week?.mean
                          return (
                            <tr
                              key={`${sev}-${k}`}
                              className={
                                isProd ? 'bg-signal/[0.04] text-foreground' : 'text-muted-foreground'
                              }
                            >
                              <td className="py-2.5 pr-3 font-sans">{SEV_LABEL[sev] || sev}</td>
                              <td className="py-2.5 pr-3 font-sans font-medium">{label}</td>
                              <td className="py-2.5 pr-3">
                                {recMean != null ? (
                                  <>
                                    <span className={isProd ? 'font-semibold text-signal' : ''}>
                                      {(recMean * 100).toFixed(1)}%
                                    </span>{' '}
                                    ({(m.event_recall.ci95_low * 100).toFixed(0)}%~
                                    {(m.event_recall.ci95_high * 100).toFixed(0)}%)
                                  </>
                                ) : (
                                  '—'
                                )}
                              </td>
                              <td className="py-2.5 pr-3">
                                {delayMean != null ? `${delayMean.toFixed(1)} 小時` : '—'}
                              </td>
                              <td className="py-2.5 pr-3">
                                {!attrSupported ? (
                                  <span className="font-sans text-muted-foreground">不支援</span>
                                ) : isoMean != null ? (
                                  <span className={isProd ? 'font-semibold text-foreground' : ''}>
                                    {(isoMean * 100).toFixed(1)}%
                                  </span>
                                ) : (
                                  '—'
                                )}
                              </td>
                              <td className="py-2.5 pr-3">
                                {!attrSupported ? (
                                  <span className="font-sans text-muted-foreground">不支援</span>
                                ) : presMean != null ? (
                                  <span className={isProd ? 'font-semibold text-accent' : ''}>
                                    {(presMean * 100).toFixed(1)}%
                                  </span>
                                ) : (
                                  '—'
                                )}
                              </td>
                              <td className="py-2.5">
                                <div>
                                  {stageBMean != null ? `${stageBMean.toFixed(1)} 次/週` : '—'}
                                </div>
                                {isProd && stageAMean != null && (
                                  <div className="font-sans text-[11px] text-muted-foreground">
                                    含 Stage A 維運 {stageAMean.toFixed(1)} 次/週
                                  </div>
                                )}
                              </td>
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
