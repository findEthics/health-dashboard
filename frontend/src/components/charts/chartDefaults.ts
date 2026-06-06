import type { EChartsOption } from 'echarts'

/**
 * Dark theme defaults for all charts in the health dashboard.
 * Callers should spread this into their options to ensure consistent styling.
 */
export const darkChartDefaults: EChartsOption = {
  backgroundColor: 'transparent',
  textStyle: {
    color: '#9ca3af', // gray-400
  },
  tooltip: {
    backgroundColor: '#1f2937', // gray-800
    borderColor: '#374151', // gray-700
    textStyle: {
      color: '#f9fafb', // gray-50
    },
  },
}

/**
 * Grid layout defaults for bar, line, scatter charts (not pie/donut).
 */
export const gridDefaults = {
  left: 48,
  right: 24,
  top: 24,
  bottom: 48,
  containLabel: true,
}

/**
 * X-axis defaults for bar, line, scatter charts.
 */
export const xAxisDefaults = {
  axisLine: {
    lineStyle: {
      color: '#374151', // gray-700
    },
  },
  splitLine: {
    show: false,
  },
}

/**
 * Y-axis defaults for bar, line, scatter charts.
 */
export const yAxisDefaults = {
  axisLine: {
    show: false,
  },
  splitLine: {
    lineStyle: {
      color: '#1f2937', // gray-900
    },
  },
}

/**
 * Complete defaults for bar, line, and scatter charts.
 * Includes grid, axes, tooltip, and dark background.
 */
export const chartWithGridDefaults: EChartsOption = {
  ...darkChartDefaults,
  grid: gridDefaults,
  xAxis: xAxisDefaults,
  yAxis: yAxisDefaults,
}

/**
 * Defaults for heatmap charts (includes grid and visualMap).
 */
export const heatmapDefaults: EChartsOption = {
  ...chartWithGridDefaults,
  visualMap: {
    show: false,
  },
}

/**
 * Defaults for pie/donut charts (no grid, no axes).
 * Just dark background and tooltip.
 */
export const pieDefaults: EChartsOption = {
  ...darkChartDefaults,
  tooltip: {
    ...darkChartDefaults.tooltip,
    trigger: 'item',
  },
}
