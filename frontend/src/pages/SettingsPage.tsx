import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate, Link } from 'react-router-dom'
import api, { deleteHealthData, deleteAccount } from '../lib/api'
import { keys } from '../lib/queryKeys'
import { LoadingState } from '../components/shared/LoadingState'

type ConfirmDialog = 'data' | 'account' | null

export function SettingsPage() {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const [confirmDialog, setConfirmDialog] = useState<ConfirmDialog>(null)
  const [confirmInput, setConfirmInput] = useState('')
  const [toast, setToast] = useState<{ message: string; error?: boolean } | null>(null)
  const [heightInput, setHeightInput] = useState('')

  const showToast = (message: string, error = false) => {
    setToast({ message, error })
    setTimeout(() => setToast(null), 4000)
  }

  const deleteDataMutation = useMutation({
    mutationFn: deleteHealthData,
    onSuccess: (res) => {
      const counts = Object.values(res.data.deleted as Record<string, number>).reduce((a, b) => a + b, 0)
      showToast(`Health data deleted — ${counts} records removed`)
      qc.invalidateQueries({ queryKey: keys.syncStatus })
      qc.invalidateQueries({ queryKey: keys.syncHistory(5) })
      setConfirmDialog(null)
      setConfirmInput('')
    },
    onError: () => showToast('Failed to delete health data', true),
  })

  const deleteAccountMutation = useMutation({
    mutationFn: deleteAccount,
    onSuccess: () => {
      showToast('Account deleted — redirecting…')
      setTimeout(() => navigate('/connect'), 1500)
    },
    onError: () => showToast('Failed to delete account', true),
  })

  const handleDeleteData = () => {
    if (confirmInput.toLowerCase() !== 'delete') return
    deleteDataMutation.mutate()
  }

  const handleDeleteAccount = () => {
    if (confirmInput.toLowerCase() !== 'delete account') return
    deleteAccountMutation.mutate()
  }

  const closeDialog = () => {
    setConfirmDialog(null)
    setConfirmInput('')
  }

  const { data: profileData } = useQuery({
    queryKey: ['userProfile'],
    queryFn: async () => (await api.get('/user/profile')).data,
    onSuccess: (d: any) => {
      if (d?.height_cm != null) setHeightInput(String(d.height_cm))
    },
  } as any)

  const heightMutation = useMutation({
    mutationFn: (cm: number) => api.put('/user/height', { height_cm: cm }),
    onSuccess: () => {
      showToast('Height saved')
      qc.invalidateQueries({ queryKey: ['userProfile'] })
      qc.invalidateQueries({ queryKey: keys.weight('365d') })
    },
    onError: () => showToast('Failed to save height', true),
  })

  const handleSaveHeight = () => {
    const cm = parseFloat(heightInput)
    if (isNaN(cm) || cm <= 0 || cm > 300) {
      showToast('Enter a valid height (cm)', true)
      return
    }
    heightMutation.mutate(cm)
  }

  const { data: status, isLoading: statusLoading } = useQuery({
    queryKey: keys.syncStatus,
    queryFn: async () => (await api.get('/sync/status')).data,
  })

  const { data: history, isLoading: historyLoading } = useQuery({
    queryKey: keys.syncHistory(5),
    queryFn: async () => (await api.get('/sync/history?limit=5')).data,
  })

  const syncMutation = useMutation({
    mutationFn: () => api.post('/sync/run'),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.syncStatus }),
  })

  const fmt = (dt: string | null) =>
    dt ? new Date(dt).toLocaleString() : '—'

  const statusColor = (s: string) => ({
    completed: 'text-green-400',
    running: 'text-yellow-400',
    failed: 'text-red-400',
    partial: 'text-orange-400',
  }[s] ?? 'text-gray-400')

  return (
    <div className="max-w-3xl mx-auto space-y-8">
      <h1 className="text-2xl font-bold text-white">Settings & Sync</h1>

      {/* Body measurements */}
      <div className="bg-gray-900 rounded-xl border border-gray-800 p-6">
        <h2 className="font-semibold text-white mb-1">Body Measurements</h2>
        <p className="text-sm text-gray-500 mb-4">Used to calculate BMI on the Weight page.</p>
        <div className="flex items-end gap-3">
          <div className="flex-1 max-w-xs">
            <label className="block text-xs text-gray-400 mb-1">Height (cm)</label>
            <input
              type="number"
              min="1"
              max="300"
              step="0.1"
              value={heightInput}
              onChange={(e) => setHeightInput(e.target.value)}
              placeholder={(profileData as any)?.height_cm != null ? String((profileData as any).height_cm) : 'e.g. 175'}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-600 focus:outline-none focus:border-brand-500"
            />
          </div>
          <button
            onClick={handleSaveHeight}
            disabled={heightMutation.isPending}
            className="px-4 py-2 bg-brand-500 hover:bg-brand-600 disabled:opacity-50 text-white text-sm font-medium rounded-lg transition-colors"
          >
            {heightMutation.isPending ? 'Saving…' : 'Save'}
          </button>
        </div>
      </div>

      {/* Sync status card */}
      <div className="bg-gray-900 rounded-xl border border-gray-800 p-6">
        <h2 className="font-semibold text-white mb-4">Sync Status</h2>
        {statusLoading ? <LoadingState /> : (
          <dl className="grid grid-cols-2 gap-4 text-sm">
            <div>
              <dt className="text-gray-500">Last successful sync</dt>
              <dd className="text-white">{fmt(status?.last_run?.status === 'completed' ? status.last_run.completed_at : null)}</dd>
            </div>
            <div>
              <dt className="text-gray-500">Next scheduled sync</dt>
              <dd className="text-white">{fmt(status?.next_scheduled_sync)}</dd>
            </div>
            {status?.current_run && (
              <div className="col-span-2">
                <dt className="text-gray-500">Current run</dt>
                <dd className={statusColor(status.current_run.status)}>
                  {status.current_run.sync_type} — {status.current_run.status}
                </dd>
              </div>
            )}
          </dl>
        )}
        <button
          onClick={() => syncMutation.mutate()}
          disabled={syncMutation.isPending}
          className="mt-4 px-4 py-2 bg-brand-500 hover:bg-brand-600 disabled:opacity-50 text-white text-sm font-medium rounded-lg transition-colors"
        >
          {syncMutation.isPending ? 'Starting sync…' : 'Run Manual Sync'}
        </button>
      </div>

      {/* Data & account management */}
      <div className="bg-gray-900 rounded-xl border border-red-900/40 p-6">
        <h2 className="font-semibold text-white mb-1">Data & Account</h2>
        <p className="text-sm text-gray-500 mb-6">Irreversible actions — please read carefully before proceeding.</p>
        <div className="space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4">
            <div>
              <p className="text-sm font-medium text-white">Delete health data</p>
              <p className="text-xs text-gray-500 mt-0.5">Removes all synced records (steps, heart rate, sleep, workouts, weight). Your account and Google connection remain active.</p>
            </div>
            <button
              onClick={() => { setConfirmDialog('data'); setConfirmInput('') }}
              className="w-full sm:w-auto shrink-0 px-4 py-2 bg-red-900/50 hover:bg-red-800/60 border border-red-700/50 text-red-300 text-sm font-medium rounded-lg transition-colors"
            >
              Delete data
            </button>
          </div>
          <div className="border-t border-gray-800" />
          <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4">
            <div>
              <p className="text-sm font-medium text-white">Delete account</p>
              <p className="text-xs text-gray-500 mt-0.5">Permanently deletes your account, OAuth connection, and all health data. You will be logged out immediately.</p>
            </div>
            <button
              onClick={() => { setConfirmDialog('account'); setConfirmInput('') }}
              className="w-full sm:w-auto shrink-0 px-4 py-2 bg-red-700/60 hover:bg-red-600/70 border border-red-600/60 text-red-200 text-sm font-medium rounded-lg transition-colors"
            >
              Delete account
            </button>
          </div>
        </div>
      </div>

      {/* Sync history */}
      <div className="bg-gray-900 rounded-xl border border-gray-800 p-6">
        <h2 className="font-semibold text-white mb-4">Sync History</h2>
        {historyLoading ? <LoadingState /> : (
          <div className="overflow-x-auto overflow-y-auto max-h-52">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-gray-900">
                <tr className="text-left text-gray-500 border-b border-gray-800">
                  <th className="pb-2">Type</th>
                  <th className="pb-2">Status</th>
                  <th className="pb-2">Started</th>
                  <th className="pb-2">Records</th>
                  <th className="pb-2">Error</th>
                </tr>
              </thead>
              <tbody>
                {history?.runs?.map((r: any) => (
                  <tr key={r.id} className="border-b border-gray-800/50 hover:bg-gray-800/30">
                    <td className="py-2 text-gray-300">{r.sync_type}</td>
                    <td className={`py-2 ${statusColor(r.status)}`}>{r.status}</td>
                    <td className="py-2 text-gray-400">{fmt(r.started_at)}</td>
                    <td className="py-2 text-gray-400">{r.records_processed}</td>
                    <td className="py-2 text-red-400 text-xs truncate max-w-xs">{r.error_message ?? '—'}</td>
                  </tr>
                ))}
                {!history?.runs?.length && (
                  <tr><td colSpan={5} className="py-4 text-center text-gray-600">No sync history yet</td></tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Confirm dialogs */}
      {confirmDialog && (
        <div className="fixed inset-0 bg-black/70 flex items-center justify-center z-50 p-4">
          <div className="bg-gray-900 border border-gray-700 rounded-xl p-6 max-w-md w-full shadow-2xl">
            {confirmDialog === 'data' ? (
              <>
                <h3 className="text-lg font-semibold text-white mb-2">Delete all health data?</h3>
                <p className="text-sm text-gray-400 mb-4">
                  This will permanently remove all synced health records. Your account and Google OAuth connection will remain active. <span className="text-red-400">This cannot be undone.</span>
                </p>
                <p className="text-xs text-gray-500 mb-2">Type <span className="font-mono text-gray-300">delete</span> to confirm</p>
                <input
                  type="text"
                  value={confirmInput}
                  onChange={(e) => setConfirmInput(e.target.value)}
                  placeholder="delete"
                  className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-600 mb-4 focus:outline-none focus:border-red-600"
                />
                <div className="flex gap-3 justify-end">
                  <button onClick={closeDialog} className="px-4 py-2 text-sm text-gray-400 hover:text-white transition-colors">Cancel</button>
                  <button
                    onClick={handleDeleteData}
                    disabled={confirmInput.toLowerCase() !== 'delete' || deleteDataMutation.isPending}
                    className="px-4 py-2 bg-red-700 hover:bg-red-600 disabled:opacity-40 disabled:cursor-not-allowed text-white text-sm font-medium rounded-lg transition-colors"
                  >
                    {deleteDataMutation.isPending ? 'Deleting…' : 'Delete all data'}
                  </button>
                </div>
              </>
            ) : (
              <>
                <h3 className="text-lg font-semibold text-white mb-2">Delete entire account?</h3>
                <p className="text-sm text-gray-400 mb-4">
                  This will permanently delete your account, OAuth connection, and all health data. You will be logged out immediately. <span className="text-red-400">This cannot be undone.</span>
                </p>
                <p className="text-xs text-gray-500 mb-2">Type <span className="font-mono text-gray-300">delete account</span> to confirm</p>
                <input
                  type="text"
                  value={confirmInput}
                  onChange={(e) => setConfirmInput(e.target.value)}
                  placeholder="delete account"
                  className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-600 mb-4 focus:outline-none focus:border-red-600"
                />
                <div className="flex gap-3 justify-end">
                  <button onClick={closeDialog} className="px-4 py-2 text-sm text-gray-400 hover:text-white transition-colors">Cancel</button>
                  <button
                    onClick={handleDeleteAccount}
                    disabled={confirmInput.toLowerCase() !== 'delete account' || deleteAccountMutation.isPending}
                    className="px-4 py-2 bg-red-700 hover:bg-red-600 disabled:opacity-40 disabled:cursor-not-allowed text-white text-sm font-medium rounded-lg transition-colors"
                  >
                    {deleteAccountMutation.isPending ? 'Deleting…' : 'Delete account forever'}
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* Footer Links */}
      <div className="border-t border-gray-800 pt-8 mt-8">
        <Link to="/privacy" className="text-xs text-gray-500 hover:text-gray-400 transition-colors">
          Privacy Policy
        </Link>
      </div>

      {/* Toast */}
      {toast && (
        <div className={`fixed bottom-6 right-6 px-4 py-3 rounded-lg text-sm font-medium shadow-lg z-50 ${toast.error ? 'bg-red-800 text-red-100' : 'bg-gray-800 text-white'}`}>
          {toast.message}
        </div>
      )}
    </div>
  )
}
