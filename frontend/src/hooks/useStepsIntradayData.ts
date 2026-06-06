import { useQuery } from '@tanstack/react-query'
import api from '../lib/api'
import { keys } from '../lib/queryKeys'
import { useUIStore } from '../store/uiStore'

export interface IntradayDataPoint {
  time: string
  value: number
}

export interface StepsIntradayData {
  date: string
  data: IntradayDataPoint[]
  cumulative: IntradayDataPoint[]
}

export function useStepsIntradayData() {
  const { intradayDate } = useUIStore()
  return useQuery<StepsIntradayData>({
    queryKey: keys.stepsIntraday(intradayDate ?? ''),
    queryFn: async () => {
      const res = await api.get('/steps/intraday', {
        params: { date: intradayDate },
      })
      return res.data
    },
    enabled: intradayDate !== null,
    staleTime: 300_000,
  })
}
