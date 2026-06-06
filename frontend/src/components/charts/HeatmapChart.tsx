import React from 'react'
import ReactECharts from 'echarts-for-react'
import type { EChartsOption } from 'echarts'

interface HeatmapChartProps {
  /** The chart option object. Spread heatmapDefaults to get dark theme defaults. */
  option: EChartsOption
  /** Style for the container. Defaults to { height: 300 } */
  style?: React.CSSProperties
  /** Optional className for the container. */
  className?: string
}

/**
 * HeatmapChart wrapper component.
 *
 * This is a thin wrapper around echarts-for-react that applies consistent sizing and styling.
 * Callers should merge their option with heatmapDefaults to apply dark theme styling:
 *
 * ```tsx
 * import { heatmapDefaults } from './chartDefaults'
 *
 * const option: EChartsOption = {
 *   ...heatmapDefaults,
 *   xAxis: { type: 'category', data: ['Mon', 'Tue', 'Wed'] },
 *   yAxis: { type: 'category', data: ['A', 'B', 'C'] },
 *   visualMap: {
 *     show: true,
 *     min: 0,
 *     max: 100,
 *     inRange: { color: ['#0369a1', '#06b6d4'] }
 *   },
 *   series: [{ data: [[0, 0, 10], [0, 1, 20]], type: 'heatmap' }]
 * }
 *
 * <HeatmapChart option={option} />
 * ```
 */
export function HeatmapChart({ option, style = { height: 300 }, className }: HeatmapChartProps) {
  return (
    <ReactECharts
      option={option}
      style={style}
      className={className}
      opts={{ renderer: 'canvas' }}
    />
  )
}
