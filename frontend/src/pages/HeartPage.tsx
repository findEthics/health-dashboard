import { useMemo } from 'react'
import { EChartsOption } from 'echarts'
import { useHeartDailyData } from '../hooks/useHeartDailyData'
import { useHeartIntradayData } from '../hooks/useHeartIntradayData'
import { useUIStore } from '../store/uiStore'
import { LineChart } from '../components/charts/LineChart'
import { chartWithGridDefaults } from '../components/charts/chartDefaults'
import { ChartContainer } from '../components/shared/ChartContainer'
import { IntradayPanel } from '../components/shared/IntradayPanel'
import { ExportButton } from '../components/shared/ExportButton'

export function HeartPage() {
  const { data: dailyData, isLoading: dailyLoading, error: dailyError } = useHeartDailyData()
  const { data: intradayData, isLoading: intradayLoading, error: intradayError } = useHeartIntradayData()
  const { intradayDate, setIntradayDate } = useUIStore()

  // Resting HR chart option
  const restingChartOption = useMemo<EChartsOption>(() => {
    if (!dailyData?.resting) return {}
    return {
      ...chartWithGridDefaults,
      xAxis: {
        type: 'category',
        data: dailyData.resting.map((p) => p.date),
        boundaryGap: false,
      },
      yAxis: {
        type: 'value',
        name: 'bpm',
        min: 40,
        max: 70,
      },
      series: [
        {
          type: 'line',
          data: dailyData.resting.map((p) => p.value),
          smooth: true,
          symbol: 'circle',
          symbolSize: 4,
          itemStyle: {
            color: '#14b8a6',
          },
          lineStyle: {
            color: '#14b8a6',
            width: 2,
          },
          areaStyle: {
            color: 'rgba(20, 184, 166, 0.1)',
          },
          markLine: {
            silent: true,
            symbol: ['none', 'none'],
            data: [
              {
                yAxis: 60,
                name: 'Threshold',
                lineStyle: {
                  type: 'solid',
                  color: '#ef4444',
                  width: 1.5,
                },
                label: {
                  position: 'insideEndTop',
                  formatter: '60 bpm threshold',
                  color: '#ef4444',
                  fontSize: 11,
                },
              },
            ],
          },
        },
      ],
      tooltip: {
        trigger: 'axis',
        formatter: (params: any) => {
          if (Array.isArray(params) && params.length > 0) {
            const param = params[0]
            return `<div class="text-sm"><div>${param.axisValue}</div><div class="text-teal-400">${param.value} bpm</div></div>`
          }
          return ''
        },
      },
    }
  }, [dailyData?.resting])

  // HR Range chart option (avg vs max)
  const rangeChartOption = useMemo<EChartsOption>(() => {
    if (!dailyData?.average || !dailyData?.maximum) return {}
    return {
      ...chartWithGridDefaults,
      xAxis: {
        type: 'category',
        data: dailyData.average.map((p) => p.date),
        boundaryGap: false,
      },
      yAxis: {
        type: 'value',
        name: 'bpm',
        min: 40,
        max: 170,
      },
      legend: {
        data: ['Avg HR', 'Max HR'],
        textStyle: {
          color: '#d1d5db',
          fontSize: 12,
        },
        bottom: -5,
      },
      series: [
        {
          name: 'Avg HR',
          type: 'line',
          data: dailyData.average.map((p) => p.value),
          smooth: true,
          symbol: 'none',
          lineStyle: {
            color: '#14b8a6',
            width: 2,
          },
          areaStyle: {
            color: 'rgba(20, 184, 166, 0.1)',
          },
        },
        {
          name: 'Max HR',
          type: 'line',
          data: dailyData.maximum.map((p) => p.value),
          smooth: true,
          symbol: 'none',
          lineStyle: {
            color: '#f43f5e',
            width: 2,
          },
          areaStyle: {
            color: 'rgba(244, 63, 94, 0.05)',
          },
        },
      ],
      tooltip: {
        trigger: 'axis',
        formatter: (params: any) => {
          if (Array.isArray(params) && params.length > 0) {
            const date = params[0].axisValue
            const items = params
              .map((p: any) => `<div class="text-${p.color === '#14b8a6' ? 'teal' : 'rose'}-400">${p.seriesName}: ${p.value} bpm</div>`)
              .join('')
            return `<div class="text-sm"><div>${date}</div>${items}</div>`
          }
          return ''
        },
      },
    }
  }, [dailyData?.average, dailyData?.maximum])

  // Intraday chart option
  const intradayChartOption = useMemo<EChartsOption>(() => {
    if (!intradayData?.data) return {}
    return {
      ...chartWithGridDefaults,
      xAxis: {
        type: 'category',
        data: intradayData.data.map((p) => p.time.slice(11, 16)),
        boundaryGap: false,
      },
      yAxis: {
        type: 'value',
        name: 'bpm',
      },
      series: [
        {
          type: 'line',
          data: intradayData.data.map((p) => p.value),
          smooth: true,
          sampling: 'average',
          symbol: 'none',
          lineStyle: {
            color: '#14b8a6',
            width: 2,
          },
          areaStyle: {
            color: 'rgba(20, 184, 166, 0.15)',
          },
        },
      ],
      tooltip: {
        trigger: 'axis',
        formatter: (params: any) => {
          if (Array.isArray(params) && params.length > 0) {
            const param = params[0]
            return `<div class="text-sm"><div>${param.axisValue}</div><div class="text-teal-400">${param.value} bpm</div></div>`
          }
          return ''
        },
      },
    }
  }, [intradayData?.data])

  const handleRestingChartClick = (params: any) => {
    if (params.componentSubType === 'line') {
      setIntradayDate(params.name)
    }
  }

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white mb-1">Heart Rate</h1>
          <p className="text-gray-400 text-sm">Monitor your resting and active heart rate patterns</p>
        </div>
        <ExportButton metric="heart" range="365d" />
      </div>

      {/* Resting Heart Rate Chart */}
      <div>
        <h2 className="text-lg font-semibold text-white mb-4">Resting Heart Rate</h2>
        <ChartContainer isLoading={dailyLoading} error={dailyError}>
          <div style={{ height: '280px' }}>
            <LineChart
              option={restingChartOption}
              style={{ width: '100%', height: '100%' }}
              onEvents={{
                click: handleRestingChartClick,
              }}
            />
          </div>
        </ChartContainer>
      </div>

      {/* HR Range Chart */}
      <div>
        <h2 className="text-lg font-semibold text-white mb-4">Heart Rate Range</h2>
        <ChartContainer isLoading={dailyLoading} error={dailyError}>
          <div style={{ height: '240px' }}>
            <LineChart
              option={rangeChartOption}
              style={{ width: '100%', height: '100%' }}
            />
          </div>
        </ChartContainer>
      </div>

      {/* Intraday Panel */}
      {intradayDate && (
        <IntradayPanel
          title="Intraday Heart Rate"
          date={intradayDate}
          isLoading={intradayLoading}
          error={intradayError}
          chartOption={intradayChartOption}
          onClose={() => setIntradayDate(null)}
        />
      )}
    </div>
  )
}
