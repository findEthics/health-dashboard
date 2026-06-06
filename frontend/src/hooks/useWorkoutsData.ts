import { useQuery } from '@tanstack/react-query'
import api from '../lib/api'
import { keys } from '../lib/queryKeys'
import { useUIStore } from '../store/uiStore'

export interface WorkoutSession {
  id: string
  title: string
  start_time: string
  end_time: string
  duration_minutes: number
  activity_name: string
}

export interface WeeklyLoad {
  week: string
  minutes: number
}

export interface TypeDistribution {
  activity: string
  count: number
}

export interface WorkoutsData {
  range_days: number
  sessions: WorkoutSession[]
  weekly_load: WeeklyLoad[]
  type_distribution: TypeDistribution[]
}

export function useWorkoutsData() {
  const { dateRange } = useUIStore()
  return useQuery<WorkoutsData>({
    queryKey: keys.workouts(dateRange),
    queryFn: async () => {
      const res = await api.get('/workouts', { params: { range: dateRange } })
      return res.data
    },
    staleTime: 60_000,
  })
}
