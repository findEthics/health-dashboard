import { useQuery } from '@tanstack/react-query'
import api from '../lib/api'
import { keys } from '../lib/queryKeys'
import { useUIStore } from '../store/uiStore'

export interface SleepSession {
  id: string
  title: string
  start_time: string
  end_time: string
  duration_minutes: number
  duration_hours: number
}

export interface DailyDuration {
  date: string
  value: number
}

export interface SleepData {
  range_days: number
  sessions: SleepSession[]
  daily_duration: DailyDuration[]
}

export function useSleepData() {
  const { dateRange } = useUIStore()
  return useQuery<SleepData>({
    queryKey: keys.sleep(dateRange),
    queryFn: async () => {
      const res = await api.get('/sleep', { params: { range: dateRange } })
      return res.data
    },
    staleTime: 60_000,
  })
}
