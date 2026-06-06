import { useQuery } from '@tanstack/react-query'
import api from '../lib/api'
import { keys } from '../lib/queryKeys'
import { useUIStore } from '../store/uiStore'

export interface SleepVsSteps {
  date: string
  sleep_hours: number
  next_day_steps: number
}

export interface SleepVsRHR {
  date: string
  sleep_hours: number
  next_day_rhr: number
}

export interface StepsVsWeight {
  date: string
  steps: number
  weight_kg: number
}

export interface CorrelationsData {
  range_days: number
  sleep_vs_next_day_steps: SleepVsSteps[]
  sleep_vs_next_day_rhr: SleepVsRHR[]
  steps_vs_weight_30d: StepsVsWeight[]
}

export function useCorrelationsData() {
  const { dateRange } = useUIStore()
  return useQuery<CorrelationsData>({
    queryKey: keys.correlations(dateRange),
    queryFn: async () => {
      const res = await api.get('/correlations', { params: { range: dateRange } })
      return res.data
    },
    staleTime: 60_000,
  })
}
