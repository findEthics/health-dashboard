import { useState } from 'react'

type Metric = 'steps' | 'heart' | 'sleep' | 'workouts' | 'weight'
type Format = 'json' | 'csv'

interface ExportButtonProps {
  metric: Metric
  range?: string
}

export function ExportButton({ metric, range = '30d' }: ExportButtonProps) {
  const [loading, setLoading] = useState(false)

  async function handleExport(format: Format) {
    setLoading(true)
    try {
      const res = await fetch(`/api/export/${metric}?format=${format}&range=${range}`, {
        credentials: 'include',
      })
      if (!res.ok) throw new Error(`Export failed: ${res.status}`)
      const blob = await res.blob()
      const disposition = res.headers.get('Content-Disposition') ?? ''
      const match = disposition.match(/filename="([^"]+)"/)
      const filename = match ? match[1] : `${metric}.${format}`
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = filename
      a.click()
      URL.revokeObjectURL(url)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="flex gap-2 items-center">
      <span className="text-xs text-gray-400">Export:</span>
      <button
        disabled={loading}
        onClick={() => handleExport('json')}
        className="text-xs px-2 py-1 rounded bg-gray-700 hover:bg-gray-600 text-gray-200 disabled:opacity-50"
      >
        JSON
      </button>
      <button
        disabled={loading}
        onClick={() => handleExport('csv')}
        className="text-xs px-2 py-1 rounded bg-gray-700 hover:bg-gray-600 text-gray-200 disabled:opacity-50"
      >
        CSV
      </button>
    </div>
  )
}
