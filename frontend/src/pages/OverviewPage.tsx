import { useState } from 'react'
import { useOverviewData } from '../hooks/useOverviewData'
import { KPICard } from '../components/cards/KPICard'
import { ChartContainer } from '../components/shared/ChartContainer'
import { AssistantSection } from '../components/sections/AssistantSection'
import { AddWorkoutModal } from '../components/shared/AddWorkoutModal'

export function OverviewPage() {
  const { data, isLoading, error } = useOverviewData()
  const [showAddWorkout, setShowAddWorkout] = useState(false)

  const getTrendSteps = () => {
    if (!data?.steps_7d_avg || !data?.steps_30d_avg) return undefined
    const diff = data.steps_7d_avg - data.steps_30d_avg
    const percentDiff = Math.abs(diff) / data.steps_30d_avg
    if (percentDiff < 0.05) return 'flat'
    return diff > 0 ? 'up' : 'down'
  }

  const getTrendSleep = () => {
    if (!data?.sleep_7d_avg_hours) return undefined
    if (data.sleep_7d_avg_hours >= 7) return 'up'
    if (data.sleep_7d_avg_hours < 6) return 'down'
    return 'flat'
  }

  const getTrendWeight = () => {
    if (data?.weight_change_30d === null || data?.weight_change_30d === undefined) return undefined
    return data.weight_change_30d > 0 ? 'up' : data.weight_change_30d < 0 ? 'down' : 'flat'
  }

  const formatWeightTrendValue = () => {
    if (data?.weight_change_30d === null || data?.weight_change_30d === undefined) return undefined
    const sign = data.weight_change_30d > 0 ? '+' : ''
    return `${sign}${data.weight_change_30d.toFixed(1)} kg`
  }

  const content = (
    <div className="p-4 md:p-6 space-y-6">
      <div className="flex items-center justify-between">
        <div />
        <button
          onClick={() => setShowAddWorkout(true)}
          className="bg-brand-500 hover:bg-brand-600 text-white text-sm font-medium px-3 py-1.5 rounded-lg transition-colors"
        >
          + Add Workout
        </button>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3 md:gap-4">
        <KPICard
          label="Steps"
          value={data?.steps_7d_avg != null ? Math.round(data.steps_7d_avg) : null}
          unit="/day"
          subtitle="7d avg"
          trend={getTrendSteps()}
        />
        <KPICard
          label="Workouts"
          value={data?.workouts_count ?? null}
          unit="sessions"
          subtitle={data?.range_days ? `${data.range_days}d period` : undefined}
        />
        <KPICard
          label="Sleep"
          value={data?.sleep_7d_avg_hours ? parseFloat(data.sleep_7d_avg_hours.toFixed(1)) : null}
          unit="hrs"
          subtitle="7d avg"
          trend={getTrendSleep()}
        />
        <KPICard
          label="Resting HR"
          value={data?.resting_hr_latest ? Math.round(data.resting_hr_latest) : null}
          unit="bpm"
          subtitle="latest"
        />
        <KPICard
          label="Weight"
          value={data?.weight_latest ? parseFloat(data.weight_latest.toFixed(1)) : null}
          unit="kg"
          trendValue={formatWeightTrendValue()}
          trend={getTrendWeight()}
        />
      </div>

      {data?.anomalies && data.anomalies.length > 0 && (
        <div className="space-y-3">
          <h3 className="text-sm font-semibold text-gray-300 uppercase tracking-wide">Anomalies</h3>
          <div className="space-y-2">
            {(data.anomalies as Array<{ metric: string; date: string; value: number; z_score: number }>).map((anomaly, idx) => (
              <div
                key={idx}
                className="bg-amber-950 border border-amber-900 rounded-lg p-3 text-sm text-amber-100"
              >
                <p>
                  {anomaly.metric} on {anomaly.date} — {anomaly.value.toFixed(2)} (z-score:{' '}
                  {anomaly.z_score.toFixed(1)})
                </p>
              </div>
            ))}
          </div>
        </div>
      )}

      <AssistantSection />

      {showAddWorkout && (
        <AddWorkoutModal onClose={() => setShowAddWorkout(false)} />
      )}
    </div>
  )

  return (
    <ChartContainer isLoading={isLoading} error={error} isEmpty={!data || Object.keys(data).length === 0}>
      {content}
    </ChartContainer>
  )
}
