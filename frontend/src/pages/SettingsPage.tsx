import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate, Link } from 'react-router-dom'
import api, { deleteHealthData, deleteAccount } from '../lib/api'
import { keys } from '../lib/queryKeys'
import { LoadingState } from '../components/shared/LoadingState'
import { useSyncStatus } from '../hooks/useSyncStatus'
import { useToast } from '../hooks/useToast'
import { getErrorMessage } from '../lib/apiError'

type ConfirmDialog = 'data' | 'account' | null

export function SettingsPage() {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const [confirmDialog, setConfirmDialog] = useState<ConfirmDialog>(null)
  const [confirmInput, setConfirmInput] = useState('')
  const { showToast, Toast } = useToast()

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

  const { data: status, isLoading: statusLoading } = useSyncStatus()

  const { data: history, isLoading: historyLoading } = useQuery({
    queryKey: keys.syncHistory(5),
    queryFn: async () => (await api.get('/sync/history?limit=5')).data,
  })

  const syncMutation = useMutation({
    mutationFn: () => api.post('/sync/run'),
    onSuccess: () => {
      showToast('Incremental sync queued')
      qc.invalidateQueries({ queryKey: keys.syncStatus })
    },
    onError: (err) => showToast(getErrorMessage(err, 'Sync failed'), true),
  })

  const backfillMutation = useMutation({
    mutationFn: () => api.post('/sync/run', { lookback_days: 60 }),
    onSuccess: () => {
      showToast('60-day backfill sync queued')
      qc.invalidateQueries({ queryKey: keys.syncStatus })
    },
    onError: (err) => showToast(getErrorMessage(err, 'Backfill failed'), true),
  })

  const needsReconnect =
    status?.connection_status === 'error' ||
    status?.connection_status === 'revoked' ||
    status?.connection_status === 'expired' ||
    status?.connection_status === 'missing'

  const failedDomainEntries = Object.entries(
    status?.last_run?.details_json?.domain_results ?? {}
  ).filter(([, res]) => res.status === 'failed')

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

      {/* Sync status card */}
      <div className="bg-gray-900 rounded-xl border border-gray-800 p-6">
        <div className="flex items-center justify-between gap-4 mb-4">
          <h2 className="font-semibold text-white">Sync Status</h2>
          {status?.connection_status && (
            <span
              className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${
                status.connection_status === 'active'
                  ? 'bg-green-900/40 text-green-300 border border-green-700/50'
                  : 'bg-red-900/40 text-red-300 border border-red-700/50'
              }`}
            >
              Connection: {status.connection_status}
            </span>
          )}
        </div>

        {needsReconnect && (
          <div className="mb-4 p-4 rounded-lg bg-amber-950/40 border border-amber-700/50 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <p className="text-sm text-amber-200">
              Google Health authorization needs to be reconnected before syncing can resume.
            </p>
            <a
              href="/api/auth/google/start"
              className="shrink-0 inline-block text-center px-4 py-2 bg-amber-500 hover:bg-amber-400 text-gray-950 text-sm font-semibold rounded-lg transition-colors"
            >
              Reconnect Google Health
            </a>
          </div>
        )}

        {!needsReconnect && status?.token_age_days != null && status.token_age_days >= 6 && (
          <div className="mb-4 p-3 rounded-lg bg-amber-950/30 border border-amber-700/40 text-xs text-amber-300">
            Google OAuth connection is {status.token_age_days} days old. If background syncs stop, reconnect your Google account.
          </div>
        )}

        {statusLoading ? <LoadingState /> : (
          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
            <div>
              <dt className="text-gray-500">Last successful sync</dt>
              <dd className="text-white">{fmt(status?.last_successful_sync_at ?? null)}</dd>
            </div>
            <div>
              <dt className="text-gray-500">Latest run</dt>
              <dd className={status?.last_run ? statusColor(status.last_run.status) : 'text-gray-400'}>
                {status?.last_run
                  ? `${status.last_run.sync_type} — ${status.last_run.status}`
                  : 'never_synced'}
              </dd>
            </div>
            {status?.pending_job && (
              <div className="sm:col-span-2">
                <dt className="text-gray-500">Queued job</dt>
                <dd className="text-yellow-400">
                  {status.pending_job.status} (attempt {status.pending_job.attempts})
                  {status.pending_job.run_at ? ` • scheduled ${fmt(status.pending_job.run_at)}` : ''}
                </dd>
              </div>
            )}
            {(status?.last_run?.error_message || failedDomainEntries.length > 0) && (
              <div className="sm:col-span-2 bg-red-950/30 border border-red-900/40 rounded-lg p-3">
                <dt className="text-xs font-medium text-red-300 mb-1">Latest run error details</dt>
                {status?.last_run?.error_message && (
                  <dd className="text-xs text-red-300 break-words">{status.last_run.error_message}</dd>
                )}
                {failedDomainEntries.length > 0 && (
                  <ul className="mt-1.5 space-y-1 text-xs text-red-400">
                    {failedDomainEntries.map(([domain, info]) => (
                      <li key={domain}>
                        <span className="font-mono">{domain}</span>: {info.error ?? 'failed'}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </dl>
        )}
        <div className="mt-4 flex flex-wrap gap-3">
          <button
            onClick={() => syncMutation.mutate()}
            disabled={syncMutation.isPending || backfillMutation.isPending || needsReconnect}
            className="px-4 py-2 bg-brand-500 hover:bg-brand-600 disabled:opacity-50 text-white text-sm font-medium rounded-lg transition-colors"
          >
            {syncMutation.isPending ? 'Starting sync…' : 'Run Manual Sync'}
          </button>
          <button
            onClick={() => backfillMutation.mutate()}
            disabled={backfillMutation.isPending || syncMutation.isPending || needsReconnect}
            className="px-4 py-2 bg-gray-800 hover:bg-gray-700 border border-gray-700 disabled:opacity-50 text-gray-200 text-sm font-medium rounded-lg transition-colors"
          >
            {backfillMutation.isPending ? 'Queueing backfill…' : 'Backfill 60 days'}
          </button>
        </div>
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

      {Toast}
    </div>
  )
}
