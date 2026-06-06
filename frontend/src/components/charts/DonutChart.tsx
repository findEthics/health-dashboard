import React from 'react'
import ReactECharts from 'echarts-for-react'
import type { EChartsOption } from 'echarts'

interface DonutChartProps {
  /** The chart option object. Spread pieDefaults to get dark theme defaults. */
  option: EChartsOption
  /** Style for the container. Defaults to { height: 300 } */
  style?: React.CSSProperties
  /** Optional className for the container. */
  className?: string
}

/**
 * DonutChart wrapper component.
 *
 * This is a thin wrapper around echarts-for-react that applies consistent sizing and styling.
 * Callers should merge their option with pieDefaults to apply dark theme styling:
 *
 * ```tsx
 * import { pieDefaults } from './chartDefaults'
 *
 * const option: EChartsOption = {
 *   ...pieDefaults,
 *   series: [{
 *     type: 'pie',
 *     radius: ['40%', '70%'],
 *     data: [
 *       { value: 1048, name: 'Search' },
 *       { value: 735, name: 'Direct' }
 *     ]
 *   }]
 * }
 *
 * <DonutChart option={option} />
 * ```
 */
export function DonutChart({ option, style = { height: 300 }, className }: DonutChartProps) {
  return (
    <ReactECharts
      option={option}
      style={style}
      className={className}
      opts={{ renderer: 'canvas' }}
    />
  )
}
