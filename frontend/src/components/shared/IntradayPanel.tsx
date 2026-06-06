import type { EChartsOption } from 'echarts'
import ReactECharts from 'echarts-for-react'
import { LoadingState } from './LoadingState'
import { ErrorState } from './ErrorState'
import { useUIStore } from '../../store/uiStore'

interface IntradayPanelProps {
  title: string
  date: string
  isLoading: boolean
  error: unknown
  chartOption: EChartsOption
  onClose: () => void
}

export function IntradayPanel({
  title,
  date,
  isLoading,
  error,
  chartOption,
  onClose,
}: IntradayPanelProps) {
  const intradayDate = useUIStore((s) => s.intradayDate)

  if (intradayDate === null) {
    return null
  }

  return (
    <>
      <div
        className="fixed inset-0 z-40 bg-black/40"
        onClick={onClose}
        aria-hidden="true"
      />

      <div className="fixed right-0 top-0 z-50 h-full w-96 bg-gray-900 border-l border-gray-700 flex flex-col">
        <div className="flex items-center justify-between border-b border-gray-700 px-6 py-4">
          <div>
            <h2 className="text-lg font-semibold text-white">{title}</h2>
            <p className="text-xs text-gray-400 mt-1">{date}</p>
          </div>
          <button
            onClick={onClose}
            className="text-gray-400 hover:text-gray-200 transition-colors text-xl leading-none"
            aria-label="Close panel"
          >
            ×
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-4">
          {isLoading ? (
            <LoadingState message="Loading…" />
          ) : error ? (
            <ErrorState message="Failed to load data." />
          ) : (
            <ReactECharts option={chartOption} style={{ height: 300 }} />
          )}
        </div>
      </div>
    </>
  )
}
