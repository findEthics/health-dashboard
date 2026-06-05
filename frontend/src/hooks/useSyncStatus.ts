import { useQuery } from '@tanstack/react-query'
import api from '../lib/api'
import { keys } from '../lib/queryKeys'

export function useSyncStatus() {
  return useQuery({
    queryKey: keys.syncStatus,
    queryFn: async () => {
      const res = await api.get('/sync/status')
      return res.data
    },
    refetchInterval: 10_000,
    staleTime: 5_000,
  })
}
