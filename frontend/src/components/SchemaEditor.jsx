import React, { useEffect, useState } from 'react'
import {
  Database,
  Edit3,
  Check,
  AlertCircle,
  ArrowRight,
  Trash2,
  GitBranch,
  RefreshCw,
} from 'lucide-react'
import { useAppStore } from '../store/appStore'
import { apiService } from '../services/api'

const DATA_TYPES = [
  'text',
  'numeric',
  'datetime',
  'categorical',
  'identifier',
  'email',
  'phone',
  'address',
  'general',
]

const SchemaEditor = () => {
  const {
    currentSessionId,
    schema,
    relationships,
    setSchema,
    setRelationships,
    setCurrentView,
  } = useAppStore()

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [editingColumn, setEditingColumn] = useState(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (currentSessionId && !schema) {
      loadSchema()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentSessionId])

  const loadSchema = async () => {
    if (!currentSessionId) return
    setLoading(true)
    setError(null)
    try {
      const response = await apiService.getSchema(currentSessionId)
      if (response.success) {
        setSchema(response.schema)
        setRelationships(response.relationships || [])
      } else {
        setError(response.error || 'Failed to load schema')
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to load schema')
    } finally {
      setLoading(false)
    }
  }

  const persistOverrides = async (nextSchema) => {
    if (!currentSessionId || !nextSchema) return
    const overrides = {}
    Object.entries(nextSchema).forEach(([tname, tinfo]) => {
      overrides[tname] = {
        columns: Object.fromEntries(
          (tinfo.columns || []).map((c) => [
            c.name,
            { semantic_type: c.semantic_type, description: c.description },
          ])
        ),
      }
    })
    setSaving(true)
    try {
      await apiService.saveSchemaOverrides(currentSessionId, overrides)
    } catch (err) {
      console.error('Failed to persist schema overrides:', err)
    } finally {
      setSaving(false)
    }
  }

  const updateColumnType = (tableName, columnName, newType) => {
    if (!schema || !schema[tableName]) return
    const nextSchema = {
      ...schema,
      [tableName]: {
        ...schema[tableName],
        columns: schema[tableName].columns.map((col) =>
          col.name === columnName ? { ...col, semantic_type: newType } : col
        ),
      },
    }
    setSchema(nextSchema)
    setEditingColumn(null)
    persistOverrides(nextSchema)
  }

  const handleDeleteTable = async (tableName) => {
    if (!currentSessionId) return
    try {
      await apiService.deleteTable(currentSessionId, tableName)
      await loadSchema()
    } catch (err) {
      setError(err.response?.data?.detail || `Failed to delete ${tableName}`)
    }
  }

  const getTypeBadgeClass = (type) => {
    const map = {
      numeric: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
      datetime: 'bg-violet-500/15 text-violet-400 border-violet-500/30',
      categorical: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
      identifier: 'bg-sky-500/15 text-sky-400 border-sky-500/30',
      text: 'bg-blue-500/15 text-blue-400 border-blue-500/30',
    }
    return map[type] || 'bg-white/10 text-[var(--text-secondary)] border-[var(--glass-border)]'
  }

  if (loading) {
    return (
      <div className="h-full flex items-center justify-center">
        <div className="text-center space-y-3">
          <div className="loading-spinner mx-auto" />
          <p className="text-sm text-[var(--text-secondary)]">Inspecting DuckDB schema...</p>
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="h-full flex items-center justify-center p-6">
        <div className="card max-w-md text-center space-y-4">
          <AlertCircle className="w-10 h-10 text-red-400 mx-auto" />
          <h3 className="text-base font-semibold">Failed to Load Schema</h3>
          <p className="text-sm text-[var(--text-secondary)]">{error}</p>
          <button onClick={loadSchema} className="btn-primary">
            Try Again
          </button>
        </div>
      </div>
    )
  }

  const tableEntries = schema ? Object.entries(schema) : []
  if (tableEntries.length === 0) {
    return (
      <div className="h-full flex items-center justify-center">
        <div className="text-center space-y-3">
          <Database className="w-10 h-10 text-[var(--text-muted)] mx-auto" />
          <p className="text-sm text-[var(--text-secondary)]">
            No tables loaded yet. Upload a CSV or Excel file first.
          </p>
          <button onClick={() => setCurrentView('upload')} className="btn-primary text-sm">
            Go to Upload
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="h-full flex flex-col">
      <div className="glass-surface border-b border-[var(--glass-border)] px-6 py-4 flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Data Schema</h1>
          <p className="text-sm text-[var(--text-secondary)] mt-0.5">
            {tableEntries.length} materialized table{tableEntries.length !== 1 ? 's' : ''}
            {saving ? ' • saving...' : ''}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={loadSchema} className="btn-secondary text-sm flex items-center gap-1.5">
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
          <button
            onClick={() => setCurrentView('chat')}
            className="btn-primary text-sm flex items-center gap-1.5"
          >
            Query Data <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </div>

      <div className="flex-1 p-6 overflow-auto">
        <div className="max-w-6xl mx-auto space-y-6">
          {/* Detected Cross-Table Relationships */}
          {relationships.length > 0 && (
            <div className="card border-blue-500/30">
              <div className="flex items-center gap-2 mb-3">
                <GitBranch className="w-4 h-4 text-[var(--accent)]" />
                <h3 className="text-sm font-semibold">Detected Table Relationships</h3>
              </div>
              <div className="flex flex-wrap gap-2">
                {relationships.map((rel, i) => (
                  <span
                    key={i}
                    className="px-3 py-1.5 rounded-full text-xs font-mono bg-blue-500/10 border border-blue-500/25 text-[var(--text-primary)]"
                    title={rel.reason}
                  >
                    {rel.left_table}.{rel.left_column} = {rel.right_table}.{rel.right_column}
                  </span>
                ))}
              </div>
            </div>
          )}

          {tableEntries.map(([tableName, tableInfo]) => (
            <div key={tableName} className="card space-y-5">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-lg font-semibold font-mono">{tableName}</h3>
                  <p className="text-xs text-[var(--text-secondary)] mt-0.5">
                    {tableInfo.row_count?.toLocaleString?.() ?? '?'} rows •{' '}
                    {tableInfo.columns.length} columns
                  </p>
                </div>
                <button
                  onClick={() => handleDeleteTable(tableName)}
                  className="btn-secondary text-xs text-red-400 flex items-center gap-1.5"
                  title="Drop table from DuckDB session"
                >
                  <Trash2 className="w-3.5 h-3.5" /> Drop
                </button>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-[var(--glass-border)] text-[var(--text-muted)] text-xs uppercase tracking-wider">
                      <th className="text-left py-2.5 px-3 font-medium">Column</th>
                      <th className="text-left py-2.5 px-3 font-medium">DuckDB Type</th>
                      <th className="text-left py-2.5 px-3 font-medium">Semantic Type</th>
                      <th className="text-left py-2.5 px-3 font-medium">Description</th>
                      <th className="text-right py-2.5 px-3 font-medium">Edit</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tableInfo.columns.map((column) => {
                      const editKey = `${tableName}.${column.name}`
                      return (
                        <tr
                          key={column.name}
                          className="border-b border-[var(--glass-border)] last:border-b-0"
                        >
                          <td className="py-2.5 px-3 font-mono font-medium">
                            {column.name}
                            {column.is_primary_key && (
                              <span className="ml-2 px-1.5 py-0.5 text-[10px] rounded bg-amber-500/15 text-amber-400 border border-amber-500/30">
                                PK
                              </span>
                            )}
                            {column.is_foreign_key && (
                              <span className="ml-2 px-1.5 py-0.5 text-[10px] rounded bg-sky-500/15 text-sky-400 border border-sky-500/30">
                                FK
                              </span>
                            )}
                          </td>
                          <td className="py-2.5 px-3 font-mono text-xs text-[var(--text-secondary)]">
                            {column.type}
                          </td>
                          <td className="py-2.5 px-3">
                            {editingColumn === editKey ? (
                              <div className="flex items-center gap-1.5">
                                <select
                                  value={column.semantic_type}
                                  onChange={(e) =>
                                    updateColumnType(tableName, column.name, e.target.value)
                                  }
                                  className="input-field py-1 px-2 text-xs w-36"
                                >
                                  {DATA_TYPES.map((t) => (
                                    <option key={t} value={t}>
                                      {t}
                                    </option>
                                  ))}
                                </select>
                                <button
                                  onClick={() => setEditingColumn(null)}
                                  className="p-1 text-emerald-400 hover:bg-white/10 rounded"
                                >
                                  <Check className="w-3.5 h-3.5" />
                                </button>
                              </div>
                            ) : (
                              <span
                                className={`px-2 py-0.5 text-xs rounded-full border ${getTypeBadgeClass(
                                  column.semantic_type
                                )}`}
                              >
                                {column.semantic_type}
                              </span>
                            )}
                          </td>
                          <td className="py-2.5 px-3 text-[var(--text-secondary)]">
                            {column.description}
                          </td>
                          <td className="py-2.5 px-3 text-right">
                            {editingColumn !== editKey && (
                              <button
                                onClick={() => setEditingColumn(editKey)}
                                className="p-1.5 rounded-lg text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-white/10"
                              >
                                <Edit3 className="w-3.5 h-3.5" />
                              </button>
                            )}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>

              {tableInfo.sample_data && tableInfo.sample_data.length > 0 && (
                <div>
                  <h4 className="text-xs font-mono uppercase tracking-wider text-[var(--text-muted)] mb-2">
                    Sample Preview
                  </h4>
                  <div className="overflow-x-auto rounded-xl bg-black/20 border border-[var(--glass-border)] p-3">
                    <table className="w-full text-xs font-mono">
                      <thead>
                        <tr>
                          {Object.keys(tableInfo.sample_data[0]).map((key) => (
                            <th
                              key={key}
                              className="text-left py-1.5 px-2.5 text-[var(--text-muted)]"
                            >
                              {key}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {tableInfo.sample_data.slice(0, 3).map((row, idx) => (
                          <tr key={idx} className="border-t border-[var(--glass-border)]">
                            {Object.values(row).map((val, cidx) => (
                              <td key={cidx} className="py-1.5 px-2.5 text-[var(--text-secondary)]">
                                {val !== null && val !== undefined ? String(val) : 'null'}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

export default SchemaEditor
