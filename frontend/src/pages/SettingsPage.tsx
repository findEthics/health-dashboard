import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import api from '../lib/api'
import { keys } from '../lib/queryKeys'
import { LoadingState } from '../components/shared/LoadingState'

export function SettingsPage() {
  const qc = useQueryClient()

  const { data: status, isLoading: statusLoading } = useQuery({
    queryKey: keys.syncStatus,
    queryFn: async () => (await api.get('/sync/status')).data,
  })

  const { data: history, isLoading: historyLoading } = useQuery({
    queryKey: keys.syncHistory(20),
    queryFn: async () => (await api.get('/sync/history?limit=20')).data,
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
    <div className="max-w-3xl space-y-8">
      <h1 className="text-2xl font-bold text-white">Settings & Sync</h1>

      {/* Sync status card */}
      <div className="bg-gray-900 rounded-xl border border-gray-800 p-6">
        <h2 className="font-semibold text-white mb-4">Sync Status</h2>
        {statusLoading ? <LoadingState /> : (
          <dl className="grid grid-cols-2 gap-4 text-sm">
            <div>
              <dt className="text-gray-500">Last successful sync</dt>
              <dd className="text-white">{fmt(status?.last_successful_sync)}</dd>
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

      {/* Sync history */}
      <div className="bg-gray-900 rounded-xl border border-gray-800 p-6">
        <h2 className="font-semibold text-white mb-4">Sync History</h2>
        {historyLoading ? <LoadingState /> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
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
    </div>
  )
}
