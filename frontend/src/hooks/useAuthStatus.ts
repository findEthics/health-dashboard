import { useQuery } from '@tanstack/react-query'
import api from '../lib/api'
import { keys } from '../lib/queryKeys'

export interface AuthStatus {
  connected: boolean
  user_id: string | null
  display_name: string | null
  email: string | null
  scopes_granted: string[]
  last_sync_at: string | null
}

export function useAuthStatus() {
  return useQuery<AuthStatus>({
    queryKey: keys.authStatus,
    queryFn: async () => {
      const res = await api.get('/auth/status')
      return res.data
    },
    retry: false,
    staleTime: 30_000,
  })
}
