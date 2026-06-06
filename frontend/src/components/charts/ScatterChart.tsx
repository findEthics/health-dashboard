import React from 'react'
import ReactECharts from 'echarts-for-react'
import type { EChartsOption } from 'echarts'

interface ScatterChartProps {
  /** The chart option object. Spread chartWithGridDefaults to get dark theme defaults. */
  option: EChartsOption
  /** Style for the container. Defaults to { height: 300 } */
  style?: React.CSSProperties
  /** Optional className for the container. */
  className?: string
}

/**
 * ScatterChart wrapper component.
 *
 * This is a thin wrapper around echarts-for-react that applies consistent sizing and styling.
 * Callers should merge their option with chartWithGridDefaults to apply dark theme styling:
 *
 * ```tsx
 * import { chartWithGridDefaults } from './chartDefaults'
 *
 * const option: EChartsOption = {
 *   ...chartWithGridDefaults,
 *   xAxis: { type: 'value' },
 *   yAxis: { type: 'value' },
 *   series: [{ data: [[10, 20], [30, 40], [50, 60]], type: 'scatter' }]
 * }
 *
 * <ScatterChart option={option} />
 * ```
 */
export function ScatterChart({ option, style = { height: 300 }, className }: ScatterChartProps) {
  return (
    <ReactECharts
      option={option}
      style={style}
      className={className}
      opts={{ renderer: 'canvas' }}
    />
  )
}
