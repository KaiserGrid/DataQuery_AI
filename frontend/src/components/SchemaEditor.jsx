import React, { useEffect, useState } from 'react'
import { Database, Edit3, Check, X, AlertCircle, ArrowRight } from 'lucide-react'
import { useAppStore } from '../store/appStore'
import { apiService } from '../services/api'

const SchemaEditor = () => {
  const { 
    currentSessionId, 
    schema, 
    setSchema, 
    setCurrentView 
  } = useAppStore()
  
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [editingColumn, setEditingColumn] = useState(null)

  useEffect(() => {
    if (currentSessionId && !schema) {
      loadSchema()
    }
  }, [currentSessionId, schema])

  const loadSchema = async () => {
    setLoading(true)
    setError(null)
    
    try {
      const response = await apiService.getSchema(currentSessionId)
      if (response.success) {
        setSchema(response.schema)
      } else {
        setError(response.error || 'Failed to load schema')
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to load schema')
    } finally {
      setLoading(false)
    }
  }

  const dataTypes = [
    'text',
    'numeric',
    'datetime',
    'categorical',
    'identifier',
    'email',
    'phone',
    'address',
    'general'
  ]

  const getTypeColor = (type) => {
    const colors = {
      text: 'bg-blue-100 text-blue-800',
      numeric: 'bg-green-100 text-green-800',
      datetime: 'bg-purple-100 text-purple-800',
      categorical: 'bg-orange-100 text-orange-800',
      identifier: 'bg-gray-100 text-gray-800',
      email: 'bg-pink-100 text-pink-800',
      phone: 'bg-indigo-100 text-indigo-800',
      address: 'bg-yellow-100 text-yellow-800',
      general: 'bg-gray-100 text-gray-600'
    }
    return colors[type] || colors.general
  }

  const updateColumnType = (tableName, columnName, newType) => {
    setSchema(prevSchema => ({
      ...prevSchema,
      [tableName]: {
        ...prevSchema[tableName],
        columns: prevSchema[tableName].columns.map(col =>
          col.name === columnName
            ? { ...col, semantic_type: newType }
            : col
        )
      }
    }))
    setEditingColumn(null)
  }

  const proceedToChat = () => {
    setCurrentView('chat')
  }

  if (loading) {
    return (
      <div className="h-full flex items-center justify-center">
        <div className="text-center">
          <div className="loading-spinner mx-auto mb-4" />
          <p className="text-gray-600">Loading data schema...</p>
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="h-full flex items-center justify-center">
        <div className="text-center max-w-md">
          <AlertCircle className="w-12 h-12 text-red-500 mx-auto mb-4" />
          <h3 className="text-lg font-semibold text-gray-900 mb-2">
            Failed to Load Schema
          </h3>
          <p className="text-gray-600 mb-4">{error}</p>
          <button onClick={loadSchema} className="btn-primary">
            Try Again
          </button>
        </div>
      </div>
    )
  }

  if (!schema) {
    return (
      <div className="h-full flex items-center justify-center">
        <div className="text-center">
          <Database className="w-12 h-12 text-gray-400 mx-auto mb-4" />
          <p className="text-gray-600">No schema data available</p>
        </div>
      </div>
    )
  }

  return (
    <div className="h-full flex flex-col">
      {/* Header */}
      <div className="bg-white border-b border-gray-200 px-6 py-4">
        <h1 className="text-2xl font-bold text-gray-900">Data Schema</h1>
        <p className="text-gray-600 mt-1">
          Review and adjust how your data is interpreted
        </p>
      </div>

      {/* Content */}
      <div className="flex-1 p-6 overflow-auto">
        <div className="max-w-6xl mx-auto space-y-6">
          
          {Object.entries(schema).map(([tableName, tableInfo]) => (
            <div key={tableName} className="card">
              <div className="flex items-center justify-between mb-6">
                <div>
                  <h3 className="text-xl font-semibold text-gray-900 capitalize">
                    {tableName.replace(/_/g, ' ')}
                  </h3>
                  <p className="text-gray-600">
                    {tableInfo.columns.length} columns
                  </p>
                </div>
              </div>

              {/* Columns Table */}
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead>
                    <tr className="border-b border-gray-200">
                      <th className="text-left py-3 px-4 font-medium text-gray-900">
                        Column Name
                      </th>
                      <th className="text-left py-3 px-4 font-medium text-gray-900">
                        Data Type
                      </th>
                      <th className="text-left py-3 px-4 font-medium text-gray-900">
                        Semantic Type
                      </th>
                      <th className="text-left py-3 px-4 font-medium text-gray-900">
                        Description
                      </th>
                      <th className="text-left py-3 px-4 font-medium text-gray-900">
                        Actions
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {tableInfo.columns.map((column, index) => (
                      <tr key={column.name} className="border-b border-gray-100">
                        <td className="py-3 px-4">
                          <div className="flex items-center space-x-2">
                            <span className="font-medium text-gray-900">
                              {column.name}
                            </span>
                            {column.is_primary_key && (
                              <span className="px-2 py-1 text-xs bg-yellow-100 text-yellow-800 rounded">
                                PK
                              </span>
                            )}
                            {column.is_foreign_key && (
                              <span className="px-2 py-1 text-xs bg-blue-100 text-blue-800 rounded">
                                FK
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="py-3 px-4">
                          <span className="text-sm text-gray-600 font-mono">
                            {column.type}
                          </span>
                        </td>
                        <td className="py-3 px-4">
                          {editingColumn === `${tableName}.${column.name}` ? (
                            <div className="flex items-center space-x-2">
                              <select
                                value={column.semantic_type}
                                onChange={(e) => updateColumnType(tableName, column.name, e.target.value)}
                                className="text-sm border border-gray-300 rounded px-2 py-1"
                              >
                                {dataTypes.map(type => (
                                  <option key={type} value={type}>
                                    {type}
                                  </option>
                                ))}
                              </select>
                              <button
                                onClick={() => setEditingColumn(null)}
                                className="text-gray-500 hover:text-gray-700"
                              >
                                <Check className="w-4 h-4" />
                              </button>
                            </div>
                          ) : (
                            <span className={`px-2 py-1 text-xs rounded-full ${getTypeColor(column.semantic_type)}`}>
                              {column.semantic_type}
                            </span>
                          )}
                        </td>
                        <td className="py-3 px-4 text-sm text-gray-600">
                          {column.description}
                        </td>
                        <td className="py-3 px-4">
                          {editingColumn !== `${tableName}.${column.name}` && (
                            <button
                              onClick={() => setEditingColumn(`${tableName}.${column.name}`)}
                              className="text-gray-500 hover:text-gray-700"
                            >
                              <Edit3 className="w-4 h-4" />
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Sample Data */}
              {tableInfo.sample_data && tableInfo.sample_data.length > 0 && (
                <div className="mt-6">
                  <h4 className="font-medium text-gray-900 mb-3">Sample Data</h4>
                  <div className="overflow-x-auto bg-gray-50 rounded-lg p-4">
                    <table className="w-full text-sm">
                      <thead>
                        <tr>
                          {Object.keys(tableInfo.sample_data[0]).map(key => (
                            <th key={key} className="text-left py-2 px-3 font-medium text-gray-700">
                              {key}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {tableInfo.sample_data.slice(0, 3).map((row, index) => (
                          <tr key={index} className="border-t border-gray-200">
                            {Object.values(row).map((value, cellIndex) => (
                              <td key={cellIndex} className="py-2 px-3 text-gray-600">
                                {value !== null ? String(value) : 'null'}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* Suggested Queries */}
              {tableInfo.suggested_queries && tableInfo.suggested_queries.length > 0 && (
                <div className="mt-6">
                  <h4 className="font-medium text-gray-900 mb-3">Suggested Queries</h4>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {tableInfo.suggested_queries.map((query, index) => (
                      <div key={index} className="bg-blue-50 border border-blue-200 rounded-lg p-3">
                        <p className="text-sm text-blue-800">{query}</p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ))}

          {/* Action Buttons */}
          <div className="flex justify-between items-center pt-6">
            <button
              onClick={() => setCurrentView('upload')}
              className="btn-secondary"
            >
              ← Back to Upload
            </button>
            <button
              onClick={proceedToChat}
              className="btn-primary flex items-center space-x-2"
            >
              <span>Start Querying Data</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

export default SchemaEditor