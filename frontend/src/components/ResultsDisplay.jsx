import React, { useState, useMemo } from 'react'
import Plot from 'react-plotly.js'
import { Download, BarChart3, Table, Eye, EyeOff, FileJson } from 'lucide-react'
import { useAppStore } from '../store/appStore'

const ResultsDisplay = ({ data }) => {
  const { theme } = useAppStore()
  const [viewMode, setViewMode] = useState('table') // 'table' | 'chart'
  const [chartType, setChartType] = useState('bar') // 'bar' | 'line' | 'scatter' | 'pie'
  const [showAllRows, setShowAllRows] = useState(false)
  const [xAxis, setXAxis] = useState('')
  const [yAxis, setYAxis] = useState('')

  // Always call hooks unconditionally before any early return
  const safeData = Array.isArray(data) ? data : []
  const columns = useMemo(
    () => (safeData.length > 0 ? Object.keys(safeData[0]) : []),
    [safeData]
  )

  const numericColumns = useMemo(() => {
    return columns.filter((col) =>
      safeData.some((row) => {
        const v = row[col]
        return typeof v === 'number' && Number.isFinite(v)
      })
    )
  }, [safeData, columns])

  const isChartable = safeData.length >= 2 && numericColumns.length >= 1

  const effectiveX = xAxis && columns.includes(xAxis) ? xAxis : columns[0] || ''
  const effectiveY =
    yAxis && numericColumns.includes(yAxis)
      ? yAxis
      : numericColumns.find((c) => c !== effectiveX) || numericColumns[0] || ''

  const plotTrace = useMemo(() => {
    if (!isChartable || !effectiveX || !effectiveY) return []
    const slice = safeData.slice(0, 100)
    const xs = slice.map((r) => (r[effectiveX] === null ? 'null' : String(r[effectiveX])))
    const ys = slice.map((r) => {
      const n = Number(r[effectiveY])
      return Number.isFinite(n) ? n : 0
    })

    if (chartType === 'pie') {
      return [
        {
          type: 'pie',
          labels: xs,
          values: ys.map((v) => Math.max(0, v)),
          hole: 0.42,
          marker: {
            colors: ['#0A84FF', '#30D158', '#F59E0B', '#8B5CF6', '#38BDF8', '#F97316'],
          },
        },
      ]
    }

    return [
      {
        type: chartType === 'scatter' ? 'scatter' : chartType,
        mode: chartType === 'line' ? 'lines+markers' : chartType === 'scatter' ? 'markers' : undefined,
        x: xs,
        y: ys,
        name: effectiveY,
        marker: {
          color: '#0A84FF',
          size: chartType === 'scatter' ? 9 : undefined,
        },
        line: chartType === 'line' ? { color: '#38BDF8', width: 2.5 } : undefined,
      },
    ]
  }, [isChartable, safeData, effectiveX, effectiveY, chartType])

  if (safeData.length === 0) {
    return (
      <div className="rounded-xl bg-white/5 border border-[var(--glass-border)] p-6 text-center text-sm text-[var(--text-secondary)]">
        Query returned 0 rows.
      </div>
    )
  }

  const displayData = showAllRows ? safeData : safeData.slice(0, 12)
  const isDark = theme !== 'light'

  const downloadFile = (content, filename, mime) => {
    const blob = new Blob([content], { type: mime })
    const url = window.URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    window.URL.revokeObjectURL(url)
  }

  const downloadCSV = () => {
    const escapeCell = (v) => {
      if (v === null || v === undefined) return ''
      const s = String(v)
      return s.includes(',') || s.includes('"') || s.includes('\n')
        ? `"${s.replace(/"/g, '""')}"`
        : s
    }
    const csv = [
      columns.map(escapeCell).join(','),
      ...safeData.map((row) => columns.map((c) => escapeCell(row[c])).join(',')),
    ].join('\n')
    downloadFile(csv, `dataquery_${new Date().toISOString().slice(0, 10)}.csv`, 'text/csv')
  }

  const downloadJSON = () => {
    downloadFile(
      JSON.stringify(safeData, null, 2),
      `dataquery_${new Date().toISOString().slice(0, 10)}.json`,
      'application/json'
    )
  }

  const formatValue = (value) => {
    if (value === null || value === undefined) {
      return <span className="text-[var(--text-muted)] italic">null</span>
    }
    if (typeof value === 'number') {
      return value.toLocaleString()
    }
    const str = String(value)
    if (str.length > 56) {
      return <span title={str}>{str.slice(0, 53)}…</span>
    }
    return str
  }

  return (
    <div className="rounded-2xl glass-surface overflow-hidden">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 border-b border-[var(--glass-border)]">
        <div className="flex items-center gap-3">
          <span className="text-xs font-mono text-[var(--text-secondary)]">
            {safeData.length.toLocaleString()} ROW{safeData.length !== 1 ? 'S' : ''} ·{' '}
            {columns.length} COL{columns.length !== 1 ? 'S' : ''}
          </span>
          {isChartable && (
            <div className="flex items-center bg-white/5 border border-[var(--glass-border)] rounded-lg p-0.5">
              <button
                onClick={() => setViewMode('table')}
                className={`px-2.5 py-1 rounded-md text-xs flex items-center gap-1 transition ${
                  viewMode === 'table'
                    ? 'bg-blue-500/20 text-[var(--accent)]'
                    : 'text-[var(--text-secondary)]'
                }`}
              >
                <Table className="w-3.5 h-3.5" /> Table
              </button>
              <button
                onClick={() => setViewMode('chart')}
                className={`px-2.5 py-1 rounded-md text-xs flex items-center gap-1 transition ${
                  viewMode === 'chart'
                    ? 'bg-blue-500/20 text-[var(--accent)]'
                    : 'text-[var(--text-secondary)]'
                }`}
              >
                <BarChart3 className="w-3.5 h-3.5" /> Chart
              </button>
            </div>
          )}
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={downloadCSV}
            className="btn-secondary text-xs py-1.5 px-2.5 flex items-center gap-1"
          >
            <Download className="w-3.5 h-3.5" /> CSV
          </button>
          <button
            onClick={downloadJSON}
            className="btn-secondary text-xs py-1.5 px-2.5 flex items-center gap-1"
          >
            <FileJson className="w-3.5 h-3.5" /> JSON
          </button>
        </div>
      </div>

      {/* Body */}
      <div className="p-4">
        {viewMode === 'table' || !isChartable ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--glass-border)] text-xs font-mono text-[var(--text-muted)]">
                  {columns.map((col) => (
                    <th key={col} className="text-left py-2 px-3 whitespace-nowrap">
                      {col}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {displayData.map((row, idx) => (
                  <tr
                    key={idx}
                    className="border-b border-[var(--glass-border)] last:border-b-0 hover:bg-white/5 transition"
                  >
                    {columns.map((col) => (
                      <td
                        key={col}
                        className="py-2 px-3 text-[var(--text-primary)] whitespace-nowrap"
                      >
                        {formatValue(row[col])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>

            {safeData.length > 12 && (
              <div className="mt-3 text-center">
                <button
                  onClick={() => setShowAllRows(!showAllRows)}
                  className="btn-secondary text-xs py-1.5 inline-flex items-center gap-1.5"
                >
                  {showAllRows ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                  {showAllRows ? 'Show Less' : `Show All ${safeData.length} Rows`}
                </button>
              </div>
            )}
          </div>
        ) : (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <select
                value={chartType}
                onChange={(e) => setChartType(e.target.value)}
                className="input-field py-1 px-2 text-xs w-28"
              >
                <option value="bar">Bar</option>
                <option value="line">Line</option>
                <option value="scatter">Scatter</option>
                <option value="pie">Pie</option>
              </select>
              <select
                value={effectiveX}
                onChange={(e) => setXAxis(e.target.value)}
                className="input-field py-1 px-2 text-xs w-40"
              >
                {columns.map((c) => (
                  <option key={c} value={c}>
                    X: {c}
                  </option>
                ))}
              </select>
              <select
                value={effectiveY}
                onChange={(e) => setYAxis(e.target.value)}
                className="input-field py-1 px-2 text-xs w-40"
              >
                {numericColumns.map((c) => (
                  <option key={c} value={c}>
                    Y: {c}
                  </option>
                ))}
              </select>
            </div>

            <div className="w-full rounded-xl overflow-hidden bg-black/15 border border-[var(--glass-border)]">
              <Plot
                data={plotTrace}
                layout={{
                  autosize: true,
                  height: 320,
                  margin: { t: 28, r: 24, b: 56, l: 56 },
                  paper_bgcolor: 'rgba(0,0,0,0)',
                  plot_bgcolor: 'rgba(0,0,0,0)',
                  font: { color: isDark ? '#CBD5E1' : '#334155', size: 11 },
                  xaxis: {
                    gridcolor: isDark ? 'rgba(255,255,255,0.08)' : 'rgba(15,23,42,0.08)',
                    automargin: true,
                  },
                  yaxis: {
                    gridcolor: isDark ? 'rgba(255,255,255,0.08)' : 'rgba(15,23,42,0.08)',
                    automargin: true,
                  },
                  showlegend: chartType === 'pie',
                }}
                config={{ responsive: true, displaylogo: false }}
                style={{ width: '100%', height: '320px' }}
              />
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

export default ResultsDisplay
