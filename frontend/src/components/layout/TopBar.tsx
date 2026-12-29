import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useUIStore } from '../../store/uiStore'
import { useSyncStatus } from '../../hooks/useSyncStatus'
import { useToast } from '../../hooks/useToast'
import { AddWorkoutModal } from '../shared/AddWorkoutModal'
import api from '../../lib/api'
import { keys } from '../../lib/queryKeys'
import { getErrorMessage } from '../../lib/apiError'

const RANGES = ['7d', '30d', '90d', '180d', '365d', 'all'] as const

export function TopBar() {
  const { dateRange, setDateRange, toggleSidebarMobile } = useUIStore()
  const { data: sync } = useSyncStatus()
  const qc = useQueryClient()
  const [showAddWorkout, setShowAddWorkout] = useState(false)
  const { showToast, Toast } = useToast()

  const syncMutation = useMutation({
    mutationFn: () => api.post('/sync/run'),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.syncStatus }),
    onError: (err) => showToast(getErrorMessage(err, 'Sync failed'), true),
  })

  const handleDisconnect = async () => {
    if (!confirm('Disconnect your Google account?')) return
    await api.post('/auth/disconnect')
    window.location.href = '/connect'
  }

  const needsReconnect =
    sync?.connection_status === 'error' ||
    sync?.connection_status === 'revoked' ||
    sync?.connection_status === 'expired' ||
    sync?.connection_status === 'missing'

  const isSyncing = Boolean(sync?.pending_job || sync?.last_run?.status === 'running')
  const hasSyncWarning =
    sync?.last_run?.status === 'failed' ||
    sync?.last_run?.status === 'partial' ||
    (sync?.token_age_days != null && sync.token_age_days >= 6)

  const syncWarningTitle = (() => {
    const parts: string[] = []
    if (sync?.last_run?.status === 'failed') {
      parts.push(sync.last_run.error_message || 'Latest sync failed')
    } else if (sync?.last_run?.status === 'partial') {
      parts.push('Latest sync partially failed')
    }
    if (sync?.token_age_days != null && sync.token_age_days >= 6) {
      parts.push(`Google token age is ${sync.token_age_days}d (reconnect if sync stops)`)
    }
    return parts.join(' • ')
  })()

  const syncLabel = (() => {
    if (isSyncing) return 'Syncing…'
    if (sync?.last_successful_sync_at) {
      const d = new Date(sync.last_successful_sync_at)
      const now = new Date()
      const isToday = d.toDateString() === now.toDateString()
      if (isToday) {
        return `Synced ${d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })}`
      }
      const day = String(d.getDate()).padStart(2, '0')
      const month = d.toLocaleString([], { month: 'short' })
      return `Synced ${day}-${month}`
    }
    return 'Never synced'
  })()

  return (
    <header className="h-14 flex items-center justify-between px-3 md:px-6 bg-gray-900 border-b border-gray-800 sticky top-0 z-10 gap-2">
      <button
        className="md:hidden text-gray-400 hover:text-white transition-colors p-1"
        onClick={toggleSidebarMobile}
        aria-label="Open menu"
      >
        ☰
      </button>
      <div className="flex items-center gap-2 flex-1">
        <select
          value={dateRange}
          onChange={(e) => setDateRange(e.target.value as typeof dateRange)}
          className="bg-gray-800 border border-gray-700 text-white text-sm rounded-lg px-2 py-1.5 outline-none focus:ring-1 focus:ring-brand-500 cursor-pointer"
        >
          {RANGES.map((r) => (
            <option key={r} value={r}>{r}</option>
          ))}
        </select>
      </div>
      <div className="flex items-center gap-4 shrink-0">
        {needsReconnect ? (
          <a
            href="/api/auth/google/start"
            className="text-xs font-medium px-2.5 py-1 rounded-md bg-amber-500/20 border border-amber-500/40 text-amber-300 hover:bg-amber-500/30 transition-colors"
          >
            Reconnect Google
          </a>
        ) : (
          <>
            <span
              className="hidden sm:inline-flex items-center gap-1 text-xs text-gray-500"
              title={syncWarningTitle || undefined}
            >
              {hasSyncWarning && (
                <span className="text-amber-400" aria-label="Sync warning">
                  ⚠
                </span>
              )}
              <span>{syncLabel}</span>
            </span>
            <button
              onClick={() => syncMutation.mutate()}
              disabled={syncMutation.isPending || isSyncing}
              className="text-xs text-brand-500 hover:text-brand-400 disabled:opacity-50 transition-colors"
            >
              {syncMutation.isPending || isSyncing ? 'Syncing…' : 'Sync'}
            </button>
          </>
        )}
        <button
          onClick={() => setShowAddWorkout(true)}
          className="bg-brand-500 hover:bg-brand-600 text-white text-sm font-medium px-3 py-1.5 rounded-lg transition-colors"
        >
          + Workout
        </button>
        <button
          onClick={handleDisconnect}
          className="text-red-400 hover:text-red-300 transition-colors p-1"
          aria-label="Sign out"
          title="Sign out"
        >
          <svg xmlns="http://www.w3.org/2000/svg" className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/>
            <polyline points="16 17 21 12 16 7"/>
            <line x1="21" y1="12" x2="9" y2="12"/>
          </svg>
        </button>
      </div>
      {showAddWorkout && <AddWorkoutModal onClose={() => setShowAddWorkout(false)} />}
      {Toast}
    </header>
  )
}
