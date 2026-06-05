export const keys = {
  authStatus: ['auth', 'status'] as const,
  syncStatus: ['sync', 'status'] as const,
  syncHistory: (limit: number) => ['sync', 'history', limit] as const,
  overview: (range: string) => ['overview', range] as const,
  stepsDaily: (range: string) => ['steps', 'daily', range] as const,
  stepsIntraday: (date: string) => ['steps', 'intraday', date] as const,
  workouts: (range: string) => ['workouts', range] as const,
  sleep: (range: string) => ['sleep', range] as const,
  heartDaily: (range: string) => ['heart', 'daily', range] as const,
  heartIntraday: (date: string) => ['heart', 'intraday', date] as const,
  weight: (range: string) => ['weight', range] as const,
  correlations: (range: string) => ['correlations', range] as const,
}
