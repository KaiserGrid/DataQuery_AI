import React, { useState, useRef, useEffect } from 'react'
import { Send, User, Bot, AlertCircle, Database, Copy, Download } from 'lucide-react'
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
    schema
  } = useAppStore()
  
  const [inputValue, setInputValue] = useState('')
  const messagesEndRef = useRef(null)
  const inputRef = useRef(null)

  useEffect(() => {
    scrollToBottom()
  }, [messages])

  useEffect(() => {
    // Focus input when component mounts
    if (inputRef.current) {
      inputRef.current.focus()
    }
  }, [])

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!inputValue.trim() || isLoading || !currentSessionId) return

    const userMessage = {
      type: 'user',
      content: inputValue.trim()
    }

    addMessage(userMessage)
    setInputValue('')
    setLoading(true)

    try {
      const response = await apiService.executeQuery(currentSessionId, inputValue.trim())
      
      if (response.success) {
        addMessage({
          type: 'assistant',
          content: 'Here are the results for your query:',
          data: response.data,
          sqlQuery: response.sql_query,
          rowCount: response.row_count
        })
      } else {
        addMessage({
          type: 'error',
          content: response.error || 'Failed to execute query'
        })
      }
    } catch (error) {
      console.error('Query failed:', error)
      addMessage({
        type: 'error',
        content: error.response?.data?.detail || 'Failed to process your query'
      })
    } finally {
      setLoading(false)
    }
  }

  const handleSuggestedQuery = (query) => {
    setInputValue(query)
    if (inputRef.current) {
      inputRef.current.focus()
    }
  }

  const copyToClipboard = (text) => {
    navigator.clipboard.writeText(text)
  }

  const getSuggestedQueries = () => {
    if (!schema) return []
    
    const suggestions = []
    Object.values(schema).forEach(table => {
      if (table.suggested_queries) {
        suggestions.push(...table.suggested_queries)
      }
    })
    return suggestions.slice(0, 6) // Limit to 6 suggestions
  }

  const renderMessage = (message) => {
    switch (message.type) {
      case 'user':
        return (
          <div className="flex items-start space-x-3">
            <div className="w-8 h-8 bg-primary-600 rounded-full flex items-center justify-center">
              <User className="w-4 h-4 text-white" />
            </div>
            <div className="flex-1 bg-primary-50 rounded-lg p-4">
              <p className="text-gray-900">{message.content}</p>
            </div>
          </div>
        )

      case 'assistant':
        return (
          <div className="flex items-start space-x-3">
            <div className="w-8 h-8 bg-gray-600 rounded-full flex items-center justify-center">
              <Bot className="w-4 h-4 text-white" />
            </div>
            <div className="flex-1 space-y-3">
              <div className="bg-gray-50 rounded-lg p-4">
                <p className="text-gray-900 mb-3">{message.content}</p>
                
                {message.sqlQuery && (
                  <div className="bg-gray-800 rounded-lg p-3 mb-3">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-xs text-gray-300 font-medium">Generated SQL</span>
                      <button
                        onClick={() => copyToClipboard(message.sqlQuery)}
                        className="text-gray-400 hover:text-gray-200"
                      >
                        <Copy className="w-4 h-4" />
                      </button>
                    </div>
                    <code className="text-sm text-green-400 font-mono">
                      {message.sqlQuery}
                    </code>
                  </div>
                )}
                
                {message.rowCount !== undefined && (
                  <p className="text-sm text-gray-600 mb-3">
                    Found {message.rowCount} result{message.rowCount !== 1 ? 's' : ''}
                  </p>
                )}
              </div>
              
              {message.data && (
                <ResultsDisplay data={message.data} />
              )}
            </div>
          </div>
        )

      case 'error':
        return (
          <div className="flex items-start space-x-3">
            <div className="w-8 h-8 bg-red-500 rounded-full flex items-center justify-center">
              <AlertCircle className="w-4 h-4 text-white" />
            </div>
            <div className="flex-1 bg-red-50 border border-red-200 rounded-lg p-4">
              <p className="text-red-800">{message.content}</p>
            </div>
          </div>
        )

      default:
        return null
    }
  }

  if (!schema) {
    return (
      <div className="h-full flex items-center justify-center">
        <div className="text-center">
          <Database className="w-12 h-12 text-gray-400 mx-auto mb-4" />
          <h3 className="text-lg font-semibold text-gray-900 mb-2">
            No Data Loaded
          </h3>
          <p className="text-gray-600">
            Please upload and configure your data first
          </p>
        </div>
      </div>
    )
  }

  const suggestedQueries = getSuggestedQueries()

  return (
    <div className="h-full flex flex-col">
      {/* Header */}
      <div className="bg-white border-b border-gray-200 px-6 py-4">
        <h1 className="text-2xl font-bold text-gray-900">Query Your Data</h1>
        <p className="text-gray-600 mt-1">
          Ask questions about your data in natural language
        </p>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-auto p-6">
        <div className="max-w-4xl mx-auto space-y-6">
          
          {/* Welcome Message */}
          {messages.length === 0 && (
            <div className="text-center py-8">
              <Bot className="w-16 h-16 text-gray-400 mx-auto mb-4" />
              <h3 className="text-lg font-semibold text-gray-900 mb-2">
                Ready to analyze your data!
              </h3>
              <p className="text-gray-600 mb-6">
                Ask me anything about your data. I'll convert your questions into SQL queries and show you the results.
              </p>
              
              {/* Suggested Queries */}
              {suggestedQueries.length > 0 && (
                <div className="max-w-2xl mx-auto">
                  <h4 className="text-sm font-medium text-gray-700 mb-3">
                    Try these example queries:
                  </h4>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {suggestedQueries.map((query, index) => (
                      <button
                        key={index}
                        onClick={() => handleSuggestedQuery(query)}
                        className="text-left p-3 bg-blue-50 hover:bg-blue-100 border border-blue-200 rounded-lg transition-colors"
                      >
                        <p className="text-sm text-blue-800">{query}</p>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Message History */}
          {messages.map((message) => (
            <div key={message.id}>
              {renderMessage(message)}
            </div>
          ))}

          {/* Loading Indicator */}
          {isLoading && (
            <div className="flex items-start space-x-3">
              <div className="w-8 h-8 bg-gray-600 rounded-full flex items-center justify-center">
                <Bot className="w-4 h-4 text-white" />
              </div>
              <div className="flex-1 bg-gray-50 rounded-lg p-4">
                <div className="flex items-center space-x-2">
                  <div className="loading-spinner" />
                  <span className="text-gray-600">Processing your query...</span>
                </div>
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>
      </div>

      {/* Input Form */}
      <div className="bg-white border-t border-gray-200 p-6">
        <div className="max-w-4xl mx-auto">
          <form onSubmit={handleSubmit} className="flex space-x-4">
            <div className="flex-1">
              <input
                ref={inputRef}
                type="text"
                value={inputValue}
                onChange={(e) => setInputValue(e.target.value)}
                placeholder="Ask a question about your data..."
                disabled={isLoading}
                className="input-field"
              />
            </div>
            <button
              type="submit"
              disabled={!inputValue.trim() || isLoading}
              className="btn-primary disabled:opacity-50 disabled:cursor-not-allowed flex items-center space-x-2"
            >
              <Send className="w-4 h-4" />
              <span>Send</span>
            </button>
          </form>
          
          <div className="mt-2 text-xs text-gray-500">
            Press Enter to send • All processing happens locally on your machine
          </div>
        </div>
      </div>
    </div>
  )
}

export default ChatInterface