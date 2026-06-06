import React from 'react'
import ReactECharts from 'echarts-for-react'
import type { EChartsOption } from 'echarts'

interface BarChartProps {
  /** The chart option object. Spread chartWithGridDefaults to get dark theme defaults. */
  option: EChartsOption
  /** Style for the container. Defaults to { height: 300 } */
  style?: React.CSSProperties
  /** Optional className for the container. */
  className?: string
}

/**
 * BarChart wrapper component.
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
 *   series: [{ data: [120, 200, 150], type: 'bar' }]
 * }
 *
 * <BarChart option={option} />
 * ```
 */
export function BarChart({ option, style = { height: 300 }, className }: BarChartProps) {
  return (
    <ReactECharts
      option={option}
      style={style}
      className={className}
      opts={{ renderer: 'canvas' }}
    />
  )
}
