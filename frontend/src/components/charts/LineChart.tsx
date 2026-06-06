import React from 'react'
import ReactECharts from 'echarts-for-react'
import type { EChartsOption } from 'echarts'

interface LineChartProps {
  option: EChartsOption
  style?: React.CSSProperties
  className?: string
  onEvents?: Record<string, (params: unknown) => void>
}

/**
 * LineChart wrapper component.
 *
 * This is a thin wrapper around echarts-for-react that applies consistent sizing and styling.
 * Callers should merge their option with chartWithGridDefaults to apply dark theme styling:
 *
 * ```tsx
 * import { chartWithGridDefaults } from './chartDefaults'
 *
 * const option: EChartsOption = {
 *   ...chartWithGridDefaults,
 *   xAxis: { type: 'category', data: ['Mon', 'Tue', 'Wed'] },
 *   yAxis: { type: 'value' },
 *   series: [{ data: [120, 200, 150], type: 'line', smooth: true }]
 * }
 *
 * <LineChart option={option} />
 * ```
 */
export function LineChart({ option, style = { height: 300 }, className, onEvents }: LineChartProps) {
  return (
    <ReactECharts
      option={option}
      style={style}
      className={className}
      opts={{ renderer: 'canvas' }}
      onEvents={onEvents}
    />
  )
}
