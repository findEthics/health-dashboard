import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useUIStore } from '../../store/uiStore';
import { keys } from '../../lib/queryKeys';
import api from '../../lib/api';

const ACTIVITIES = [
  'Walk',
  'Run',
  'Biking',
  'Hiking',
  'Swimming',
  'Strength Training',
  'Yoga',
  'Pilates',
  'Aerobics',
  'HIIT',
  'Calisthenics',
  'Circuit Training',
  'Elliptical',
  'Rowing Machine',
  'Stair Climbing',
  'Kickboxing',
  'Martial Arts',
  'Tennis',
  'Badminton',
  'Basketball',
  'Football (Soccer)',
  'Football (American)',
  'Volleyball (Beach)',
  'Volleyball (Indoor)',
  'Beach Volleyball',
  'Dancing',
  'Skiing',
  'Snowboarding',
  'Surfing',
  'Kayaking',
  'Stand-up Paddleboarding',
  'Rock Climbing',
  'Jump Rope',
  'Treadmill',
  'Indoor Cycling',
  'Indoor Running',
  'Other',
];

interface WorkoutForm {
  activity: string;
  date: string;
  startTime: string;
  endTime: string;
}

function computedDuration(form: WorkoutForm): number | null {
  if (!form.date || !form.startTime || !form.endTime) return null;
  const start = new Date(`${form.date}T${form.startTime}`);
  const end = new Date(`${form.date}T${form.endTime}`);
  const mins = (end.getTime() - start.getTime()) / 60000;
  return mins > 0 ? Math.round(mins) : null;
}

interface AddWorkoutModalProps {
  onClose: () => void;
}

export function AddWorkoutModal({ onClose }: AddWorkoutModalProps) {
  const { dateRange } = useUIStore();
  const queryClient = useQueryClient();

  const blankForm: WorkoutForm = {
    activity: ACTIVITIES[0],
    date: new Date().toISOString().slice(0, 10),
    startTime: '09:00',
    endTime: '09:30',
  };

  const [form, setForm] = useState<WorkoutForm>(blankForm);
  const [formError, setFormError] = useState<string | null>(null);

  const addMutation = useMutation({
    mutationFn: async (f: WorkoutForm) => {
      const start = new Date(`${f.date}T${f.startTime}`).toISOString();
      const end = new Date(`${f.date}T${f.endTime}`).toISOString();
      const res = await api.post('/workouts', {
        activity_name: f.activity,
        start_time: start,
        end_time: end,
      });
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: keys.workouts(dateRange) });
      onClose();
    },
    onError: (err: any) => {
      const detail = err?.response?.data?.detail;
      setFormError(typeof detail === 'string' ? detail : 'Failed to add workout.');
    },
  });

  const duration = computedDuration(form);
  const isFormValid = !!form.date && !!form.startTime && !!form.endTime && duration !== null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
      <div className="bg-gray-900 border border-gray-700 rounded-xl p-6 w-full max-w-md shadow-2xl">
        <h3 className="text-lg font-semibold text-white mb-4">Log a Workout</h3>

        <div className="space-y-3">
          <div>
            <label className="block text-sm text-gray-400 mb-1">Activity</label>
            <select
              value={form.activity}
              onChange={e => setForm(f => ({ ...f, activity: e.target.value }))}
              className="w-full bg-gray-800 border border-gray-700 rounded-md px-3 py-2 text-gray-100 text-sm focus:outline-none focus:border-teal-500"
            >
              {(ACTIVITIES.includes(form.activity) ? ACTIVITIES : [form.activity, ...ACTIVITIES]).map(a => (
                <option key={a} value={a}>{a}</option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-sm text-gray-400 mb-1">Date</label>
            <input
              type="date"
              value={form.date}
              onChange={e => setForm(f => ({ ...f, date: e.target.value }))}
              className="w-full bg-gray-800 border border-gray-700 rounded-md px-3 py-2 text-gray-100 text-sm focus:outline-none focus:border-teal-500"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-sm text-gray-400 mb-1">Start time</label>
              <input
                type="time"
                value={form.startTime}
                onChange={e => setForm(f => ({ ...f, startTime: e.target.value }))}
                className="w-full bg-gray-800 border border-gray-700 rounded-md px-3 py-2 text-gray-100 text-sm focus:outline-none focus:border-teal-500"
              />
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-1">End time</label>
              <input
                type="time"
                value={form.endTime}
                onChange={e => setForm(f => ({ ...f, endTime: e.target.value }))}
                className="w-full bg-gray-800 border border-gray-700 rounded-md px-3 py-2 text-gray-100 text-sm focus:outline-none focus:border-teal-500"
              />
            </div>
          </div>

          <div>
            <label className="block text-sm text-gray-400 mb-1">Duration</label>
            <div className="w-full bg-gray-800/50 border border-gray-700 rounded-md px-3 py-2 text-sm text-gray-400">
              {duration !== null ? `${duration} min` : '—'}
            </div>
          </div>
        </div>

        {formError && (
          <p className="mt-3 text-sm text-red-400">{formError}</p>
        )}

        <div className="mt-5 flex gap-3 justify-end">
          <button
            onClick={onClose}
            className="px-4 py-2 text-sm text-gray-400 hover:text-white transition-colors"
          >
            Cancel
          </button>
          <button
            onClick={() => addMutation.mutate(form)}
            disabled={!isFormValid || addMutation.isPending}
            className="px-4 py-2 text-sm bg-teal-600 hover:bg-teal-500 text-white rounded-md transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
          >
            {addMutation.isPending ? 'Saving…' : 'Save Workout'}
          </button>
        </div>
      </div>
    </div>
  );
}
