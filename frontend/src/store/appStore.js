import { create } from 'zustand'
import { persist } from 'zustand/middleware'

export const useAppStore = create(
  persist(
    (set, get) => ({
      // Onboarding state
      hasCompletedOnboarding: false,
      telemetryEnabled: false,
      
      // Session state
      currentSessionId: null,
      uploadedFiles: [],
      schema: null,
      
      // Chat state
      messages: [],
      isLoading: false,
      
      // UI state
      sidebarOpen: true,
      currentView: 'upload', // 'upload', 'schema', 'chat', 'results'
      
      // Actions
      completeOnboarding: (telemetryEnabled = false) => set({
        hasCompletedOnboarding: true,
        telemetryEnabled
      }),
      
      setCurrentSession: (sessionId) => set({
        currentSessionId: sessionId
      }),
      
      addUploadedFile: (fileInfo) => set((state) => ({
        uploadedFiles: [...state.uploadedFiles, fileInfo]
      })),
      
      setSchema: (schema) => set({
        schema
      }),
      
      addMessage: (message) => set((state) => ({
        messages: [...state.messages, {
          id: Date.now(),
          timestamp: new Date().toISOString(),
          ...message
        }]
      })),
      
      clearMessages: () => set({
        messages: []
      }),
      
      setLoading: (isLoading) => set({
        isLoading
      }),
      
      setCurrentView: (view) => set({
        currentView: view
      }),
      
      toggleSidebar: () => set((state) => ({
        sidebarOpen: !state.sidebarOpen
      })),
      
      resetSession: () => set({
        currentSessionId: null,
        uploadedFiles: [],
        schema: null,
        messages: [],
        currentView: 'upload'
      })
    }),
    {
      name: 'dataquery-ai-store',
      partialize: (state) => ({
        hasCompletedOnboarding: state.hasCompletedOnboarding,
        telemetryEnabled: state.telemetryEnabled,
        sidebarOpen: state.sidebarOpen
      })
    }
  )
)