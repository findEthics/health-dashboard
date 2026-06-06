import { useEffect, useState } from 'react'
import { useSearchParams, Link } from 'react-router-dom'
import api from '../lib/api'

export function ConnectPage() {
  const [params] = useSearchParams()
  const isPending = params.get('sync') === 'pending'
  const error = params.get('error')
  const [syncStatus, setSyncStatus] = useState<string | null>(null)

  useEffect(() => {
    if (!isPending) return
    const poll = setInterval(async () => {
      try {
        const res = await api.get('/sync/status')
        const status = res.data
        if (status.current_run?.status === 'running') {
          setSyncStatus('Importing your health data…')
        } else if (status.last_successful_sync) {
          setSyncStatus('Import complete!')
          clearInterval(poll)
          setTimeout(() => { window.location.href = '/dashboard' }, 1500)
        }
      } catch {
        // Not authenticated yet — keep polling
      }
    }, 5000)
    return () => clearInterval(poll)
  }, [isPending])

  return (
    <div className="min-h-screen bg-gray-950 flex items-center justify-center">
      <div className="max-w-md w-full p-8 bg-gray-900 rounded-2xl shadow-xl text-center">
        <h1 className="text-3xl font-bold text-white mb-2">Health Dashboard</h1>
        <p className="text-gray-400 mb-8">
          Connect your Google Health account to see personalized analytics and AI-powered insights.
        </p>

        {error && (
          <div className="mb-4 p-3 bg-red-900/30 border border-red-700 rounded-lg text-red-300 text-sm">
            {error === 'oauth_denied' ? 'Access was denied.' : `Error: ${error}`}
          </div>
        )}

        {isPending && syncStatus ? (
          <div className="space-y-4">
            <div className="w-8 h-8 border-2 border-brand-500 border-t-transparent rounded-full animate-spin mx-auto" />
            <p className="text-brand-400 text-sm">{syncStatus}</p>
          </div>
        ) : (
          <a
            href="/api/auth/google/start"
            className="inline-block w-full py-3 px-6 bg-brand-500 hover:bg-brand-600 text-white font-semibold rounded-xl transition-colors"
          >
            Connect Google Health
          </a>
        )}

        <p className="mt-6 text-xs text-gray-600">
          We request read-only access to your fitness, sleep, heart rate, and body data.
          No data is shared or sold. Tokens are stored server-side only.
        </p>

        <div className="mt-8 pt-6 border-t border-gray-800">
          <Link to="/privacy" className="text-xs text-gray-500 hover:text-gray-400 transition-colors">
            Privacy Policy
          </Link>
        </div>
      </div>
    </div>
  )
}
