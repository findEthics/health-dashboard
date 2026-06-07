import { useMutation } from '@tanstack/react-query'
import api from '../lib/api'

export interface AssistantResponse {
  output: string
  model_name: string
  context_summary: Record<string, unknown>
  run_id: string
  created_at: string
}

export function useMorningBrief() {
  return useMutation<AssistantResponse, Error>({
    mutationFn: async () => {
      const res = await api.post('/assistant/morning-brief')
      return res.data
    },
  })
}

export function useWeeklyPlan() {
  return useMutation<AssistantResponse, Error>({
    mutationFn: async () => {
      const res = await api.post('/assistant/weekly-plan')
      return res.data
    },
  })
}

export function useNightlyBrief() {
  return useMutation<AssistantResponse, Error>({
    mutationFn: async () => {
      const res = await api.post('/assistant/nightly-brief')
      return res.data
    },
  })
}

export function useChat() {
  return useMutation<AssistantResponse, Error, { message: string; context_range_days?: number }>({
    mutationFn: async ({ message, context_range_days = 30 }) => {
      const res = await api.post('/assistant/chat', { message, context_range_days })
      return res.data
    },
  })
}

export function useExplainChart() {
  return useMutation<AssistantResponse, Error, {
    chart_type: string
    date_range_start: string
    date_range_end: string
    chart_data: Record<string, unknown>
  }>({
    mutationFn: async (body) => {
      const res = await api.post('/assistant/explain-chart', body)
      return res.data
    },
  })
}
