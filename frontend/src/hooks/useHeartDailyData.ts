import { useQuery } from '@tanstack/react-query'
import api from '../lib/api'
import { keys } from '../lib/queryKeys'
import { useUIStore } from '../store/uiStore'

export interface DailyDataPoint {
  date: string
  value: number
}

export interface HeartDailyData {
  range_days: number
  resting: DailyDataPoint[]
  average: DailyDataPoint[]
  maximum: DailyDataPoint[]
}

export function useHeartDailyData() {
  const { dateRange } = useUIStore()
  return useQuery<HeartDailyData>({
    queryKey: keys.heartDaily(dateRange),
    queryFn: async () => {
      const res = await api.get('/heart/daily', { params: { range: dateRange } })
      return res.data
    },
    staleTime: 60_000,
  })
}
