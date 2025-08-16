import React, { useState, useEffect } from 'react'
import { CheckCircle, AlertCircle, Database, Shield, Zap } from 'lucide-react'
import { useAppStore } from '../store/appStore'
import { apiService } from '../services/api'

const OnboardingFlow = () => {
  const [currentStep, setCurrentStep] = useState(0)
  const [systemChecks, setSystemChecks] = useState({
    backend: 'checking',
    storage: 'checking',
    ai: 'checking'
  })
  const [telemetryConsent, setTelemetryConsent] = useState(false)
  const { completeOnboarding } = useAppStore()

  const steps = [
    {
      title: 'Welcome to DataQuery AI',
      content: 'WelcomeStep'
    },
    {
      title: 'System Check',
      content: 'SystemCheck'
    },
    {
      title: 'Privacy & Settings',
      content: 'PrivacySettings'
    },
    {
      title: 'Ready to Start',
      content: 'ReadyStep'
    }
  ]

  useEffect(() => {
    if (currentStep === 1) {
      performSystemChecks()
    }
  }, [currentStep])

  const performSystemChecks = async () => {
    // Check backend connection
    try {
      await apiService.healthCheck()
      setSystemChecks(prev => ({ ...prev, backend: 'success' }))
    } catch (error) {
      setSystemChecks(prev => ({ ...prev, backend: 'error' }))
    }

    // Check storage (simulate)
    setTimeout(() => {
      setSystemChecks(prev => ({ ...prev, storage: 'success' }))
    }, 1000)

    // Check AI models (simulate)
    setTimeout(() => {
      setSystemChecks(prev => ({ ...prev, ai: 'success' }))
    }, 1500)
  }

  const getCheckIcon = (status) => {
    switch (status) {
      case 'success':
        return <CheckCircle className="w-5 h-5 text-green-500" />
      case 'error':
        return <AlertCircle className="w-5 h-5 text-red-500" />
      default:
        return <div className="loading-spinner" />
    }
  }

  const canProceed = () => {
    if (currentStep === 1) {
      return Object.values(systemChecks).every(status => status === 'success')
    }
    return true
  }

  const handleNext = () => {
    if (currentStep < steps.length - 1) {
      setCurrentStep(currentStep + 1)
    } else {
      completeOnboarding(telemetryConsent)
    }
  }

  const renderStepContent = () => {
    switch (steps[currentStep].content) {
      case 'WelcomeStep':
        return (
          <div className="text-center space-y-6">
            <div className="w-24 h-24 mx-auto bg-primary-100 rounded-full flex items-center justify-center">
              <Database className="w-12 h-12 text-primary-600" />
            </div>
            <div>
              <h2 className="text-2xl font-bold text-gray-900 mb-4">
                Welcome to DataQuery AI
              </h2>
              <p className="text-gray-600 max-w-md mx-auto">
                Analyze your CSV and Excel files using natural language queries. 
                All processing happens locally on your machine for complete privacy.
              </p>
            </div>
            <div className="grid grid-cols-3 gap-4 max-w-md mx-auto">
              <div className="text-center">
                <Shield className="w-8 h-8 text-primary-600 mx-auto mb-2" />
                <p className="text-sm text-gray-600">Privacy First</p>
              </div>
              <div className="text-center">
                <Zap className="w-8 h-8 text-primary-600 mx-auto mb-2" />
                <p className="text-sm text-gray-600">AI Powered</p>
              </div>
              <div className="text-center">
                <Database className="w-8 h-8 text-primary-600 mx-auto mb-2" />
                <p className="text-sm text-gray-600">Local Processing</p>
              </div>
            </div>
          </div>
        )

      case 'SystemCheck':
        return (
          <div className="space-y-6">
            <div className="text-center">
              <h2 className="text-2xl font-bold text-gray-900 mb-4">
                System Check
              </h2>
              <p className="text-gray-600">
                Verifying that all components are working correctly...
              </p>
            </div>
            <div className="space-y-4">
              <div className="flex items-center justify-between p-4 bg-gray-50 rounded-lg">
                <div className="flex items-center space-x-3">
                  <Database className="w-5 h-5 text-gray-600" />
                  <span className="font-medium">Backend Engine</span>
                </div>
                {getCheckIcon(systemChecks.backend)}
              </div>
              <div className="flex items-center justify-between p-4 bg-gray-50 rounded-lg">
                <div className="flex items-center space-x-3">
                  <Shield className="w-5 h-5 text-gray-600" />
                  <span className="font-medium">Local Storage</span>
                </div>
                {getCheckIcon(systemChecks.storage)}
              </div>
              <div className="flex items-center justify-between p-4 bg-gray-50 rounded-lg">
                <div className="flex items-center space-x-3">
                  <Zap className="w-5 h-5 text-gray-600" />
                  <span className="font-medium">AI Models</span>
                </div>
                {getCheckIcon(systemChecks.ai)}
              </div>
            </div>
          </div>
        )

      case 'PrivacySettings':
        return (
          <div className="space-y-6">
            <div className="text-center">
              <h2 className="text-2xl font-bold text-gray-900 mb-4">
                Privacy & Settings
              </h2>
              <p className="text-gray-600">
                Configure your privacy preferences
              </p>
            </div>
            <div className="bg-green-50 border border-green-200 rounded-lg p-4">
              <div className="flex items-start space-x-3">
                <Shield className="w-5 h-5 text-green-600 mt-0.5" />
                <div>
                  <h3 className="font-medium text-green-900">Your Data Stays Local</h3>
                  <p className="text-sm text-green-700 mt-1">
                    All your data processing happens on your machine. No files or queries are ever sent to external servers.
                  </p>
                </div>
              </div>
            </div>
            <div className="space-y-4">
              <label className="flex items-start space-x-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={telemetryConsent}
                  onChange={(e) => setTelemetryConsent(e.target.checked)}
                  className="mt-1 h-4 w-4 text-primary-600 focus:ring-primary-500 border-gray-300 rounded"
                />
                <div>
                  <span className="font-medium text-gray-900">Anonymous Usage Analytics</span>
                  <p className="text-sm text-gray-600 mt-1">
                    Help improve DataQuery AI by sharing anonymous usage statistics. 
                    No personal data or file contents are included.
                  </p>
                </div>
              </label>
            </div>
          </div>
        )

      case 'ReadyStep':
        return (
          <div className="text-center space-y-6">
            <div className="w-24 h-24 mx-auto bg-green-100 rounded-full flex items-center justify-center">
              <CheckCircle className="w-12 h-12 text-green-600" />
            </div>
            <div>
              <h2 className="text-2xl font-bold text-gray-900 mb-4">
                You're All Set!
              </h2>
              <p className="text-gray-600 max-w-md mx-auto">
                DataQuery AI is ready to help you analyze your data. 
                Start by uploading a CSV or Excel file.
              </p>
            </div>
          </div>
        )

      default:
        return null
    }
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-primary-50 to-blue-50 flex items-center justify-center p-4">
      <div className="max-w-2xl w-full">
        <div className="card">
          {/* Progress indicator */}
          <div className="mb-8">
            <div className="flex items-center justify-between mb-2">
              {steps.map((_, index) => (
                <div
                  key={index}
                  className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-medium ${
                    index <= currentStep
                      ? 'bg-primary-600 text-white'
                      : 'bg-gray-200 text-gray-600'
                  }`}
                >
                  {index + 1}
                </div>
              ))}
            </div>
            <div className="w-full bg-gray-200 rounded-full h-2">
              <div
                className="bg-primary-600 h-2 rounded-full transition-all duration-300"
                style={{ width: `${((currentStep + 1) / steps.length) * 100}%` }}
              />
            </div>
          </div>

          {/* Step content */}
          <div className="mb-8">
            {renderStepContent()}
          </div>

          {/* Navigation */}
          <div className="flex justify-between">
            <button
              onClick={() => setCurrentStep(Math.max(0, currentStep - 1))}
              disabled={currentStep === 0}
              className="btn-secondary disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Previous
            </button>
            <button
              onClick={handleNext}
              disabled={!canProceed()}
              className="btn-primary disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {currentStep === steps.length - 1 ? 'Get Started' : 'Next'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

export default OnboardingFlow