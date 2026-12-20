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
    setSchema,
    setRelationships,
    setCurrentView,
  } = useAppStore()

  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState(null)

  const onDrop = useCallback(
    async (acceptedFiles) => {
      if (!currentSessionId) {
        setUploadError('No active session. Click Reset or wait for backend startup.')
        return
      }
      if (!acceptedFiles.length) return

      setUploading(true)
      setUploadError(null)

      try {
        for (const file of acceptedFiles) {
          const validTypes = ['.csv', '.xlsx', '.xls']
          const ext = '.' + file.name.split('.').pop().toLowerCase()
          if (!validTypes.includes(ext)) {
            throw new Error(`Unsupported file "${file.name}". Use .csv, .xlsx, or .xls.`)
          }
          const response = await apiService.uploadFile(currentSessionId, file)
          addUploadedFile({
            name: file.name,
            size: file.size,
            type: file.type,
            uploadedAt: new Date().toISOString(),
            tables: response.tables,
          })
        }

        // Refresh schema immediately so SchemaEditor never shows stale tables
        const schemaResp = await apiService.getSchema(currentSessionId)
        if (schemaResp.success) {
          setSchema(schemaResp.schema)
          setRelationships(schemaResp.relationships || [])
        }
        setCurrentView('schema')
      } catch (error) {
        console.error('Upload failed:', error)
        setUploadError(
          error.response?.data?.detail || error.message || 'Failed to upload file'
        )
      } finally {
        setUploading(false)
      }
    },
    [currentSessionId, addUploadedFile, setSchema, setRelationships, setCurrentView]
  )

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: {
      'text/csv': ['.csv'],
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
      'application/vnd.ms-excel': ['.xls'],
    },
    multiple: true,
    disabled: uploading,
  })

  const formatFileSize = (bytes) => {
    if (!bytes) return '0 Bytes'
    const k = 1024
    const sizes = ['Bytes', 'KB', 'MB', 'GB']
    const i = Math.floor(Math.log(bytes) / Math.log(k))
    return `${parseFloat((bytes / Math.pow(k, i)).toFixed(2))} ${sizes[i]}`
  }

  return (
    <div className="h-full flex flex-col">
      <div className="glass-surface border-b border-[var(--glass-border)] px-6 py-4">
        <h1 className="text-xl font-semibold tracking-tight">Upload Data</h1>
        <p className="text-sm text-[var(--text-secondary)] mt-0.5">
          Drop one or more CSV / Excel files to materialize them into local DuckDB tables
        </p>
      </div>

      <div className="flex-1 p-6 overflow-auto">
        <div className="max-w-4xl mx-auto space-y-6">
          <div className="card">
            <div
              {...getRootProps()}
              className={`border-2 border-dashed rounded-2xl p-10 text-center cursor-pointer transition-all ${
                isDragActive
                  ? 'border-blue-500 bg-blue-500/10'
                  : uploading
                  ? 'border-[var(--glass-border)] opacity-60 cursor-not-allowed'
                  : 'border-[var(--glass-border-strong)] hover:border-blue-500/70 hover:bg-blue-500/5'
              }`}
            >
              <input {...getInputProps()} />
              <div className="space-y-3">
                {uploading ? (
                  <>
                    <div className="loading-spinner mx-auto" />
                    <p className="text-[var(--text-secondary)] text-sm">
                      Materializing tables into DuckDB...
                    </p>
                  </>
                ) : (
                  <>
                    <div className="w-14 h-14 mx-auto rounded-2xl bg-blue-500/15 border border-blue-500/30 flex items-center justify-center">
                      <Upload className="w-6 h-6 text-[var(--accent)]" />
                    </div>
                    <div>
                      <p className="text-lg font-medium">
                        {isDragActive
                          ? 'Drop files to load'
                          : 'Drag & drop CSV or Excel files'}
                      </p>
                      <p className="text-sm text-[var(--text-secondary)] mt-1">
                        or click to browse • multiple files supported for JOIN queries
                      </p>
                    </div>
                    <div className="text-xs font-mono text-[var(--text-muted)]">
                      .CSV · .XLSX · .XLS · 100% LOCAL
                    </div>
                  </>
                )}
              </div>
            </div>

            {uploadError && (
              <div className="mt-4 bg-red-500/10 border border-red-500/30 rounded-xl p-4 flex items-start gap-3">
                <AlertCircle className="w-5 h-5 text-red-400 mt-0.5 shrink-0" />
                <div className="flex-1 text-sm">
                  <p className="font-medium text-red-400">Upload Failed</p>
                  <p className="text-[var(--text-secondary)] mt-0.5">{uploadError}</p>
                </div>
                <button
                  onClick={() => setUploadError(null)}
                  className="text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            )}
          </div>

          {uploadedFiles.length > 0 && (
            <div className="card space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-base font-semibold">Loaded Files</h3>
                <button
                  onClick={() => setCurrentView('schema')}
                  className="btn-primary text-sm"
                >
                  Review Schema →
                </button>
              </div>
              <div className="space-y-2.5">
                {uploadedFiles.map((file, idx) => (
                  <div
                    key={`${file.name}-${idx}`}
                    className="flex items-center gap-4 p-3.5 rounded-xl bg-white/5 border border-[var(--glass-border)]"
                  >
                    <FileText className="w-6 h-6 text-[var(--accent)] shrink-0" />
                    <div className="flex-1 min-w-0">
                      <p className="font-medium text-sm truncate">{file.name}</p>
                      <p className="text-xs text-[var(--text-secondary)]">
                        {formatFileSize(file.size)} •{' '}
                        {Object.keys(file.tables || {}).join(', ')}
                      </p>
                    </div>
                    <CheckCircle className="w-4 h-4 text-emerald-400 shrink-0" />
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

export default FileUpload
