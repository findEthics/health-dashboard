export function EmptyState({ message = 'No data available for this period.' }: { message?: string }) {
  return (
    <div className="flex items-center justify-center h-48 text-gray-500">
      <div className="text-center">
        <p className="text-sm">{message}</p>
      </div>
    </div>
  )
}
