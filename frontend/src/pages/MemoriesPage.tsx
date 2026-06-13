import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import api from '../lib/api'

interface Memory {
  id: string
  content: string
  category: string
  source: string
  created_at: string
}

const CATEGORY_COLORS: Record<string, string> = {
  injury: 'bg-red-500/20 text-red-400',
  goal: 'bg-brand-500/20 text-brand-400',
  preference: 'bg-purple-500/20 text-purple-400',
  lifestyle: 'bg-green-500/20 text-green-400',
  schedule: 'bg-yellow-500/20 text-yellow-400',
  other: 'bg-gray-500/20 text-gray-400',
}

export function MemoriesPage() {
  const qc = useQueryClient()
  const [newContent, setNewContent] = useState('')
  const [newCategory, setNewCategory] = useState('other')
  const [toast, setToast] = useState<{ message: string; error?: boolean } | null>(null)

  const showToast = (message: string, error = false) => {
    setToast({ message, error })
    setTimeout(() => setToast(null), 4000)
  }

  const { data: memories, isLoading, isError } = useQuery<Memory[]>({
    queryKey: ['memories'],
    queryFn: async () => {
      const res = await api.get('/user/memories')
      return res.data
    },
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.delete(`/user/memories/${id}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['memories'] })
      showToast('Memory deleted')
    },
    onError: () => showToast('Failed to delete', true),
  })

  const addMutation = useMutation({
    mutationFn: () => api.post('/user/memories', { content: newContent.trim(), category: newCategory }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['memories'] })
      setNewContent('')
      setNewCategory('other')
      showToast('Memory saved')
    },
    onError: () => showToast('Failed to save', true),
  })

  const grouped = (Array.isArray(memories) ? memories : []).reduce<Record<string, Memory[]>>((acc, m) => {
    ;(acc[m.category] ??= []).push(m)
    return acc
  }, {})

  return (
    <div className="p-4 md:p-6 max-w-2xl mx-auto space-y-6">
      {toast && (
        <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-md text-sm font-medium shadow-lg ${toast.error ? 'bg-red-600 text-white' : 'bg-green-600 text-white'}`}>
          {toast.message}
        </div>
      )}

      <div>
        <h1 className="text-xl font-semibold text-white">Memories</h1>
        <p className="text-sm text-gray-400 mt-1">
          Facts the AI has learned from your conversations. Used to personalise briefs and chat responses.
        </p>
      </div>

      {/* Add manual memory */}
      <div className="bg-gray-800 rounded-lg p-4 space-y-3">
        <h2 className="text-sm font-medium text-gray-300">Add a memory</h2>
        <textarea
          className="w-full bg-gray-700 border border-gray-600 rounded-md px-3 py-2 text-sm text-white placeholder-gray-500 resize-none focus:outline-none focus:border-brand-500"
          rows={2}
          placeholder="e.g. I have a left knee injury and avoid running"
          value={newContent}
          onChange={(e) => setNewContent(e.target.value)}
        />
        <div className="flex items-center gap-3">
          <select
            className="bg-gray-700 border border-gray-600 rounded-md px-3 py-1.5 text-sm text-white focus:outline-none focus:border-brand-500"
            value={newCategory}
            onChange={(e) => setNewCategory(e.target.value)}
          >
            {Object.keys(CATEGORY_COLORS).map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
          <button
            onClick={() => addMutation.mutate()}
            disabled={!newContent.trim() || addMutation.isPending}
            className="px-4 py-1.5 bg-brand-500 hover:bg-brand-600 disabled:opacity-40 text-white text-sm rounded-md transition-colors"
          >
            {addMutation.isPending ? 'Saving…' : 'Save'}
          </button>
        </div>
      </div>

      {/* Memory list */}
      {isLoading ? (
        <p className="text-gray-400 text-sm">Loading…</p>
      ) : isError ? (
        <p className="text-red-400 text-sm">Failed to load memories.</p>
      ) : !Array.isArray(memories) || !memories.length ? (
        <div className="bg-gray-800 rounded-lg p-6 text-center text-gray-400 text-sm">
          No memories yet. They are extracted automatically from your chat conversations.
        </div>
      ) : (
        <div className="space-y-4">
          {Object.entries(grouped).map(([category, items]) => (
            <div key={category}>
              <h3 className="text-xs font-medium text-gray-500 uppercase tracking-wider mb-2">{category}</h3>
              <div className="space-y-2">
                {items.map((m) => (
                  <div key={m.id} className="bg-gray-800 rounded-lg px-4 py-3 flex items-start gap-3">
                    <span className={`mt-0.5 px-2 py-0.5 rounded text-xs font-medium flex-shrink-0 ${CATEGORY_COLORS[m.category] ?? CATEGORY_COLORS.other}`}>
                      {m.source === 'manual' ? 'manual' : 'chat'}
                    </span>
                    <p className="text-sm text-gray-200 flex-1">{m.content}</p>
                    <button
                      onClick={() => deleteMutation.mutate(m.id)}
                      disabled={deleteMutation.isPending}
                      className="text-gray-600 hover:text-red-400 transition-colors text-lg leading-none flex-shrink-0"
                      aria-label="Delete"
                    >
                      ×
                    </button>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
