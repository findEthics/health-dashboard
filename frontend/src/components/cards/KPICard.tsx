import clsx from 'clsx'

export interface KPICardProps {
  label: string
  value: string | number | null
  unit?: string
  trend?: 'up' | 'down' | 'flat' | null
  trendValue?: string
  subtitle?: string
}

export function KPICard({
  label,
  value,
  unit,
  trend,
  trendValue,
  subtitle,
}: KPICardProps) {
  const getTrendIcon = () => {
    switch (trend) {
      case 'up':
        return <span className="text-green-400">▲</span>
      case 'down':
        return <span className="text-red-400">▼</span>
      case 'flat':
        return <span className="text-gray-400">→</span>
      default:
        return null
    }
  }

  const displayValue = value === null ? '—' : value

  return (
    <div className="bg-gray-800 rounded-lg p-4">
      <div className="text-sm text-gray-400 mb-2">{label}</div>
      <div className="flex items-baseline gap-1 mb-2">
        <div className="text-3xl font-bold text-gray-100">{displayValue}</div>
        {unit && <div className="text-sm text-gray-400">{unit}</div>}
      </div>
      {subtitle && <div className="text-xs text-gray-500 mb-2">{subtitle}</div>}
      {trend && (
        <div className={clsx('text-sm flex items-center gap-1', {
          'text-green-400': trend === 'up',
          'text-red-400': trend === 'down',
          'text-gray-400': trend === 'flat',
        })}>
          {getTrendIcon()}
          {trendValue && <span>{trendValue}</span>}
        </div>
      )}
    </div>
  )
}
