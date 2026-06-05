export function OverviewPage() {
  return (
    <div>
      <h1 className="text-2xl font-bold text-white mb-6">Overview</h1>
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        {['Steps', 'Workouts', 'Sleep', 'Heart Rate', 'Weight'].map((m) => (
          <div key={m} className="bg-gray-900 rounded-xl p-4 border border-gray-800">
            <p className="text-xs text-gray-500 uppercase tracking-wide">{m}</p>
            <p className="text-2xl font-bold text-white mt-1">—</p>
          </div>
        ))}
      </div>
      <p className="mt-8 text-gray-500 text-sm">
        Full analytics charts will appear in Phase 3. Connect your account and complete a sync to start.
      </p>
    </div>
  )
}
