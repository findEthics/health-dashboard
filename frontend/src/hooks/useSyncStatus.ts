import { useEffect, useRef } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import api from '../lib/api'
import { keys } from '../lib/queryKeys'

export type ConnectionStatus = 'active' | 'error' | 'revoked' | 'expired' | 'missing'

export interface SyncDomainResult {
  status: 'success' | 'failed'
  records_processed: number
  error: string | null
}

export interface SyncRun {
  id: string
  sync_type: string
  status: 'running' | 'completed' | 'failed' | 'partial'
  started_at: string
  completed_at: string | null
  records_processed: number
  error_message: string | null
  window_start: string | null
  window_end: string | null
  details_json: {
    domain_results?: Record<string, SyncDomainResult>
    total_domains?: number
    domains_succeeded?: number
    domains_failed?: number
  } | null
}

export interface PendingSyncJob {
  status: 'pending' | 'running'
  attempts: number
  run_at: string | null
}

export interface SyncStatusResponse {
  status: string
  last_run: SyncRun | null
  connection_status: ConnectionStatus
  last_successful_sync_at: string | null
  pending_job: PendingSyncJob | null
  token_age_days: number | null
}

export function useSyncStatus() {
  const qc = useQueryClient()
  const initializedRef = useRef(false)
  const wasSyncingRef = useRef(false)
  const prevLastSuccessRef = useRef<string | null>(null)

  const query = useQuery<SyncStatusResponse>({
    queryKey: keys.syncStatus,
    queryFn: async () => {
      const res = await api.get('/sync/status')
      return res.data
    },
    refetchInterval: (q) => {
      const d = q.state.data
      return d?.pending_job || d?.last_run?.status === 'running' ? 3_000 : 10_000
    },
    staleTime: 5_000,
  })

  useEffect(() => {
    const data = query.data
    if (!data) return

    const isSyncing = Boolean(data.pending_job || data.last_run?.status === 'running')
    const lastSuccess = data.last_successful_sync_at

    if (!initializedRef.current) {
      initializedRef.current = true
      wasSyncingRef.current = isSyncing
      prevLastSuccessRef.current = lastSuccess
      return
    }

    const finishedTransition =
      wasSyncingRef.current &&
      !isSyncing &&
      (data.last_run?.status === 'completed' ||
        data.last_run?.status === 'partial' ||
        (lastSuccess != null && lastSuccess !== prevLastSuccessRef.current))
    const newSuccessObserved =
      lastSuccess != null && lastSuccess !== prevLastSuccessRef.current

    if (finishedTransition || newSuccessObserved) {
      qc.invalidateQueries({
        predicate: (q) => {
          const root = q.queryKey[0]
          return root !== 'auth' && root !== 'sync'
        },
      })
      qc.invalidateQueries({ queryKey: ['sync', 'history'] })
    }

    wasSyncingRef.current = isSyncing
    prevLastSuccessRef.current = lastSuccess
  }, [query.data, qc])

  return query
}
