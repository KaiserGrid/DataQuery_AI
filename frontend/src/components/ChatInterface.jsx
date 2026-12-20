import React, { useState, useRef, useEffect } from 'react'
import {
  Send,
  User,
  Bot,
  AlertCircle,
  Database,
  Copy,
  Check,
  Play,
  Code2,
} from 'lucide-react'
import { useAppStore } from '../store/appStore'
import { apiService } from '../services/api'
import ResultsDisplay from './ResultsDisplay'

const ChatInterface = () => {
  const {
    currentSessionId,
    messages,
    addMessage,
    isLoading,
    setLoading,
    schema,
    setCurrentView,
  } = useAppStore()

  const [inputValue, setInputValue] = useState('')
  const [copiedId, setCopiedId] = useState(null)
  const [editingSqlId, setEditingSqlId] = useState(null)
  const [draftSql, setDraftSql] = useState('')
  const messagesEndRef = useRef(null)
  const inputRef = useRef(null)

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  useEffect(() => {
    inputRef.current?.focus()
  }, [])

  const runQuery = async (queryText, sqlOverride = null) => {
    if (!currentSessionId || isLoading) return
    addMessage({
      type: 'user',
      content: sqlOverride ? `Run edited SQL` : queryText,
    })
    setLoading(true)
    try {
      const response = await apiService.executeQuery(
        currentSessionId,
        queryText,
        sqlOverride
      )
      if (response.success) {
        addMessage({
          type: 'assistant',
          content: response.explanation || 'Here are your query results:',
          data: response.data,
          sqlQuery: response.sql_query,
          provider: response.provider,
          warnings: response.warnings || [],
          executionMs: response.execution_ms,
          rowCount: response.row_count,
        })
      } else {
        addMessage({
          type: 'error',
          content: response.error || 'Failed to execute query',
          sqlQuery: response.sql_query,
        })
      }
    } catch (error) {
      addMessage({
        type: 'error',
        content: error.response?.data?.detail || 'Failed to process your query',
      })
    } finally {
      setLoading(false)
    }
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    const trimmed = inputValue.trim()
    if (!trimmed) return
    setInputValue('')
    await runQuery(trimmed)
  }

  const copySql = (id, text) => {
    navigator.clipboard.writeText(text)
    setCopiedId(id)
    setTimeout(() => setCopiedId(null), 1500)
  }

  const suggestedQueries = schema
    ? Object.values(schema)
        .flatMap((t) => t.suggested_queries || [])
        .slice(0, 6)
    : []

  if (!schema || Object.keys(schema).length === 0) {
    return (
      <div className="h-full flex items-center justify-center">
        <div className="card text-center space-y-3 max-w-sm">
          <Database className="w-10 h-10 text-[var(--text-muted)] mx-auto" />
          <h3 className="text-base font-semibold">No Data Loaded</h3>
          <p className="text-sm text-[var(--text-secondary)]">
            Upload a CSV or Excel file to start querying locally.
          </p>
          <button onClick={() => setCurrentView('upload')} className="btn-primary text-sm">
            Upload Data
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="h-full flex flex-col">
      <div className="glass-surface border-b border-[var(--glass-border)] px-6 py-4">
        <h1 className="text-xl font-semibold tracking-tight">Query Your Data</h1>
        <p className="text-sm text-[var(--text-secondary)] mt-0.5">
          Ask in plain English or inspect, edit, and re-run DuckDB SQL directly
        </p>
      </div>

      <div className="flex-1 overflow-auto p-6">
        <div className="max-w-5xl mx-auto space-y-6">
          {messages.length === 0 && (
            <div className="card text-center py-10 space-y-5">
              <div className="w-14 h-14 mx-auto rounded-2xl bg-blue-500/15 border border-blue-500/30 flex items-center justify-center">
                <Bot className="w-7 h-7 text-[var(--accent)]" />
              </div>
              <div>
                <h3 className="text-lg font-semibold">Ready to analyze locally</h3>
                <p className="text-sm text-[var(--text-secondary)] mt-1">
                  Loaded tables:{' '}
                  <span className="font-mono text-[var(--text-primary)]">
                    {Object.keys(schema).join(', ')}
                  </span>
                </p>
              </div>
              {suggestedQueries.length > 0 && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 max-w-2xl mx-auto pt-2">
                  {suggestedQueries.map((q, i) => (
                    <button
                      key={i}
                      onClick={() => {
                        setInputValue(q)
                        inputRef.current?.focus()
                      }}
                      className="text-left text-xs p-3 rounded-xl bg-white/5 hover:bg-blue-500/10 border border-[var(--glass-border)] hover:border-blue-500/40 transition"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

          {messages.map((message) => (
            <div key={message.id} className="flex items-start gap-3">
              <div
                className={`w-8 h-8 rounded-xl flex items-center justify-center shrink-0 border ${
                  message.type === 'user'
                    ? 'bg-blue-500/20 border-blue-500/40 text-[var(--accent)]'
                    : message.type === 'error'
                    ? 'bg-red-500/20 border-red-500/40 text-red-400'
                    : 'bg-white/10 border-[var(--glass-border)] text-[var(--text-primary)]'
                }`}
              >
                {message.type === 'user' ? (
                  <User className="w-4 h-4" />
                ) : message.type === 'error' ? (
                  <AlertCircle className="w-4 h-4" />
                ) : (
                  <Bot className="w-4 h-4" />
                )}
              </div>

              <div className="flex-1 min-w-0 space-y-3">
                {message.type === 'user' && (
                  <div className="rounded-2xl bg-blue-500/10 border border-blue-500/25 px-4 py-3 text-sm">
                    {message.content}
                  </div>
                )}

                {message.type === 'error' && (
                  <div className="rounded-2xl bg-red-500/10 border border-red-500/30 px-4 py-3 text-sm text-red-300">
                    {message.content}
                  </div>
                )}

                {message.type === 'assistant' && (
                  <>
                    <div className="card p-4 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                        <span className="text-[var(--text-secondary)]">
                          {message.content}
                        </span>
                        <div className="flex items-center gap-2 font-mono">
                          {message.provider && (
                            <span className="px-2 py-0.5 rounded-full bg-blue-500/15 border border-blue-500/30 text-[var(--accent)]">
                              {message.provider}
                            </span>
                          )}
                          {message.executionMs !== undefined && (
                            <span className="text-[var(--text-muted)]">
                              {message.executionMs} ms
                            </span>
                          )}
                        </div>
                      </div>

                      {message.warnings?.length > 0 && (
                        <div className="text-xs text-amber-400 bg-amber-500/10 border border-amber-500/25 rounded-lg px-3 py-2">
                          {message.warnings.join(' ')}
                        </div>
                      )}

                      {message.sqlQuery && (
                        <div className="rounded-xl bg-[#070b12] border border-white/10 p-3">
                          <div className="flex items-center justify-between mb-2">
                            <span className="text-[10px] font-mono uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                              <Code2 className="w-3.5 h-3.5" /> DuckDB SQL
                            </span>
                            <div className="flex items-center gap-2">
                              <button
                                onClick={() => {
                                  if (editingSqlId === message.id) {
                                    setEditingSqlId(null)
                                  } else {
                                    setEditingSqlId(message.id)
                                    setDraftSql(message.sqlQuery)
                                  }
                                }}
                                className="text-[11px] text-sky-400 hover:underline"
                              >
                                {editingSqlId === message.id ? 'Cancel' : 'Edit & Re-run'}
                              </button>
                              <button
                                onClick={() => copySql(message.id, message.sqlQuery)}
                                className="text-slate-400 hover:text-white"
                                title="Copy SQL"
                              >
                                {copiedId === message.id ? (
                                  <Check className="w-3.5 h-3.5 text-emerald-400" />
                                ) : (
                                  <Copy className="w-3.5 h-3.5" />
                                )}
                              </button>
                            </div>
                          </div>

                          {editingSqlId === message.id ? (
                            <div className="space-y-2">
                              <textarea
                                value={draftSql}
                                onChange={(e) => setDraftSql(e.target.value)}
                                rows={3}
                                className="w-full bg-black/40 border border-white/15 rounded-lg p-2 text-xs font-mono text-emerald-300 focus:outline-none focus:border-blue-500"
                              />
                              <button
                                onClick={() => {
                                  const sql = draftSql.trim()
                                  setEditingSqlId(null)
                                  if (sql) runQuery('Edited SQL', sql)
                                }}
                                className="btn-primary text-xs py-1.5 px-3 inline-flex items-center gap-1.5"
                              >
                                <Play className="w-3 h-3" /> Run SQL
                              </button>
                            </div>
                          ) : (
                            <code className="block text-xs text-emerald-300 font-mono whitespace-pre-wrap">
                              {message.sqlQuery}
                            </code>
                          )}
                        </div>
                      )}
                    </div>

                    {message.data && <ResultsDisplay data={message.data} />}
                  </>
                )}
              </div>
            </div>
          ))}

          {isLoading && (
            <div className="flex items-center gap-3 text-sm text-[var(--text-secondary)] pl-11">
              <div className="loading-spinner" />
              <span>Translating &amp; executing on local DuckDB...</span>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>
      </div>

      <div className="glass-surface border-t border-[var(--glass-border)] px-6 py-4">
        <form onSubmit={handleSubmit} className="max-w-5xl mx-auto flex gap-3">
          <input
            ref={inputRef}
            type="text"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            placeholder="Ask a question about your data (e.g., total revenue by region, join orders and customers)..."
            disabled={isLoading}
            className="input-field text-sm"
          />
          <button
            type="submit"
            disabled={!inputValue.trim() || isLoading}
            className="btn-primary text-sm disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2 shrink-0"
          >
            <Send className="w-4 h-4" /> Ask
          </button>
        </form>
      </div>
    </div>
  )
}

export default ChatInterface
