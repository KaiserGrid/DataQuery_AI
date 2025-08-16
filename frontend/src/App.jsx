import React from 'react'
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom'
import { useAppStore } from './store/appStore'
import OnboardingFlow from './components/OnboardingFlow'
import MainInterface from './components/MainInterface'
import './App.css'

function App() {
  const { hasCompletedOnboarding } = useAppStore()

  return (
    <Router>
      <div className="App min-h-screen bg-gray-50">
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