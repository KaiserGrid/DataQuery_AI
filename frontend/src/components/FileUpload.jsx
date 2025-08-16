import React, { useCallback, useState } from 'react'
import { useDropzone } from 'react-dropzone'
import { Upload, FileText, AlertCircle, CheckCircle, X } from 'lucide-react'
import { useAppStore } from '../store/appStore'
import { apiService } from '../services/api'

const FileUpload = () => {
  const { 
    currentSessionId, 
    uploadedFiles, 
    addUploadedFile, 
    setCurrentView 
  } = useAppStore()
  
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState(null)

  const onDrop = useCallback(async (acceptedFiles) => {
    if (!currentSessionId) {
      setUploadError('No active session. Please refresh the page.')
      return
    }

    const file = acceptedFiles[0]
    if (!file) return

    // Validate file type
    const validTypes = ['.csv', '.xlsx', '.xls']
    const fileExtension = '.' + file.name.split('.').pop().toLowerCase()
    
    if (!validTypes.includes(fileExtension)) {
      setUploadError('Please upload a CSV or Excel file (.csv, .xlsx, .xls)')
      return
    }

    setUploading(true)
    setUploadError(null)

    try {
      const response = await apiService.uploadFile(currentSessionId, file)
      
      // Add file info to store
      addUploadedFile({
        name: file.name,
        size: file.size,
        type: file.type,
        uploadedAt: new Date().toISOString(),
        tables: response.tables
      })

      // Auto-navigate to schema view
      setTimeout(() => {
        setCurrentView('schema')
      }, 1000)

    } catch (error) {
      console.error('Upload failed:', error)
      setUploadError(error.response?.data?.detail || 'Failed to upload file')
    } finally {
      setUploading(false)
    }
  }, [currentSessionId, addUploadedFile, setCurrentView])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: {
      'text/csv': ['.csv'],
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
      'application/vnd.ms-excel': ['.xls']
    },
    multiple: false,
    disabled: uploading
  })

  const formatFileSize = (bytes) => {
    if (bytes === 0) return '0 Bytes'
    const k = 1024
    const sizes = ['Bytes', 'KB', 'MB', 'GB']
    const i = Math.floor(Math.log(bytes) / Math.log(k))
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i]
  }

  const clearError = () => setUploadError(null)

  return (
    <div className="h-full flex flex-col">
      {/* Header */}
      <div className="bg-white border-b border-gray-200 px-6 py-4">
        <h1 className="text-2xl font-bold text-gray-900">Upload Your Data</h1>
        <p className="text-gray-600 mt-1">
          Upload CSV or Excel files to start analyzing your data with natural language queries
        </p>
      </div>

      {/* Content */}
      <div className="flex-1 p-6 overflow-auto">
        <div className="max-w-4xl mx-auto space-y-6">
          
          {/* Upload Area */}
          <div className="card">
            <div
              {...getRootProps()}
              className={`border-2 border-dashed rounded-lg p-8 text-center cursor-pointer transition-colors ${
                isDragActive
                  ? 'border-primary-400 bg-primary-50'
                  : uploading
                  ? 'border-gray-200 bg-gray-50 cursor-not-allowed'
                  : 'border-gray-300 hover:border-primary-400 hover:bg-primary-50'
              }`}
            >
              <input {...getInputProps()} />
              
              <div className="space-y-4">
                {uploading ? (
                  <>
                    <div className="loading-spinner mx-auto" />
                    <p className="text-gray-600">Uploading and processing your file...</p>
                  </>
                ) : (
                  <>
                    <Upload className="w-12 h-12 text-gray-400 mx-auto" />
                    <div>
                      <p className="text-lg font-medium text-gray-900">
                        {isDragActive ? 'Drop your file here' : 'Drag & drop your file here'}
                      </p>
                      <p className="text-gray-600 mt-1">
                        or click to browse your files
                      </p>
                    </div>
                    <div className="text-sm text-gray-500">
                      Supports CSV, XLSX, and XLS files up to 100MB
                    </div>
                  </>
                )}
              </div>
            </div>

            {/* Error Message */}
            {uploadError && (
              <div className="mt-4 bg-red-50 border border-red-200 rounded-lg p-4">
                <div className="flex items-start space-x-3">
                  <AlertCircle className="w-5 h-5 text-red-500 mt-0.5" />
                  <div className="flex-1">
                    <p className="text-red-800 font-medium">Upload Failed</p>
                    <p className="text-red-700 text-sm mt-1">{uploadError}</p>
                  </div>
                  <button
                    onClick={clearError}
                    className="text-red-500 hover:text-red-700"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* Uploaded Files */}
          {uploadedFiles.length > 0 && (
            <div className="card">
              <h3 className="text-lg font-semibold text-gray-900 mb-4">
                Uploaded Files
              </h3>
              <div className="space-y-3">
                {uploadedFiles.map((file, index) => (
                  <div key={index} className="flex items-center space-x-4 p-4 bg-gray-50 rounded-lg">
                    <FileText className="w-8 h-8 text-primary-600" />
                    <div className="flex-1">
                      <p className="font-medium text-gray-900">{file.name}</p>
                      <p className="text-sm text-gray-600">
                        {formatFileSize(file.size)} • Uploaded {new Date(file.uploadedAt).toLocaleString()}
                      </p>
                      {file.tables && (
                        <p className="text-sm text-primary-600 mt-1">
                          {Object.keys(file.tables).length} table(s) loaded
                        </p>
                      )}
                    </div>
                    <CheckCircle className="w-5 h-5 text-green-500" />
                  </div>
                ))}
              </div>
              
              <div className="mt-4 pt-4 border-t border-gray-200">
                <button
                  onClick={() => setCurrentView('schema')}
                  className="btn-primary"
                >
                  Review Data Schema →
                </button>
              </div>
            </div>
          )}

          {/* Help Section */}
          <div className="card bg-blue-50 border-blue-200">
            <h3 className="text-lg font-semibold text-blue-900 mb-3">
              Getting Started
            </h3>
            <div className="space-y-2 text-sm text-blue-800">
              <p>• Upload CSV or Excel files with your data</p>
              <p>• Review and adjust the detected data schema</p>
              <p>• Ask questions about your data in plain English</p>
              <p>• All processing happens locally on your machine</p>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

export default FileUpload