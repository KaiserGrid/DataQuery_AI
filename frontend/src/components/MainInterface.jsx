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
    setEngineStatus,
    sidebarOpen,
  } = useAppStore()

  useEffect(() => {
    if (!currentSessionId) {
      apiService
        .createSession()
        .then((res) => setCurrentSession(res.session_id))
        .catch((err) => console.error('Failed to create session:', err))
    }
    apiService
      .getEngineStatus()
      .then((res) => setEngineStatus(res))
      .catch(() => setEngineStatus(null))
  }, [currentSessionId, setCurrentSession, setEngineStatus])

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
    <div className="flex h-screen liquid-canvas text-[var(--text-primary)]">
      <Sidebar />
      <main
        className={`flex-1 transition-all duration-300 ${
          sidebarOpen ? 'ml-64' : 'ml-0'
        }`}
      >
        <div className="h-full overflow-hidden">{renderMainContent()}</div>
      </main>
    </div>
  )
}

export default MainInterface
