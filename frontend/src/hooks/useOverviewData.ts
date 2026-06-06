import { useQuery } from '@tanstack/react-query'
import api from '../lib/api'
import { keys } from '../lib/queryKeys'
import { useUIStore } from '../store/uiStore'

export interface OverviewData {
  range_days: number
  steps_total: number
  steps_7d_avg: number
  steps_30d_avg: number
  workouts_count: number
  workout_minutes_avg: number
  sleep_7d_avg_hours: number
  resting_hr_latest: number
  resting_hr_7d_avg: number
  weight_latest: number
  weight_change_30d: number
  anomalies: []
  correlations: []
}

export function useOverviewData() {
  const { dateRange } = useUIStore()
  return useQuery<OverviewData>({
    queryKey: keys.overview(dateRange),
    queryFn: async () => {
      const res = await api.get('/overview', { params: { range: dateRange } })
      return res.data
    },
    staleTime: 60_000,
  })
}
