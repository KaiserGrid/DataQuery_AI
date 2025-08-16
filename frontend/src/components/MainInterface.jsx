import React, { useEffect } from 'react'
import { useAppStore } from '../store/appStore'
import Sidebar from './Sidebar'
import FileUpload from './FileUpload'
import SchemaEditor from './SchemaEditor'
import ChatInterface from './ChatInterface'
import { apiService } from '../services/api'

const MainInterface = () => {
  const { 
    currentView, 
    currentSessionId, 
    setCurrentSession,
    sidebarOpen 
  } = useAppStore()

  useEffect(() => {
    // Create a session when the app starts
    if (!currentSessionId) {
      createNewSession()
    }
  }, [currentSessionId])

  const createNewSession = async () => {
    try {
      const response = await apiService.createSession()
      setCurrentSession(response.session_id)
    } catch (error) {
      console.error('Failed to create session:', error)
    }
  }

  const renderMainContent = () => {
    switch (currentView) {
      case 'upload':
        return <FileUpload />
      case 'schema':
        return <SchemaEditor />
      case 'chat':
        return <ChatInterface />
      default:
        return <FileUpload />
    }
  }

  return (
    <div className="flex h-screen bg-gray-50">
      <Sidebar />
      <main className={`flex-1 transition-all duration-300 ${sidebarOpen ? 'ml-64' : 'ml-0'}`}>
        <div className="h-full overflow-hidden">
          {renderMainContent()}
        </div>
      </main>
    </div>
  )
}

export default MainInterface