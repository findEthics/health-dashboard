import { useQuery } from '@tanstack/react-query'
import api from '../lib/api'
import { keys } from '../lib/queryKeys'
import { useUIStore } from '../store/uiStore'

export interface IntradayDataPoint {
  time: string
  value: number
}

export interface HeartIntradayData {
  date: string
  data: IntradayDataPoint[]
}

export function useHeartIntradayData() {
  const { intradayDate } = useUIStore()
  return useQuery<HeartIntradayData>({
    queryKey: keys.heartIntraday(intradayDate ?? ''),
    queryFn: async () => {
      const res = await api.get('/heart/intraday', {
        params: { date: intradayDate },
      })
      return res.data
    },
    enabled: intradayDate !== null,
    staleTime: 300_000,
  })
}
