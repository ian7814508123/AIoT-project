import React, { useEffect, useState } from 'react'
import { Activity, Download, LayoutDashboard, ListChecks } from 'lucide-react'
import EventInspector from './components/EventInspector.jsx'
import OverviewPanel from './components/OverviewPanel.jsx'

export default function App() {
  const [sites, setSites] = useState([])
  const [totalReviewed, setTotalReviewed] = useState(0)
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
        if (data.sites?.length) setSelectedSiteId(data.sites[0].site_id)
      })
      .catch((err) => setError(`無法連線至本機服務（請確認已啟動 python -m aiot_engine serve）：${err.message}`))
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
    <div className="flex min-h-screen flex-col bg-[#0F172A] text-[#F8FAFC]">
      {/* Clean Top Navigation Bar */}
      <header className="sticky top-0 z-20 border-b border-[#334155] bg-[#0F172A]/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1600px] flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-[#475569] bg-[#1E293B]">
              <Activity className="h-4 w-4 text-[#22C55E]" aria-hidden="true" />
            </div>
            <h1 className="text-base font-semibold tracking-tight text-[#F8FAFC]">JNC 場域感測診斷控制台</h1>
          </div>

          <div className="flex items-center gap-2.5 text-xs">
            <span className="text-[#94A3B8]">
              已確認紀錄：
              <span className="ml-1 font-mono-data font-medium text-[#F8FAFC]">
                {totalReviewed === 0 ? '尚未標記' : `${totalReviewed} 筆`}
              </span>
            </span>
            <a
              href="./api/feedback/export.csv"
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-[#475569] bg-[#1E293B] px-3 py-1.5 text-[#F8FAFC] transition-colors hover:bg-[#334155]"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              匯出確認紀錄
            </a>
          </div>
        </div>
      </header>

      <div className="mx-auto grid w-full max-w-[1600px] flex-1 grid-cols-1 gap-5 px-4 py-5 md:grid-cols-12">
        {/* Left Navigation Rail */}
        <aside className="space-y-2 md:col-span-3 lg:col-span-2">
          <div className="px-1 text-xs font-medium text-[#94A3B8]">監測場域（{sites.length}）</div>
          {sites.map((s) => {
            const active = s.site_id === selectedSiteId
            const pending = Math.max(0, (s.decision_count || 0) - (s.reviewed_count || 0))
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
                <div className="truncate text-xs font-semibold text-[#F8FAFC]">{s.display_name}</div>
                <div className="mt-1 text-[11px] text-[#94A3B8]">
                  {pending === 0 ? '已全數確認' : `${pending} 筆待確認`}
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
                      ? 'border border-[#475569] bg-[#1E293B] text-[#F8FAFC]'
                      : 'text-[#94A3B8] hover:text-[#F8FAFC]'
                  }`}
                >
                  <LayoutDashboard className="h-3.5 w-3.5" aria-hidden="true" />
                  場域總覽
                </button>
                <button
                  type="button"
                  onClick={() => setActiveTab('events')}
                  className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                    activeTab === 'events'
                      ? 'border border-[#475569] bg-[#1E293B] text-[#F8FAFC]'
                      : 'text-[#94A3B8] hover:text-[#F8FAFC]'
                  }`}
                >
                  <ListChecks className="h-3.5 w-3.5" aria-hidden="true" />
                  異常事件與人工確認（{decisions.length}）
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

      {/* Subtle Footer Notice */}
      <footer className="border-t border-[#1E293B] px-4 py-2.5 text-center text-[11px] text-[#64748B]">
        本系統依歷史感測走勢提供異常診斷與現場查核建議，不直接控制現場設備；詳細操作與數據判讀請見使用手冊（docs/USER_GUIDE.md）。
      </footer>
    </div>
  )
}
