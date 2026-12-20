import React, { useEffect } from 'react'
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom'
import { useAppStore } from './store/appStore'
import OnboardingFlow from './components/OnboardingFlow'
import MainInterface from './components/MainInterface'
import './App.css'

function App() {
  const { hasCompletedOnboarding, theme } = useAppStore()

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme || 'dark')
  }, [theme])

  return (
    <Router>
      <div className="App min-h-screen liquid-canvas text-[var(--text-primary)]">
        <Routes>
          <Route
            path="/"
            element={
              hasCompletedOnboarding ? <MainInterface /> : <OnboardingFlow />
            }
          />
        </Routes>
      </div>
    </Router>
  )
}

export default App
