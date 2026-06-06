import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  withCredentials: true,
  headers: { 'Content-Type': 'application/json' },
})

api.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response?.status === 401) {
      window.location.href = '/connect'
    }
    return Promise.reject(err)
  }
)

export const deleteHealthData = () => api.delete('/auth/data')
export const deleteAccount = () => api.delete('/auth/account')

export type ExportMetric = 'steps' | 'heart' | 'sleep' | 'workouts' | 'weight'
export type ExportFormat = 'json' | 'csv'

export function exportMetricUrl(metric: ExportMetric, format: ExportFormat, range = '30d') {
  return `/api/export/${metric}?format=${format}&range=${range}`
}

export default api
