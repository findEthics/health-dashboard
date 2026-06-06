import { useQuery } from '@tanstack/react-query'
import api from '../lib/api'
import { keys } from '../lib/queryKeys'
import { useUIStore } from '../store/uiStore'

export interface DailyDataPoint {
  date: string
  value: number
}

export interface StepsDailyData {
  range_days: number
  data: DailyDataPoint[]
  rolling_7d: DailyDataPoint[]
  rolling_30d: DailyDataPoint[]
}

export function useStepsDailyData() {
  const { dateRange } = useUIStore()
  return useQuery<StepsDailyData>({
    queryKey: keys.stepsDaily(dateRange),
    queryFn: async () => {
      const res = await api.get('/steps/daily', { params: { range: dateRange } })
      return res.data
    },
    staleTime: 60_000,
  })
}
