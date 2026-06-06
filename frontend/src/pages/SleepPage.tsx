import { useMemo } from 'react'
import type { EChartsOption } from 'echarts'
import { useSleepData } from '../hooks/useSleepData'
import { LineChart } from '../components/charts/LineChart'
import { BarChart } from '../components/charts/BarChart'
import { ScatterChart } from '../components/charts/ScatterChart'
import { chartWithGridDefaults } from '../components/charts/chartDefaults'
import { ChartContainer } from '../components/shared/ChartContainer'
import { ExportButton } from '../components/shared/ExportButton'

export function SleepPage() {
  const { data, isLoading, error } = useSleepData()

  // Compute 7-day rolling average
  const rollingAverage = useMemo(() => {
    if (!data?.daily_duration) return []
    return data.daily_duration.map((_, i) => {
      const start = Math.max(0, i - 6)
      const window = data.daily_duration.slice(start, i + 1).filter((d) => d.value !== null)
      if (window.length === 0) return null
      const sum = window.reduce((acc, d) => acc + (d.value || 0), 0)
      return sum / window.length / 60 // Convert to hours
    })
  }, [data?.daily_duration])

  // Section 1: Sleep Duration Line Chart option
  const sleepDurationOption: EChartsOption = useMemo(() => {
    if (!data?.daily_duration) return {}
    const dates = data.daily_duration.map((d) => d.date)
    const rawValues = data.daily_duration.map((d) => (d.value !== null ? d.value / 60 : null))

    return {
      ...chartWithGridDefaults,
      xAxis: {
        ...chartWithGridDefaults.xAxis,
        type: 'category',
        data: dates,
      },
      yAxis: {
        ...chartWithGridDefaults.yAxis,
        type: 'value',
        axisLabel: {
          formatter: '{value} hrs',
        },
      },
      tooltip: {
        ...chartWithGridDefaults.tooltip,
        trigger: 'axis',
      },
      series: [
        {
          name: 'Nightly Duration',
          data: rawValues,
          type: 'line',
          smooth: true,
          stroke: true,
          lineStyle: {
            color: '#14b8a6', // teal
            width: 2,
          },
          itemStyle: {
            color: '#14b8a6',
            borderRadius: 2,
          },
          symbol: 'circle',
          symbolSize: 4,
        },
        {
          name: '7d Average',
          data: rollingAverage,
          type: 'line',
          smooth: true,
          lineStyle: {
            color: '#f59e0b', // amber
            type: 'dashed',
            width: 2,
          },
          symbol: 'none',
        },
      ],
      markLine: {
        symbol: 'none',
        lineStyle: {
          color: '#9ca3af', // gray-400
          type: 'dashed',
          width: 1,
        },
        label: {
          position: 'end',
          formatter: '7 hr goal',
          color: '#9ca3af',
        },
        data: [{ yAxis: 7 }],
      },
    }
  }, [data?.daily_duration, rollingAverage])

  // Section 2a: Weekday vs Weekend Average bar chart option
  const weekdayAvgOption: EChartsOption = useMemo(() => {
    if (!data?.daily_duration) return {}

    const dayOfWeekMap: { [key: number]: number[] } = {
      0: [], // Sunday
      1: [], // Monday
      2: [], // Tuesday
      3: [], // Wednesday
      4: [], // Thursday
      5: [], // Friday
      6: [], // Saturday
    }

    data.daily_duration.forEach((d) => {
      if (d.value !== null) {
        const date = new Date(d.date)
        const dayOfWeek = date.getDay()
        dayOfWeekMap[dayOfWeek].push(d.value / 60) // Convert to hours
      }
    })

    const avgByDay = [0, 1, 2, 3, 4, 5, 6].map((day) => {
      const values = dayOfWeekMap[day]
      return values.length > 0 ? values.reduce((a, b) => a + b, 0) / values.length : 0
    })

    const colors = [
      '#f59e0b', // Sunday - amber
      '#14b8a6', // Monday - teal
      '#14b8a6', // Tuesday - teal
      '#14b8a6', // Wednesday - teal
      '#14b8a6', // Thursday - teal
      '#14b8a6', // Friday - teal
      '#f59e0b', // Saturday - amber
    ]

    return {
      ...chartWithGridDefaults,
      xAxis: {
        ...chartWithGridDefaults.xAxis,
        type: 'category',
        data: ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'],
      },
      yAxis: {
        ...chartWithGridDefaults.yAxis,
        type: 'value',
        axisLabel: {
          formatter: '{value} hrs',
        },
      },
      tooltip: {
        ...chartWithGridDefaults.tooltip,
        trigger: 'axis',
      },
      series: [
        {
          data: avgByDay.map((val, idx) => ({
            value: val,
            itemStyle: {
              color: colors[idx],
            },
          })),
          type: 'bar',
        },
      ],
    }
  }, [data?.daily_duration])

  // Section 2b: Bedtime scatter plot option
  const bedtimeScatterOption: EChartsOption = useMemo(() => {
    if (!data?.sessions) return {}

    const scatterData = data.sessions.map((session) => {
      const startTime = new Date(session.start_time)
      const hour = startTime.getHours() + startTime.getMinutes() / 60
      const durationHours = session.duration_hours
      return [hour, durationHours]
    })

    return {
      ...chartWithGridDefaults,
      xAxis: {
        ...chartWithGridDefaults.xAxis,
        type: 'value',
        min: 0,
        max: 24,
        axisLabel: {
          formatter: (val: number) => {
            const h = Math.floor(val)
            return `${h}:00`
          },
        },
        name: 'Bedtime',
      },
      yAxis: {
        ...chartWithGridDefaults.yAxis,
        type: 'value',
        axisLabel: {
          formatter: '{value} hrs',
        },
        name: 'Duration (hrs)',
      },
      tooltip: {
        ...chartWithGridDefaults.tooltip,
        trigger: 'item',
        formatter: (params: any) => {
          if (params.componentSubType === 'scatter') {
            const h = Math.floor(params.value[0])
            const m = Math.round((params.value[0] % 1) * 60)
            const time = `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`
            return `Bedtime: ${time}<br/>Duration: ${params.value[1].toFixed(1)} hrs`
          }
          return ''
        },
      },
      series: [
        {
          data: scatterData,
          type: 'scatter',
          symbolSize: 8,
          itemStyle: {
            color: '#14b8a6', // teal
            opacity: 0.7,
          },
        },
      ],
    }
  }, [data?.sessions])

  // Section 3: KPI stats
  const kpiStats = useMemo(() => {
    if (!data?.daily_duration) {
      return { avgDuration: 0, nightsTracked: 0, goalNights: 0 }
    }

    const validValues = data.daily_duration.filter((d) => d.value !== null).map((d) => d.value / 60)
    const avgDuration = validValues.length > 0 ? validValues.reduce((a, b) => a + b, 0) / validValues.length : 0
    const nightsTracked = validValues.length
    const goalNights = validValues.filter((v) => v >= 7).length

    return { avgDuration, nightsTracked, goalNights }
  }, [data?.daily_duration])

  return (
    <ChartContainer isLoading={isLoading} error={error} isEmpty={!data?.daily_duration?.length}>
      <div className="p-6 space-y-6">
        {/* Page header */}
        <div className="flex items-center justify-between">
          <h1 className="text-3xl font-bold text-white">Sleep</h1>
          <ExportButton metric="sleep" range="365d" />
        </div>
        {/* KPI Stats Row */}
        <div className="grid grid-cols-3 gap-4">
          <div className="bg-gray-900 rounded-lg p-4 border border-gray-800">
            <p className="text-gray-400 text-sm mb-1">Avg Duration</p>
            <p className="text-2xl font-semibold text-teal-400">{kpiStats.avgDuration.toFixed(1)} hrs</p>
          </div>
          <div className="bg-gray-900 rounded-lg p-4 border border-gray-800">
            <p className="text-gray-400 text-sm mb-1">Nights Tracked</p>
            <p className="text-2xl font-semibold text-teal-400">{kpiStats.nightsTracked}</p>
          </div>
          <div className="bg-gray-900 rounded-lg p-4 border border-gray-800">
            <p className="text-gray-400 text-sm mb-1">Goal Nights (≥7hr)</p>
            <p className="text-2xl font-semibold text-amber-400">{kpiStats.goalNights}</p>
          </div>
        </div>

        {/* Section 1: Sleep Duration Line Chart */}
        <div>
          <h2 className="text-xl font-semibold text-white mb-4">Sleep Duration Trend</h2>
          <LineChart option={sleepDurationOption} style={{ height: 280 }} />
        </div>

        {/* Section 2: Weekday vs Weekend & Bedtime Scatter */}
        <div>
          <h2 className="text-xl font-semibold text-white mb-4">Sleep Patterns</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <h3 className="text-sm font-medium text-gray-400 mb-2">Avg by Day of Week</h3>
              <BarChart option={weekdayAvgOption} style={{ height: 240 }} />
            </div>
            <div>
              <h3 className="text-sm font-medium text-gray-400 mb-2">Bedtime vs Duration</h3>
              <ScatterChart option={bedtimeScatterOption} style={{ height: 240 }} />
            </div>
          </div>
        </div>
      </div>
    </ChartContainer>
  )
}
