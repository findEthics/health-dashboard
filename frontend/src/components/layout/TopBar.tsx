import { useUIStore } from '../../store/uiStore'
import { useSyncStatus } from '../../hooks/useSyncStatus'
import api from '../../lib/api'

const RANGES = ['7d', '30d', '90d', '180d', '365d', 'all'] as const

export function TopBar() {
  const { dateRange, setDateRange } = useUIStore()
  const { data: sync } = useSyncStatus()

  const handleDisconnect = async () => {
    if (!confirm('Disconnect your Google account?')) return
    await api.post('/auth/disconnect')
    window.location.href = '/connect'
  }

  const syncLabel = (() => {
    if (sync?.last_run?.status === 'running') return 'Syncing…'
    if (sync?.last_run?.status === 'completed' && sync.last_run.completed_at) {
      const d = new Date(sync.last_run.completed_at)
      return `Synced ${d.toLocaleTimeString()}`
    }
    return 'Never synced'
  })()

  return (
    <header className="h-14 flex items-center justify-between px-6 bg-gray-900 border-b border-gray-800 sticky top-0 z-10">
      <div className="flex items-center gap-2">
        {RANGES.map((r) => (
          <button
            key={r}
            onClick={() => setDateRange(r)}
            className={`px-3 py-1 rounded text-sm font-medium transition-colors ${
              dateRange === r
                ? 'bg-brand-500 text-white'
                : 'text-gray-400 hover:text-gray-100'
            }`}
          >
            {r}
          </button>
        ))}
      </div>
      <div className="flex items-center gap-4">
        <span className="text-xs text-gray-500">{syncLabel}</span>
        <button
          onClick={handleDisconnect}
          className="text-xs text-red-400 hover:text-red-300"
        >
          Disconnect
        </button>
      </div>
    </header>
  )
}
