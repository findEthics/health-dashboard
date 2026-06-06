import { LoadingState } from './LoadingState'
import { ErrorState } from './ErrorState'
import { EmptyState } from './EmptyState'

interface ChartContainerProps {
  isLoading: boolean
  error: unknown
  isEmpty?: boolean
  emptyMessage?: string
  children: React.ReactNode
  className?: string
}

export function ChartContainer({
  isLoading,
  error,
  isEmpty = false,
  emptyMessage,
  children,
  className,
}: ChartContainerProps) {
  if (isLoading) {
    return <LoadingState />
  }

  if (error) {
    return <ErrorState message="Failed to load data." />
  }

  if (isEmpty) {
    return <EmptyState message={emptyMessage} />
  }

  return <div className={className}>{children}</div>
}
