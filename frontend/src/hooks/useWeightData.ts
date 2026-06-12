import { useQuery } from '@tanstack/react-query'
import api from '../lib/api'
import { keys } from '../lib/queryKeys'
import { useUIStore } from '../store/uiStore'

export interface DailyDataPoint {
  date: string
  value: number
}

export interface BodyFatPoint {
  date: string
  body_fat_pct: number | null
  body_fat_7d_avg: number | null
  bmi: number | null
}

export interface WeightData {
  range_days: number
  data: DailyDataPoint[]
  rolling_7d: DailyDataPoint[]
  body_fat: BodyFatPoint[]
}

export function useWeightData() {
  const { dateRange } = useUIStore()
  return useQuery<WeightData>({
    queryKey: keys.weight(dateRange),
    queryFn: async () => {
      const res = await api.get('/weight', { params: { range: dateRange } })
      return res.data
    },
    staleTime: 60_000,
  })
}
