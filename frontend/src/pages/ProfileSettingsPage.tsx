import { useState, useEffect } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import api from '../lib/api'
import { LoadingState } from '../components/shared/LoadingState'

interface WeeklyScheduleDay {
  day: string
  active: boolean
  workout_type: 'Rest' | 'Run' | 'Strength' | 'Cycling' | 'Yoga' | 'Other'
  notes: string
}

interface Goal {
  id: string
  text: string
  target_date: string
}

interface ProfileData {
  weekly_schedule: Record<string, WeeklyScheduleDay>
  short_term_goals: Goal[]
  long_term_goals: Goal[]
  sleep_goal_hours: number
  wake_time: string
  bedtime: string
}

const days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const workoutTypes: Array<'Rest' | 'Run' | 'Strength' | 'Cycling' | 'Yoga' | 'Other'> = [
  'Rest',
  'Run',
  'Strength',
  'Cycling',
  'Yoga',
  'Other',
]

export function ProfileSettingsPage() {
  const qc = useQueryClient()
  const [toast, setToast] = useState<{ message: string; error?: boolean } | null>(null)

  const showToast = (message: string, error = false) => {
    setToast({ message, error })
    setTimeout(() => setToast(null), 4000)
  }

  const [schedule, setSchedule] = useState<Record<string, WeeklyScheduleDay>>({})
  const [shortTermGoals, setShortTermGoals] = useState<Goal[]>([])
  const [longTermGoals, setLongTermGoals] = useState<Goal[]>([])
  const [sleepGoal, setSleepGoal] = useState(7)
  const [wakeTime, setWakeTime] = useState('07:00')
  const [bedtime, setBedtime] = useState('23:00')
  const [newShortGoalText, setNewShortGoalText] = useState('')
  const [newShortGoalDate, setNewShortGoalDate] = useState('')
  const [newLongGoalText, setNewLongGoalText] = useState('')
  const [newLongGoalDate, setNewLongGoalDate] = useState('')

  const { isLoading: profileLoading, data: profileData, isError: profileError } = useQuery({
    queryKey: ['userProfile'],
    queryFn: async () => {
      const res = await api.get('/user/profile')
      return res.data
    },
  })

  useEffect(() => {
    if (profileError) showToast('Failed to load profile', true)
  }, [profileError])

  useEffect(() => {
    if (!profileData) return
    if (profileData.weekly_schedule && Object.keys(profileData.weekly_schedule).length > 0)
      setSchedule(profileData.weekly_schedule)
    setShortTermGoals(profileData.short_term_goals || [])
    setLongTermGoals(profileData.long_term_goals || [])
    if (profileData.sleep_goal_hours != null) setSleepGoal(profileData.sleep_goal_hours)
    // TIME columns from Postgres come as "HH:MM:SS" — trim to "HH:MM" for <input type="time">
    if (profileData.wake_time) setWakeTime(profileData.wake_time.slice(0, 5))
    if (profileData.bedtime) setBedtime(profileData.bedtime.slice(0, 5))
  }, [profileData])

  const saveMutation = useMutation({
    mutationFn: async () => {
      const payload = {
        weekly_schedule: schedule,
        short_term_goals: shortTermGoals,
        long_term_goals: longTermGoals,
        sleep_goal_hours: sleepGoal,
        wake_time: wakeTime,
        bedtime: bedtime,
      }
      await api.post('/user/profile', payload)
    },
    onSuccess: () => {
      showToast('Profile saved successfully')
      qc.invalidateQueries({ queryKey: ['userProfile'] })
    },
    onError: () => showToast('Failed to save profile', true),
  })

  const getOrInitDay = (day: string): WeeklyScheduleDay =>
    schedule[day] ?? { day, active: false, workout_type: 'Rest', notes: '' }

  const handleScheduleToggle = (day: string) => {
    const current = getOrInitDay(day)
    setSchedule({ ...schedule, [day]: { ...current, active: !current.active } })
  }

  const handleWorkoutTypeChange = (day: string, type: typeof workoutTypes[0]) => {
    const current = getOrInitDay(day)
    setSchedule({ ...schedule, [day]: { ...current, workout_type: type } })
  }

  const handleNotesChange = (day: string, notes: string) => {
    const current = getOrInitDay(day)
    setSchedule({ ...schedule, [day]: { ...current, notes } })
  }

  const addShortGoal = () => {
    if (!newShortGoalText.trim() || !newShortGoalDate) {
      showToast('Enter goal text and date', true)
      return
    }
    setShortTermGoals([
      ...shortTermGoals,
      { id: Date.now().toString(), text: newShortGoalText, target_date: newShortGoalDate },
    ])
    setNewShortGoalText('')
    setNewShortGoalDate('')
  }

  const deleteShortGoal = (id: string) => {
    setShortTermGoals(shortTermGoals.filter((g) => g.id !== id))
  }

  const addLongGoal = () => {
    if (!newLongGoalText.trim() || !newLongGoalDate) {
      showToast('Enter goal text and date', true)
      return
    }
    setLongTermGoals([
      ...longTermGoals,
      { id: Date.now().toString(), text: newLongGoalText, target_date: newLongGoalDate },
    ])
    setNewLongGoalText('')
    setNewLongGoalDate('')
  }

  const deleteLongGoal = (id: string) => {
    setLongTermGoals(longTermGoals.filter((g) => g.id !== id))
  }

  const handleSave = () => {
    saveMutation.mutate()
  }

  if (profileLoading) return <LoadingState />

  return (
    <div className="max-w-4xl mx-auto space-y-8">
      <h1 className="text-2xl font-bold text-white">Profile Settings</h1>

      {/* Weekly Schedule */}
      <div className="bg-gray-900 rounded-xl border border-gray-800 p-6">
        <h2 className="font-semibold text-white mb-4">Weekly Schedule</h2>
        <div className="space-y-3">
          {days.map((day) => {
            const dayData = schedule[day] || { day, active: false, workout_type: 'Rest', notes: '' }
            return (
              <div key={day} className="flex flex-col sm:flex-row sm:items-center gap-3 pb-3 border-b border-gray-800 last:border-b-0">
                <div className="flex items-center gap-2 min-w-20">
                  <input
                    type="checkbox"
                    checked={dayData.active}
                    onChange={() => handleScheduleToggle(day)}
                    className="w-4 h-4 rounded border-gray-600 bg-gray-800 cursor-pointer accent-brand-500"
                  />
                  <span className="text-sm font-medium text-gray-300 w-20">{day}</span>
                </div>
                <select
                  value={dayData.workout_type}
                  onChange={(e) => handleWorkoutTypeChange(day, e.target.value as typeof workoutTypes[0])}
                  disabled={!dayData.active}
                  className="flex-1 min-w-0 bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white disabled:opacity-50 disabled:cursor-not-allowed focus:outline-none focus:border-brand-500"
                >
                  {workoutTypes.map((type) => (
                    <option key={type} value={type}>
                      {type}
                    </option>
                  ))}
                </select>
                <input
                  type="text"
                  placeholder="Notes (optional)"
                  value={dayData.notes}
                  onChange={(e) => handleNotesChange(day, e.target.value)}
                  disabled={!dayData.active}
                  className="flex-1 min-w-0 bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-600 disabled:opacity-50 disabled:cursor-not-allowed focus:outline-none focus:border-brand-500"
                />
              </div>
            )
          })}
        </div>
      </div>

      {/* Goals */}
      <div className="bg-gray-900 rounded-xl border border-gray-800 p-6">
        <h2 className="font-semibold text-white mb-6">Goals</h2>

        {/* Short-term goals */}
        <div className="mb-8">
          <h3 className="text-sm font-medium text-gray-400 mb-3">Short-term goals</h3>
          <div className="space-y-2 mb-4">
            {shortTermGoals.map((goal) => (
              <div key={goal.id} className="flex items-center justify-between gap-3 bg-gray-800 rounded-lg p-3">
                <div className="flex-1 min-w-0">
                  <p className="text-sm text-gray-200">{goal.text}</p>
                  <p className="text-xs text-gray-500">Target: {new Date(goal.target_date).toLocaleDateString()}</p>
                </div>
                <button
                  onClick={() => deleteShortGoal(goal.id)}
                  className="shrink-0 px-2 py-1 text-xs text-red-400 hover:bg-red-900/30 rounded transition-colors"
                >
                  Delete
                </button>
              </div>
            ))}
          </div>
          <div className="flex flex-col sm:flex-row gap-2">
            <input
              type="text"
              placeholder="Goal text"
              value={newShortGoalText}
              onChange={(e) => setNewShortGoalText(e.target.value)}
              className="flex-1 bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-600 focus:outline-none focus:border-brand-500"
            />
            <input
              type="date"
              value={newShortGoalDate}
              onChange={(e) => setNewShortGoalDate(e.target.value)}
              className="flex-1 sm:flex-none bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-brand-500"
            />
            <button
              onClick={addShortGoal}
              className="px-4 py-2 bg-brand-500 hover:bg-brand-600 text-white text-sm font-medium rounded-lg transition-colors"
            >
              Add
            </button>
          </div>
        </div>

        {/* Long-term goals */}
        <div>
          <h3 className="text-sm font-medium text-gray-400 mb-3">Long-term goals</h3>
          <div className="space-y-2 mb-4">
            {longTermGoals.map((goal) => (
              <div key={goal.id} className="flex items-center justify-between gap-3 bg-gray-800 rounded-lg p-3">
                <div className="flex-1 min-w-0">
                  <p className="text-sm text-gray-200">{goal.text}</p>
                  <p className="text-xs text-gray-500">Target: {new Date(goal.target_date).toLocaleDateString()}</p>
                </div>
                <button
                  onClick={() => deleteLongGoal(goal.id)}
                  className="shrink-0 px-2 py-1 text-xs text-red-400 hover:bg-red-900/30 rounded transition-colors"
                >
                  Delete
                </button>
              </div>
            ))}
          </div>
          <div className="flex flex-col sm:flex-row gap-2">
            <input
              type="text"
              placeholder="Goal text"
              value={newLongGoalText}
              onChange={(e) => setNewLongGoalText(e.target.value)}
              className="flex-1 bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-600 focus:outline-none focus:border-brand-500"
            />
            <input
              type="date"
              value={newLongGoalDate}
              onChange={(e) => setNewLongGoalDate(e.target.value)}
              className="flex-1 sm:flex-none bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-brand-500"
            />
            <button
              onClick={addLongGoal}
              className="px-4 py-2 bg-brand-500 hover:bg-brand-600 text-white text-sm font-medium rounded-lg transition-colors"
            >
              Add
            </button>
          </div>
        </div>
      </div>

      {/* Sleep Preferences */}
      <div className="bg-gray-900 rounded-xl border border-gray-800 p-6">
        <h2 className="font-semibold text-white mb-4">Sleep Preferences</h2>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div>
            <label className="block text-xs text-gray-400 mb-2">Sleep goal (hours)</label>
            <input
              type="number"
              min="4"
              max="12"
              step="0.5"
              value={sleepGoal}
              onChange={(e) => setSleepGoal(parseFloat(e.target.value))}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-brand-500"
            />
          </div>
          <div>
            <label className="block text-xs text-gray-400 mb-2">Wake time</label>
            <input
              type="time"
              value={wakeTime}
              onChange={(e) => setWakeTime(e.target.value)}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-brand-500"
            />
          </div>
          <div>
            <label className="block text-xs text-gray-400 mb-2">Bedtime</label>
            <input
              type="time"
              value={bedtime}
              onChange={(e) => setBedtime(e.target.value)}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-brand-500"
            />
          </div>
        </div>
      </div>

      {/* Save button */}
      <div className="flex justify-end">
        <button
          onClick={handleSave}
          disabled={saveMutation.isPending}
          className="px-6 py-3 bg-brand-500 hover:bg-brand-600 disabled:opacity-50 text-white font-medium rounded-lg transition-colors"
        >
          {saveMutation.isPending ? 'Saving…' : 'Save Profile'}
        </button>
      </div>

      {/* Toast */}
      {toast && (
        <div
          className={`fixed bottom-6 right-6 px-4 py-3 rounded-lg text-sm font-medium shadow-lg z-50 ${
            toast.error ? 'bg-red-800 text-red-100' : 'bg-gray-800 text-white'
          }`}
        >
          {toast.message}
        </div>
      )}
    </div>
  )
}
