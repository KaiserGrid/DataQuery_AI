import React from 'react'
import {
  Upload,
  Database,
  MessageSquare,
  Menu,
  X,
  BarChart3,
  Sun,
  Moon,
  RotateCcw,
  Cpu,
} from 'lucide-react'
import { useAppStore } from '../store/appStore'
import { apiService } from '../services/api'

const Sidebar = () => {
  const {
    sidebarOpen,
    toggleSidebar,
    currentView,
    setCurrentView,
    uploadedFiles,
    schema,
    messages,
    theme,
    toggleTheme,
    engineStatus,
    currentSessionId,
    resetSession,
  } = useAppStore()

  const tableCount = schema ? Object.keys(schema).length : 0

  const menuItems = [
    {
      id: 'upload',
      label: 'Upload Data',
      icon: Upload,
      enabled: true,
      badge: uploadedFiles.length > 0 ? uploadedFiles.length : null,
    },
    {
      id: 'schema',
      label: 'Data Schema',
      icon: Database,
      enabled: uploadedFiles.length > 0 || tableCount > 0,
      badge: tableCount > 0 ? `${tableCount}t` : null,
    },
    {
      id: 'chat',
      label: 'Query Data',
      icon: MessageSquare,
      enabled: tableCount > 0,
      badge: messages.length > 0 ? messages.length : null,
    },
  ]

  const handleNewSession = async () => {
    if (currentSessionId) {
      try {
        await apiService.deleteSession(currentSessionId)
      } catch (_) {}
    }
    resetSession()
  }

  const providerLabel = engineStatus?.active_provider
    ? engineStatus.active_provider.toUpperCase()
    : 'OFFLINE'

  if (!sidebarOpen) {
    return (
      <div className="fixed top-4 left-4 z-50">
        <button
          onClick={toggleSidebar}
          className="glass-surface p-2 rounded-xl shadow-lg hover:brightness-110 transition"
          aria-label="Open sidebar"
        >
          <Menu className="w-5 h-5 text-[var(--text-primary)]" />
        </button>
      </div>
    )
  }

  return (
    <aside className="fixed left-0 top-0 h-full w-64 glass-surface border-r border-[var(--glass-border)] z-50 flex flex-col">
      {/* Brand Header */}
      <div className="flex items-center justify-between px-4 py-4 border-b border-[var(--glass-border)]">
        <div className="flex items-center space-x-2.5">
          <div className="w-8 h-8 rounded-xl bg-blue-500/20 border border-blue-500/30 flex items-center justify-center">
            <BarChart3 className="w-4 h-4 text-[var(--accent)]" />
          </div>
          <div>
            <div className="font-semibold text-sm tracking-tight text-[var(--text-primary)]">
              DataQuery AI
            </div>
            <div className="text-[10px] font-mono text-[var(--text-muted)] tracking-wider">
              LOCAL DUCKDB v0.2
            </div>
          </div>
        </div>
        <button
          onClick={toggleSidebar}
          className="p-1.5 rounded-lg hover:bg-white/10 transition"
          aria-label="Collapse sidebar"
        >
          <X className="w-4 h-4 text-[var(--text-secondary)]" />
        </button>
      </div>

      {/* Navigation */}
      <nav className="flex-1 p-3 space-y-1.5">
        {menuItems.map((item) => {
          const Icon = item.icon
          const isActive = currentView === item.id
          return (
            <button
              key={item.id}
              onClick={() => item.enabled && setCurrentView(item.id)}
              disabled={!item.enabled}
              className={`w-full flex items-center justify-between px-3 py-2.5 rounded-xl text-left text-sm transition-all ${
                isActive
                  ? 'bg-blue-500/15 text-[var(--accent)] border border-blue-500/30'
                  : item.enabled
                  ? 'text-[var(--text-secondary)] hover:bg-white/5 hover:text-[var(--text-primary)] border border-transparent'
                  : 'text-[var(--text-muted)] opacity-50 cursor-not-allowed border border-transparent'
              }`}
            >
              <span className="flex items-center space-x-3">
                <Icon className="w-4 h-4" />
                <span className="font-medium">{item.label}</span>
              </span>
              {item.badge && (
                <span className="px-2 py-0.5 text-[11px] font-mono rounded-full bg-white/10 text-[var(--text-primary)]">
                  {item.badge}
                </span>
              )}
            </button>
          )
        })}
      </nav>

      {/* Utility Controls */}
      <div className="px-3 pb-3 space-y-2 border-t border-[var(--glass-border)] pt-3">
        <div className="flex items-center gap-2">
          <button
            onClick={toggleTheme}
            className="flex-1 btn-secondary text-xs py-2 flex items-center justify-center gap-1.5"
          >
            {theme === 'dark' ? (
              <>
                <Sun className="w-3.5 h-3.5" /> Light
              </>
            ) : (
              <>
                <Moon className="w-3.5 h-3.5" /> Dark
              </>
            )}
          </button>
          <button
            onClick={handleNewSession}
            className="flex-1 btn-secondary text-xs py-2 flex items-center justify-center gap-1.5"
            title="Start a fresh DuckDB session"
          >
            <RotateCcw className="w-3.5 h-3.5" /> Reset
          </button>
        </div>

        <div className="rounded-xl px-3 py-2.5 bg-white/5 border border-[var(--glass-border)] space-y-1.5">
          <div className="flex items-center justify-between text-[11px]">
            <span className="flex items-center gap-1.5 text-[var(--text-secondary)]">
              <span className="w-2 h-2 rounded-full bg-emerald-400" />
              Local DuckDB
            </span>
            <span className="font-mono text-[10px] text-emerald-400">AIR-GAPPED</span>
          </div>
          <div className="flex items-center justify-between text-[11px]">
            <span className="flex items-center gap-1.5 text-[var(--text-muted)]">
              <Cpu className="w-3 h-3" />
              NL2SQL Engine
            </span>
            <span className="font-mono text-[10px] text-[var(--accent)]">
              {providerLabel}
            </span>
          </div>
        </div>
      </div>
    </aside>
  )
}

export default Sidebar
