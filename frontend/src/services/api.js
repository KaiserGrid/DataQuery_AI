import axios from 'axios'

const API_BASE_URL = 'http://127.0.0.1:8000'

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json'
  }
})

// Request interceptor for logging
api.interceptors.request.use(
  (config) => {
    console.log(`API Request: ${config.method?.toUpperCase()} ${config.url}`)
    return config
  },
  (error) => {
    console.error('API Request Error:', error)
    return Promise.reject(error)
  }
)

// Response interceptor for error handling
api.interceptors.response.use(
  (response) => {
    console.log(`API Response: ${response.status} ${response.config.url}`)
    return response
  },
  (error) => {
    console.error('API Response Error:', error.response?.data || error.message)
    return Promise.reject(error)
  }
)

export const apiService = {
  // Health check
  async healthCheck() {
    const response = await api.get('/health')
    return response.data
  },

  // Session management
  async createSession() {
    const response = await api.post('/sessions')
    return response.data
  },

  async deleteSession(sessionId) {
    const response = await api.delete(`/sessions/${sessionId}`)
    return response.data
  },

  // File upload
  async uploadFile(sessionId, file) {
    const formData = new FormData()
    formData.append('file', file)

    const response = await api.post(`/sessions/${sessionId}/upload`, formData, {
      headers: {
        'Content-Type': 'multipart/form-data'
      }
    })
    return response.data
  },

  // Schema operations
  async getSchema(sessionId) {
    const response = await api.get(`/sessions/${sessionId}/schema`)
    // Handle the renamed field from backend
    if (response.data.success && response.data.data_schema) {
      return {
        ...response.data,
        schema: response.data.data_schema
      }
    }
    return response.data
  },

  // Query execution
  async executeQuery(sessionId, query) {
    const response = await api.post(`/sessions/${sessionId}/query`, {
      session_id: sessionId,
      query
    })
    return response.data
  }
}

export default api