import React, { useCallback, useEffect, useState } from 'react'
import { Activity, AlertTriangle, Download, LayoutDashboard, ListChecks, Menu, RefreshCw } from 'lucide-react'
import EventInspector from './components/EventInspector.jsx'
import OverviewPanel from './components/OverviewPanel.jsx'

function readUrlState() {
  if (typeof window === 'undefined') return { site: null, tab: 'overview', event: null }
  const params = new URLSearchParams(window.location.search)
  const tab = params.get('tab') === 'events' ? 'events' : 'overview'
  return {
    site: params.get('site') || null,
    tab,
    event: params.get('event') || null,
  }
}

function formatClock(date) {
  if (!date) return ''
  return date.toLocaleTimeString('zh-TW', { hour12: false })
}

export default function App() {
  const initialUrl = readUrlState()
  const [sites, setSites] = useState([])
  const [loadingSites, setLoadingSites] = useState(true)
  const [totalReviewed, setTotalReviewed] = useState(0)
  const [selectedSiteId, setSelectedSiteId] = useState(initialUrl.site)
  const [activeTab, setActiveTab] = useState(initialUrl.tab)
  const [selectedEventId, setSelectedEventId] = useState(initialUrl.event)
  const [decisions, setDecisions] = useState([])
  const [loadingDecisions, setLoadingDecisions] = useState(false)
  const [decisionsError, setDecisionsError] = useState(null)
  const [error, setError] = useState(null)
  const [lastUpdated, setLastUpdated] = useState(null)
  const [sidebarOpen, setSidebarOpen] = useState(true)

  const loadSites = useCallback(() => {
    setLoadingSites(true)
    setError(null)
    fetch('./api/sites')
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        return r.json()
      })
      .then((data) => {
        const list = data.sites || []
        setSites(list)
        setTotalReviewed(data.total_reviewed || 0)
        setLastUpdated(new Date())
        setSelectedSiteId((prev) => {
          if (prev && list.some((s) => s.site_id === prev)) return prev
          return list[0]?.site_id || null
        })
      })
      .catch((err) =>
        setError(`無法連線至本機服務（請確認已啟動 python -m aiot_engine serve）：${err.message}`),
      )
      .finally(() => setLoadingSites(false))
  }, [])

  const loadDecisions = useCallback((siteId) => {
    if (!siteId) return
    let cancelled = false
    setLoadingDecisions(true)
    setDecisionsError(null)
    fetch(`./api/sites/${siteId}/decisions`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        return r.json()
      })
      .then((data) => {
        if (!cancelled) {
          setDecisions(data.decisions || [])
          setLastUpdated(new Date())
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setDecisions([])
          setDecisionsError(`載入異常事件失敗：${err.message}`)
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingDecisions(false)
      })
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    loadSites()
  }, [loadSites])

  useEffect(() => {
    if (!selectedSiteId) {
      setDecisions([])
      return
    }
    return loadDecisions(selectedSiteId)
  }, [selectedSiteId, loadDecisions])

  useEffect(() => {
    if (typeof window === 'undefined') return
    const params = new URLSearchParams(window.location.search)
    if (selectedSiteId) params.set('site', selectedSiteId)
    else params.delete('site')
    params.set('tab', activeTab)
    if (activeTab === 'events' && selectedEventId) params.set('event', selectedEventId)
    else params.delete('event')
    const query = params.toString()
    const nextUrl = `${window.location.pathname}${query ? `?${query}` : ''}`
    window.history.replaceState(null, '', nextUrl)
  }, [selectedSiteId, activeTab, selectedEventId])

  const selectedSite = sites.find((s) => s.site_id === selectedSiteId) || null

  function handleSelectSite(siteId) {
    setSelectedSiteId(siteId)
    setSelectedEventId(null)
  }

  function handleRefreshAll() {
    loadSites()
    if (selectedSiteId) loadDecisions(selectedSiteId)
  }

  function handleFeedbackSaved(decisionId, savedRecord, newTotal, hadExistingFeedback) {
    setTotalReviewed(newTotal)
    setDecisions((prev) =>
      prev.map((d) => (d.decision_id === decisionId ? { ...d, feedback: savedRecord } : d)),
    )
    if (!hadExistingFeedback) {
      setSites((prev) =>
        prev.map((s) =>
          s.site_id === selectedSiteId ? { ...s, reviewed_count: (s.reviewed_count || 0) + 1 } : s,
        ),
      )
    }
  }

  const isRefreshing = loadingSites || loadingDecisions

  return (
    <div className="flex min-h-screen flex-col bg-canvas text-foreground">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-signal focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-canvas focus:outline-none"
      >
        跳至主要內容
      </a>

      {/* Clean Top Navigation Bar */}
      <header className="sticky top-0 z-20 border-b border-border-subtle bg-canvas/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1600px] flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setSidebarOpen((v) => !v)}
              aria-expanded={sidebarOpen}
              aria-controls="site-nav-rail"
              aria-label={sidebarOpen ? '收合監測場域選單' : '展開監測場域選單'}
              title={sidebarOpen ? '收合監測場域選單' : '展開監測場域選單'}
              className={`inline-flex size-10 shrink-0 cursor-pointer items-center justify-center rounded-lg border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal focus-visible:ring-offset-2 focus-visible:ring-offset-canvas ${sidebarOpen
                ? 'border-border-strong bg-surface-elevated text-foreground hover:bg-border-subtle'
                : 'border-signal/60 bg-signal/15 text-foreground hover:bg-signal/25'
                }`}
            >
              {sidebarOpen ? (
                <Menu className="size-4 text-accent" aria-hidden="true" />
              ) : (
                <Activity className="size-5" aria-hidden="true" />
              )}
            </button>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-base font-semibold tracking-tight text-foreground">
                  AIoT 場域感測診斷控制台
                </h1>
                <span className="rounded-md border border-border-strong bg-surface-elevated px-2 py-0.5 text-xs font-medium text-foreground-secondary">
                  歷史回放模式（唯讀）
                </span>
              </div>
              {lastUpdated && (
                <p className="font-mono-data text-xs text-muted-foreground">
                  上次載入時間：{formatClock(lastUpdated)}
                </p>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 text-sm">
            <span className="text-xs text-muted-foreground sm:text-sm" role="status" aria-atomic="true">
              已確認紀錄：
              <span className="ml-1 font-mono-data font-medium text-foreground">
                {totalReviewed === 0 ? '尚未標記' : `${totalReviewed} 筆`}
              </span>
            </span>

            <button
              type="button"
              onClick={handleRefreshAll}
              disabled={isRefreshing}
              aria-busy={isRefreshing}
              className="inline-flex min-h-10 cursor-pointer items-center gap-1.5 rounded-lg border border-border-strong bg-surface-elevated px-3 py-2 text-xs font-medium text-foreground transition-colors hover:bg-border-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal focus-visible:ring-offset-2 focus-visible:ring-offset-canvas disabled:cursor-not-allowed disabled:opacity-50 sm:text-sm"
            >
              <RefreshCw
                className={`size-4 ${isRefreshing ? 'animate-spin motion-reduce:animate-none' : ''}`}
                aria-hidden="true"
              />
              重新整理
            </button>

            <a
              href="./api/feedback/export.csv"
              className="inline-flex min-h-10 cursor-pointer items-center gap-1.5 rounded-lg border border-border-strong bg-surface-elevated px-3 py-2 text-xs font-medium text-foreground transition-colors hover:bg-border-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal focus-visible:ring-offset-2 focus-visible:ring-offset-canvas sm:text-sm"
            >
              <Download className="size-4" aria-hidden="true" />
              匯出確認紀錄
            </a>
          </div>
        </div>
      </header>

      <div className="mx-auto grid w-full max-w-[1600px] flex-1 grid-cols-1 gap-5 px-4 py-5 md:grid-cols-12">
        {/* Left Navigation Rail (collapsible via hamburger menu) */}
        {sidebarOpen && (
          <aside id="site-nav-rail" className="md:col-span-3 lg:col-span-2">
            <nav aria-label="監測場域" className="space-y-2">
              <div className="px-1 text-xs font-medium text-muted-foreground">
                監測場域（{sites.length}）
              </div>

              {loadingSites && sites.length === 0 ? (
                <div className="space-y-2" aria-busy="true" aria-label="載入場域清單中">
                  {[0, 1, 2].map((idx) => (
                    <div
                      key={idx}
                      className="h-16 animate-pulse rounded-xl border border-border-subtle bg-surface/60"
                    />
                  ))}
                </div>
              ) : sites.length === 0 && !error ? (
                <div className="rounded-xl border border-border-subtle bg-surface/60 p-3 text-xs text-muted-foreground">
                  尚未偵測到監測場域資料。
                </div>
              ) : (
                sites.map((s) => {
                  const active = s.site_id === selectedSiteId
                  const pending = Math.max(0, (s.decision_count || 0) - (s.reviewed_count || 0))
                  return (
                    <button
                      key={s.site_id}
                      type="button"
                      aria-current={active ? 'page' : undefined}
                      onClick={() => handleSelectSite(s.site_id)}
                      className={`w-full min-h-11 cursor-pointer rounded-xl border p-3 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal focus-visible:ring-offset-2 focus-visible:ring-offset-canvas ${active
                        ? 'border-signal bg-surface'
                        : 'border-border-subtle/80 bg-surface/50 hover:border-border-strong hover:bg-surface'
                        }`}
                    >
                      <div
                        title={s.display_name}
                        className="truncate text-sm font-semibold text-foreground"
                      >
                        {s.display_name}
                      </div>
                      <div className="mt-1 text-xs text-muted-foreground">
                        {pending === 0 ? '已全數確認' : `${pending} 筆待確認`}
                      </div>
                    </button>
                  )
                })
              )}
            </nav>
          </aside>
        )}

        {/* Main Workspace */}
        <main
          id="main-content"
          className={`min-w-0 space-y-4 ${sidebarOpen ? 'md:col-span-9 lg:col-span-10' : 'md:col-span-12'}`}
        >
          {error ? (
            <div
              role="alert"
              className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-destructive/50 bg-destructive/10 p-5 text-sm text-destructive-soft"
            >
              <div className="flex items-start gap-2.5">
                <AlertTriangle className="mt-0.5 size-4 shrink-0 text-destructive-text" aria-hidden="true" />
                <span>{error}</span>
              </div>
              <button
                type="button"
                onClick={loadSites}
                className="inline-flex min-h-10 cursor-pointer items-center gap-1.5 rounded-lg border border-destructive/60 bg-destructive/20 px-3.5 py-2 text-xs font-semibold text-foreground transition-colors hover:bg-destructive/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
              >
                <RefreshCw className="size-3.5" aria-hidden="true" />
                重新連線
              </button>
            </div>
          ) : (
            <>
              <div
                role="tablist"
                aria-label="控制台檢視模式"
                className="flex flex-wrap items-center gap-2 border-b border-border-subtle pb-2.5"
              >
                <button
                  id="tab-overview"
                  role="tab"
                  type="button"
                  aria-selected={activeTab === 'overview'}
                  aria-controls="panel-overview"
                  onClick={() => setActiveTab('overview')}
                  className={`inline-flex min-h-10 cursor-pointer items-center gap-1.5 rounded-lg px-3.5 py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal focus-visible:ring-offset-2 focus-visible:ring-offset-canvas ${activeTab === 'overview'
                    ? 'border border-border-strong bg-surface-elevated text-foreground'
                    : 'text-muted-foreground hover:bg-surface/60 hover:text-foreground'
                    }`}
                >
                  <LayoutDashboard className="size-4" aria-hidden="true" />
                  場域總覽
                </button>
                <button
                  id="tab-events"
                  role="tab"
                  type="button"
                  aria-selected={activeTab === 'events'}
                  aria-controls="panel-events"
                  onClick={() => setActiveTab('events')}
                  className={`inline-flex min-h-10 cursor-pointer items-center gap-1.5 rounded-lg px-3.5 py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal focus-visible:ring-offset-2 focus-visible:ring-offset-canvas ${activeTab === 'events'
                    ? 'border border-border-strong bg-surface-elevated text-foreground'
                    : 'text-muted-foreground hover:bg-surface/60 hover:text-foreground'
                    }`}
                >
                  <ListChecks className="size-4" aria-hidden="true" />
                  異常事件與人工確認（{decisions.length}）
                </button>
              </div>

              {loadingSites && !selectedSite ? (
                <div className="space-y-4" aria-busy="true" aria-label="載入場域資料中">
                  <div className="h-32 animate-pulse rounded-xl border border-border-subtle bg-surface" />
                  <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                    {[0, 1, 2, 3].map((idx) => (
                      <div key={idx} className="h-24 animate-pulse rounded-xl border border-border-subtle bg-surface" />
                    ))}
                  </div>
                </div>
              ) : activeTab === 'overview' ? (
                <div id="panel-overview" role="tabpanel" aria-labelledby="tab-overview">
                  <OverviewPanel site={selectedSite} onGoEvents={() => setActiveTab('events')} />
                </div>
              ) : (
                <div id="panel-events" role="tabpanel" aria-labelledby="tab-events">
                  <EventInspector
                    siteId={selectedSiteId}
                    decisions={decisions}
                    loadingDecisions={loadingDecisions}
                    decisionsError={decisionsError}
                    onRetryDecisions={() => loadDecisions(selectedSiteId)}
                    selectedEventId={selectedEventId}
                    onSelectEvent={setSelectedEventId}
                    onFeedbackSaved={handleFeedbackSaved}
                  />
                </div>
              )}
            </>
          )}
        </main>
      </div>

      {/* Subtle Footer Notice (WCAG AA contrast >= 4.5:1) */}
      <footer className="border-t border-surface-elevated px-4 py-3 text-center text-xs text-muted-foreground">
        本系統依歷史感測走勢提供異常診斷與現場查核建議，不直接控制現場設備；詳細操作與數據判讀請見使用手冊（docs/USER_GUIDE.md）。
      </footer>
    </div>
  )
}
