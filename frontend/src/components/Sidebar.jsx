import React from 'react'
import { 
  Upload, 
  Database, 
  MessageSquare, 
  Settings, 
  Menu,
  X,
  FileText,
  BarChart3
} from 'lucide-react'
import { useAppStore } from '../store/appStore'

const Sidebar = () => {
  const { 
    sidebarOpen, 
    toggleSidebar, 
    currentView, 
    setCurrentView,
    uploadedFiles,
    schema,
    messages
  } = useAppStore()

  const menuItems = [
    {
      id: 'upload',
      label: 'Upload Data',
      icon: Upload,
      enabled: true,
      badge: uploadedFiles.length > 0 ? uploadedFiles.length : null
    },
    {
      id: 'schema',
      label: 'Data Schema',
      icon: Database,
      enabled: uploadedFiles.length > 0,
      badge: schema ? '✓' : null
    },
    {
      id: 'chat',
      label: 'Query Data',
      icon: MessageSquare,
      enabled: schema !== null,
      badge: messages.length > 0 ? messages.length : null
    }
  ]

  if (!sidebarOpen) {
    return (
      <div className="fixed top-4 left-4 z-50">
        <button
          onClick={toggleSidebar}
          className="p-2 bg-white rounded-lg shadow-md hover:shadow-lg transition-shadow"
        >
          <Menu className="w-5 h-5 text-gray-600" />
        </button>
      </div>
    )
  }

  return (
    <>
      {/* Overlay for mobile */}
      <div 
        className="fixed inset-0 bg-black bg-opacity-50 z-40 lg:hidden"
        onClick={toggleSidebar}
      />
      
      {/* Sidebar */}
      <div className="fixed left-0 top-0 h-full w-64 bg-white border-r border-gray-200 z-50 flex flex-col">
        {/* Header */}
        <div className="flex items-center justify-between p-4 border-b border-gray-200">
          <div className="flex items-center space-x-2">
            <BarChart3 className="w-6 h-6 text-primary-600" />
            <span className="font-semibold text-gray-900">DataQuery AI</span>
          </div>
          <button
            onClick={toggleSidebar}
            className="p-1 hover:bg-gray-100 rounded"
          >
            <X className="w-4 h-4 text-gray-500" />
          </button>
        </div>

        {/* Navigation */}
        <nav className="flex-1 p-4">
          <div className="space-y-2">
            {menuItems.map((item) => {
              const Icon = item.icon
              const isActive = currentView === item.id
              const isEnabled = item.enabled

              return (
                <button
                  key={item.id}
                  onClick={() => isEnabled && setCurrentView(item.id)}
                  disabled={!isEnabled}
                  className={`w-full flex items-center justify-between p-3 rounded-lg text-left transition-colors ${
                    isActive
                      ? 'bg-primary-50 text-primary-700 border border-primary-200'
                      : isEnabled
                      ? 'hover:bg-gray-50 text-gray-700'
                      : 'text-gray-400 cursor-not-allowed'
                  }`}
                >
                  <div className="flex items-center space-x-3">
                    <Icon className="w-5 h-5" />
                    <span className="font-medium">{item.label}</span>
                  </div>
                  {item.badge && (
                    <span className={`px-2 py-1 text-xs rounded-full ${
                      isActive
                        ? 'bg-primary-100 text-primary-700'
                        : 'bg-gray-100 text-gray-600'
                    }`}>
                      {item.badge}
                    </span>
                  )}
                </button>
              )
            })}
          </div>
        </nav>

        {/* Footer */}
        <div className="p-4 border-t border-gray-200">
          <div className="text-xs text-gray-500 space-y-1">
            <div className="flex items-center space-x-2">
              <div className="w-2 h-2 bg-green-400 rounded-full"></div>
              <span>Local Processing Active</span>
            </div>
            <div>All data stays on your machine</div>
          </div>
        </div>
      </div>
    </>
  )
}

export default Sidebar