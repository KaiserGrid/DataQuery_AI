import { create } from 'zustand'
import { persist } from 'zustand/middleware'

export const useAppStore = create(
  persist(
    (set) => ({
      // Onboarding & preferences
      hasCompletedOnboarding: false,
      telemetryEnabled: false,
      theme: 'dark',

      // Session state
      currentSessionId: null,
      uploadedFiles: [],
      schema: null,
      relationships: [],
      engineStatus: null,

      // Chat state
      messages: [],
      isLoading: false,

      // UI state
      sidebarOpen: true,
      currentView: 'upload', // 'upload' | 'schema' | 'chat'

      completeOnboarding: (telemetryEnabled = false) =>
        set({ hasCompletedOnboarding: true, telemetryEnabled }),

      toggleTheme: () =>
        set((state) => ({ theme: state.theme === 'dark' ? 'light' : 'dark' })),

      setCurrentSession: (sessionId) => set({ currentSessionId: sessionId }),

      setEngineStatus: (engineStatus) => set({ engineStatus }),

      addUploadedFile: (fileInfo) =>
        set((state) => ({ uploadedFiles: [...state.uploadedFiles, fileInfo] })),

      // Supports both plain value and functional updater (prev => next)
      setSchema: (schemaOrUpdater) =>
        set((state) => ({
          schema:
            typeof schemaOrUpdater === 'function'
              ? schemaOrUpdater(state.schema)
              : schemaOrUpdater,
        })),

      setRelationships: (relationships) => set({ relationships: relationships || [] }),

      addMessage: (message) =>
        set((state) => ({
          messages: [
            ...state.messages,
            {
              id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
              timestamp: new Date().toISOString(),
              ...message,
            },
          ],
        })),

      clearMessages: () => set({ messages: [] }),
      setLoading: (isLoading) => set({ isLoading }),
      setCurrentView: (view) => set({ currentView: view }),
      toggleSidebar: () => set((state) => ({ sidebarOpen: !state.sidebarOpen })),

      resetSession: () =>
        set({
          currentSessionId: null,
          uploadedFiles: [],
          schema: null,
          relationships: [],
          messages: [],
          currentView: 'upload',
        }),
    }),
    {
      name: 'dataquery-ai-store',
      partialize: (state) => ({
        hasCompletedOnboarding: state.hasCompletedOnboarding,
        telemetryEnabled: state.telemetryEnabled,
        sidebarOpen: state.sidebarOpen,
        theme: state.theme,
      }),
    }
  )
)
