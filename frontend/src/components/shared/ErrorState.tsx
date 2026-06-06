export function ErrorState({ message = 'An error occurred.' }: { message?: string }) {
  return (
    <div className="flex items-center justify-center h-48 text-gray-500">
      <div className="text-center">
        <div className="text-3xl font-bold text-red-500 mx-auto mb-2">✕</div>
        <p className="text-sm">{message}</p>
      </div>
    </div>
  )
}
