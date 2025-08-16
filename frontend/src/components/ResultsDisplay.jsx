import React, { useState, useMemo } from 'react'
import { Download, BarChart3, Table, Eye, EyeOff } from 'lucide-react'

const ResultsDisplay = ({ data }) => {
  const [viewMode, setViewMode] = useState('table') // 'table' or 'chart'
  const [showAllRows, setShowAllRows] = useState(false)
  
  if (!data || data.length === 0) {
    return (
      <div className="bg-gray-50 border border-gray-200 rounded-lg p-8 text-center">
        <p className="text-gray-600">No data to display</p>
      </div>
    )
  }

  const columns = Object.keys(data[0])
  const displayData = showAllRows ? data : data.slice(0, 10)
  
  // Detect if data is suitable for charting
  const isChartable = useMemo(() => {
    if (data.length < 2) return false
    
    // Check if we have at least one numeric column
    const hasNumericColumn = columns.some(col => {
      return data.some(row => {
        const value = row[col]
        return typeof value === 'number' || (!isNaN(parseFloat(value)) && isFinite(value))
      })
    })
    
    return hasNumericColumn && data.length <= 100 // Reasonable limit for charts
  }, [data, columns])

  const downloadCSV = () => {
    const csvContent = [
      columns.join(','),
      ...data.map(row => 
        columns.map(col => {
          const value = row[col]
          // Escape commas and quotes in CSV
          if (typeof value === 'string' && (value.includes(',') || value.includes('"'))) {
            return `"${value.replace(/"/g, '""')}"`
          }
          return value
        }).join(',')
      )
    ].join('\n')
    
    const blob = new Blob([csvContent], { type: 'text/csv' })
    const url = window.URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `query_results_${new Date().toISOString().slice(0, 10)}.csv`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    window.URL.revokeObjectURL(url)
  }

  const formatValue = (value) => {
    if (value === null || value === undefined) {
      return <span className="text-gray-400 italic">null</span>
    }
    
    if (typeof value === 'number') {
      return value.toLocaleString()
    }
    
    if (typeof value === 'string' && value.length > 50) {
      return (
        <span title={value}>
          {value.substring(0, 47)}...
        </span>
      )
    }
    
    return String(value)
  }

  const renderTable = () => (
    <div className="overflow-x-auto">
      <table className="w-full">
        <thead>
          <tr className="bg-gray-50 border-b border-gray-200">
            {columns.map(col => (
              <th key={col} className="text-left py-3 px-4 font-medium text-gray-900">
                {col}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {displayData.map((row, index) => (
            <tr key={index} className="border-b border-gray-100 hover:bg-gray-50">
              {columns.map(col => (
                <td key={col} className="py-3 px-4 text-sm text-gray-700">
                  {formatValue(row[col])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      
      {data.length > 10 && (
        <div className="mt-4 text-center">
          <button
            onClick={() => setShowAllRows(!showAllRows)}
            className="btn-secondary flex items-center space-x-2 mx-auto"
          >
            {showAllRows ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
            <span>
              {showAllRows ? 'Show Less' : `Show All ${data.length} Rows`}
            </span>
          </button>
        </div>
      )}
    </div>
  )

  const renderChart = () => {
    // Simple bar chart for demonstration
    // In production, you'd use a proper charting library like Plotly.js
    const numericColumns = columns.filter(col => {
      return data.some(row => {
        const value = row[col]
        return typeof value === 'number' || (!isNaN(parseFloat(value)) && isFinite(value))
      })
    })

    if (numericColumns.length === 0) {
      return (
        <div className="text-center py-8">
          <p className="text-gray-600">No numeric data available for charting</p>
        </div>
      )
    }

    // Simple visualization - just show the first numeric column
    const chartColumn = numericColumns[0]
    const chartData = data.slice(0, 20).map((row, index) => ({
      label: row[columns[0]] || `Row ${index + 1}`,
      value: parseFloat(row[chartColumn]) || 0
    }))

    const maxValue = Math.max(...chartData.map(d => d.value))

    return (
      <div className="space-y-4">
        <h4 className="font-medium text-gray-900">
          {chartColumn} by {columns[0]}
        </h4>
        <div className="space-y-2">
          {chartData.map((item, index) => (
            <div key={index} className="flex items-center space-x-3">
              <div className="w-24 text-sm text-gray-600 truncate">
                {item.label}
              </div>
              <div className="flex-1 bg-gray-200 rounded-full h-6 relative">
                <div
                  className="bg-primary-600 h-6 rounded-full flex items-center justify-end pr-2"
                  style={{ width: `${(item.value / maxValue) * 100}%` }}
                >
                  <span className="text-xs text-white font-medium">
                    {item.value.toLocaleString()}
                  </span>
                </div>
              </div>
            </div>
          ))}
        </div>
        {data.length > 20 && (
          <p className="text-sm text-gray-600">
            Showing first 20 rows. Switch to table view to see all data.
          </p>
        )}
      </div>
    )
  }

  return (
    <div className="bg-white border border-gray-200 rounded-lg">
      {/* Header */}
      <div className="flex items-center justify-between p-4 border-b border-gray-200">
        <div className="flex items-center space-x-4">
          <h4 className="font-medium text-gray-900">
            Results ({data.length} row{data.length !== 1 ? 's' : ''})
          </h4>
          
          {isChartable && (
            <div className="flex items-center space-x-1 bg-gray-100 rounded-lg p-1">
              <button
                onClick={() => setViewMode('table')}
                className={`px-3 py-1 text-sm rounded ${
                  viewMode === 'table'
                    ? 'bg-white text-gray-900 shadow-sm'
                    : 'text-gray-600 hover:text-gray-900'
                }`}
              >
                <Table className="w-4 h-4" />
              </button>
              <button
                onClick={() => setViewMode('chart')}
                className={`px-3 py-1 text-sm rounded ${
                  viewMode === 'chart'
                    ? 'bg-white text-gray-900 shadow-sm'
                    : 'text-gray-600 hover:text-gray-900'
                }`}
              >
                <BarChart3 className="w-4 h-4" />
              </button>
            </div>
          )}
        </div>
        
        <button
          onClick={downloadCSV}
          className="btn-secondary flex items-center space-x-2"
        >
          <Download className="w-4 h-4" />
          <span>Export CSV</span>
        </button>
      </div>

      {/* Content */}
      <div className="p-4">
        {viewMode === 'table' ? renderTable() : renderChart()}
      </div>
    </div>
  )
}

export default ResultsDisplay