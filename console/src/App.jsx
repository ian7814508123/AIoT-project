import React, { useEffect, useState } from 'react'
import { Activity, Download, LayoutDashboard, ListChecks, Lock, Radio } from 'lucide-react'
import EventInspector from './components/EventInspector.jsx'
import OverviewPanel from './components/OverviewPanel.jsx'

export default function App() {
  const [sites, setSites] = useState([])
  const [totalReviewed, setTotalReviewed] = useState(0)
  const [disclaimer, setDisclaimer] = useState('僅偵測相對歷史基線偏離，不保證絕對精度')
  const [selectedSiteId, setSelectedSiteId] = useState(null)
  const [activeTab, setActiveTab] = useState('overview')
  const [decisions, setDecisions] = useState([])
  const [error, setError] = useState(null)

  useEffect(() => {
    fetch('./api/sites')
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        return r.json()
      })
      .then((data) => {
        setSites(data.sites || [])
        setTotalReviewed(data.total_reviewed || 0)
        if (data.precision_disclaimer) setDisclaimer(data.precision_disclaimer)
        if (data.sites?.length) setSelectedSiteId(data.sites[0].site_id)
      })
      .catch((err) => setError(`無法連線至本機 API（請確認已執行 python -m aiot_engine serve）：${err.message}`))
  }, [])

  useEffect(() => {
    if (!selectedSiteId) return
    fetch(`./api/sites/${selectedSiteId}/decisions`)
      .then((r) => r.json())
      .then((data) => setDecisions(data.decisions || []))
      .catch(() => setDecisions([]))
  }, [selectedSiteId])

  const selectedSite = sites.find((s) => s.site_id === selectedSiteId) || null

  function handleFeedbackSaved(decisionId, savedRecord, newTotal) {
    setTotalReviewed(newTotal)
    setDecisions((prev) =>
      prev.map((d) => (d.decision_id === decisionId ? { ...d, feedback: savedRecord } : d)),
    )
    setSites((prev) =>
      prev.map((s) => {
        if (s.site_id !== selectedSiteId) return s
        const hadFb = decisions.find((d) => d.decision_id === decisionId)?.feedback
        return { ...s, reviewed_count: hadFb ? s.reviewed_count : s.reviewed_count + 1 }
      }),
    )
  }

  return (
    <div className="min-h-screen bg-[#0F172A] text-[#F8FAFC]">
      {/* Top Operations Bar */}
      <header className="sticky top-0 z-20 border-b border-[#334155] bg-[#0F172A]/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1600px] flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-3">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#1E293B] border border-[#475569]">
              <Activity className="h-4 w-4 text-[#22C55E]" aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-sm font-bold tracking-tight text-[#F8FAFC]">JNC AIoT Ops Console</h1>
              <p className="text-[11px] text-[#94A3B8]">{disclaimer}</p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="inline-flex items-center gap-1.5 rounded-md border border-[#475569] bg-[#1B2336] px-2.5 py-1 text-[#94A3B8]">
              <Radio className="h-3.5 w-3.5 text-[#38BDF8]" aria-hidden="true" />
              歷史離線因果回放
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-md border border-[#EF4444]/40 bg-[#EF4444]/10 px-2.5 py-1 font-mono-data text-[#FCA5A5]">
              <Lock className="h-3.5 w-3.5" aria-hidden="true" />
              PLC 寫入：DISABLED
            </span>
            <span className="rounded-md border border-[#22C55E]/40 bg-[#22C55E]/10 px-2.5 py-1 font-mono-data text-[#86EFAC]">
              HITL 已審核：{totalReviewed === 0 ? '尚無回饋' : `${totalReviewed} 筆`}
            </span>
            <a
              href="./api/feedback/export.csv"
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-[#475569] bg-[#1E293B] px-2.5 py-1 text-[#F8FAFC] transition-colors hover:bg-[#334155]"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              匯出回饋 CSV
            </a>
          </div>
        </div>
      </header>

      <div className="mx-auto grid max-w-[1600px] grid-cols-1 gap-5 px-4 py-5 md:grid-cols-12">
        {/* Left Navigation Rail: 7 Sites */}
        <aside className="space-y-2 md:col-span-3 lg:col-span-2">
          <div className="px-1 text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
            獨立場域 ({sites.length})
          </div>
          {sites.map((s) => {
            const active = s.site_id === selectedSiteId
            const capTag = s.has_tmr
              ? 'TMR'
              : s.has_physics
                ? '物理守恆'
                : s.has_telemetry
                  ? '短資料/遙測'
                  : s.has_spatial_peers
                    ? '鄰站對照'
                    : '單點監控'
            return (
              <button
                key={s.site_id}
                type="button"
                onClick={() => setSelectedSiteId(s.site_id)}
                className={`w-full cursor-pointer rounded-xl border p-3 text-left transition-colors ${
                  active
                    ? 'border-[#38BDF8] bg-[#1B2336]'
                    : 'border-[#334155]/80 bg-[#1B2336]/50 hover:border-[#475569] hover:bg-[#1B2336]'
                }`}
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="truncate text-xs font-semibold text-[#F8FAFC]">{s.display_name}</span>
                </div>
                <div className="mt-1.5 flex items-center justify-between text-[10px]">
                  <span className="rounded bg-[#0F172A] px-1.5 py-0.5 font-mono-data text-[#38BDF8]">{capTag}</span>
                  <span className="font-mono-data text-[#94A3B8]">{s.decision_count} 事件</span>
                </div>
              </button>
            )
          })}
        </aside>

        {/* Main Workspace */}
        <main className="space-y-4 md:col-span-9 lg:col-span-10">
          {error ? (
            <div className="rounded-xl border border-[#EF4444]/50 bg-[#EF4444]/10 p-5 text-sm text-[#FCA5A5]">
              {error}
            </div>
          ) : (
            <>
              <div className="flex items-center gap-2 border-b border-[#334155] pb-2">
                <button
                  type="button"
                  onClick={() => setActiveTab('overview')}
                  className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                    activeTab === 'overview'
                      ? 'bg-[#1E293B] text-[#F8FAFC] border border-[#475569]'
                      : 'text-[#94A3B8] hover:text-[#F8FAFC]'
                  }`}
                >
                  <LayoutDashboard className="h-3.5 w-3.5" aria-hidden="true" />
                  場域總覽與 20-Seed 驗證
                </button>
                <button
                  type="button"
                  onClick={() => setActiveTab('events')}
                  className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                    activeTab === 'events'
                      ? 'bg-[#1E293B] text-[#F8FAFC] border border-[#475569]'
                      : 'text-[#94A3B8] hover:text-[#F8FAFC]'
                  }`}
                >
                  <ListChecks className="h-3.5 w-3.5" aria-hidden="true" />
                  事件流、證據審計與 HITL ({decisions.length})
                </button>
              </div>

              {activeTab === 'overview' ? (
                <OverviewPanel site={selectedSite} onGoEvents={() => setActiveTab('events')} />
              ) : (
                <EventInspector
                  siteId={selectedSiteId}
                  decisions={decisions}
                  onFeedbackSaved={handleFeedbackSaved}
                />
              )}
            </>
          )}
        </main>
      </div>
    </div>
  )
}
