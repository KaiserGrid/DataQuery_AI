import axios from 'axios'

const API_BASE_URL = 'http://127.0.0.1:8000'

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 45000,
  headers: {
    'Content-Type': 'application/json',
  },
})

export const apiService = {
  async healthCheck() {
    const response = await api.get('/health')
    return response.data
  },

  async getEngineStatus() {
    const response = await api.get('/engine/status')
    return response.data
  },

  async createSession() {
    const response = await api.post('/sessions')
    return response.data
  },

  async deleteSession(sessionId) {
    const response = await api.delete(`/sessions/${sessionId}`)
    return response.data
  },

  async uploadFile(sessionId, file, replace = false) {
    const formData = new FormData()
    formData.append('file', file)
    const response = await api.post(
      `/sessions/${sessionId}/upload?replace=${replace ? 'true' : 'false'}`,
      formData,
      { headers: { 'Content-Type': 'multipart/form-data' } }
    )
    return response.data
  },

  async getSchema(sessionId) {
    const response = await api.get(`/sessions/${sessionId}/schema`)
    if (response.data.success && response.data.data_schema) {
      return {
        ...response.data,
        schema: response.data.data_schema,
        relationships: response.data.relationships || [],
      }
    }
    return response.data
  },

  async saveSchemaOverrides(sessionId, schemaOverrides) {
    const response = await api.put(`/sessions/${sessionId}/schema`, {
      schema_overrides: schemaOverrides,
    })
    return response.data
  },

  async deleteTable(sessionId, tableName) {
    const response = await api.delete(
      `/sessions/${sessionId}/tables/${encodeURIComponent(tableName)}`
    )
    return response.data
  },

  async executeQuery(sessionId, query, sqlOverride = null) {
    const payload = { session_id: sessionId, query }
    if (sqlOverride) payload.sql_override = sqlOverride
    const response = await api.post(`/sessions/${sessionId}/query`, payload)
    return response.data
  },

  async executeSql(sessionId, sql) {
    const response = await api.post(`/sessions/${sessionId}/sql`, { sql })
    return response.data
  },
}

export default api
