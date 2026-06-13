import React, { useMemo, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useWorkoutsData } from '../hooks/useWorkoutsData';
import { LineChart } from '../components/charts/LineChart';
import { DonutChart } from '../components/charts/DonutChart';
import { BarChart } from '../components/charts/BarChart';
import { ChartContainer } from '../components/shared/ChartContainer';
import { ExportButton } from '../components/shared/ExportButton';
import { chartWithGridDefaults, pieDefaults } from '../components/charts/chartDefaults';
import { keys } from '../lib/queryKeys';
import { useUIStore } from '../store/uiStore';
import api from '../lib/api';
import type { EChartsOption } from 'echarts';

const ACTIVITIES = [
  'Running',
  'Walking',
  'Cycling',
  'Swimming',
  'Strength Training',
  'Yoga',
  'Pilates',
  'HIIT',
  'Beach Volleyball',
  'Basketball',
  'Football',
  'Tennis',
  'Hiking',
  'Rowing',
  'Jump Rope',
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

export function WorkoutsPage() {
  const { data, isLoading, error } = useWorkoutsData();
  const { dateRange } = useUIStore();
  const queryClient = useQueryClient();

  const blankForm: WorkoutForm = {
    activity: ACTIVITIES[0],
    date: new Date().toISOString().slice(0, 10),
    startTime: '09:00',
    endTime: '09:30',
  };

  const [showModal, setShowModal] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState<WorkoutForm>(blankForm);
  const [formError, setFormError] = useState<string | null>(null);
  const [expandedRowId, setExpandedRowId] = useState<string | null>(null);

  function openAdd() {
    setEditingId(null);
    setForm(blankForm);
    setFormError(null);
    setShowModal(true);
  }

  function openEdit(session: { id: string; activity_name: string; start_time: string; end_time: string }) {
    const start = new Date(session.start_time);
    const end = new Date(session.end_time);
    // Normalise activity to known list or keep as-is for freeform
    const activity = ACTIVITIES.includes(session.activity_name) ? session.activity_name : session.activity_name;
    setEditingId(session.id);
    setForm({
      activity,
      date: start.toLocaleDateString('en-CA'),
      startTime: start.toTimeString().slice(0, 5),
      endTime: end.toTimeString().slice(0, 5),
    });
    setFormError(null);
    setShowModal(true);
  }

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
      setShowModal(false);
      setFormError(null);
    },
    onError: (err: any) => {
      const detail = err?.response?.data?.detail;
      setFormError(typeof detail === 'string' ? detail : 'Failed to add workout.');
    },
  });

  const editMutation = useMutation({
    mutationFn: async ({ id, f }: { id: string; f: WorkoutForm }) => {
      const start = new Date(`${f.date}T${f.startTime}`).toISOString();
      const end = new Date(`${f.date}T${f.endTime}`).toISOString();
      const res = await api.patch(`/workouts/${encodeURIComponent(id)}`, {
        activity_name: f.activity,
        start_time: start,
        end_time: end,
      });
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: keys.workouts(dateRange) });
      setShowModal(false);
      setFormError(null);
      setEditingId(null);
    },
    onError: (err: any) => {
      const detail = err?.response?.data?.detail;
      setFormError(typeof detail === 'string' ? detail : 'Failed to update workout.');
    },
  });

  const deleteMutation = useMutation({
    mutationFn: async (sourceId: string) => {
      await api.delete(`/workouts/${encodeURIComponent(sourceId)}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: keys.workouts(dateRange) });
    },
  });

  const duration = computedDuration(form);
  const isFormValid = !!form.date && !!form.startTime && !!form.endTime && duration !== null;
  const isMutating = addMutation.isPending || editMutation.isPending;

  // Weekly load line chart
  const weeklyLoadOption = useMemo<EChartsOption>(() => {
    if (!data?.weekly_load) return {};

    const weeks = data.weekly_load.map(item => item.week.split('-')[1]);
    const minutes = data.weekly_load.map(item => item.minutes);

    return {
      ...chartWithGridDefaults,
      xAxis: {
        type: 'category',
        data: weeks,
        axisLabel: { color: '#9ca3af' },
        axisLine: { lineStyle: { color: '#374151' } },
      },
      yAxis: {
        type: 'value',
        axisLabel: { color: '#9ca3af' },
        axisLine: { lineStyle: { color: '#374151' } },
        splitLine: { lineStyle: { color: '#1f2937' } },
      },
      series: [
        {
          data: minutes,
          type: 'line',
          smooth: true,
          itemStyle: { color: '#14b8a6' },
          lineStyle: { color: '#14b8a6', width: 2 },
          areaStyle: { color: 'rgba(20, 184, 166, 0.1)' },
          symbol: 'circle',
          symbolSize: 4,
        },
      ],
      tooltip: {
        backgroundColor: '#1f2937',
        borderColor: '#374151',
        textStyle: { color: '#f3f4f6' },
        formatter: (params: any) => {
          if (Array.isArray(params)) params = params[0];
          return `${params.name}: ${params.value} min`;
        },
      },
    };
  }, [data?.weekly_load]);

  // Activity type distribution donut chart
  const donutOption = useMemo<EChartsOption>(() => {
    if (!data?.type_distribution) return {};

    const seriesData = data.type_distribution.map(item => ({
      value: item.count,
      name: item.activity,
    }));

    return {
      ...pieDefaults,
      series: [
        {
          data: seriesData,
          type: 'pie',
          radius: ['40%', '70%'],
          label: {
            fontSize: 12,
            color: '#f3f4f6',
          },
          itemStyle: {
            borderRadius: 0,
            borderWidth: 2,
            borderColor: '#111827',
          },
        },
      ],
      color: ['#14b8a6', '#f59e0b', '#3b82f6', '#f43f5e', '#8b5cf6', '#6b7280'],
      tooltip: {
        backgroundColor: '#1f2937',
        borderColor: '#374151',
        textStyle: { color: '#f3f4f6' },
        trigger: 'item',
        formatter: '{b}: {c} ({d}%)',
      },
    };
  }, [data?.type_distribution]);

  // Activity type bar chart (horizontal)
  const barOption = useMemo<EChartsOption>(() => {
    if (!data?.type_distribution) return {};

    const activities = data.type_distribution.map(item => item.activity);
    const counts = data.type_distribution.map(item => item.count);

    return {
      ...chartWithGridDefaults,
      xAxis: {
        type: 'value',
        axisLabel: { color: '#9ca3af' },
        axisLine: { lineStyle: { color: '#374151' } },
        splitLine: { lineStyle: { color: '#1f2937' } },
      },
      yAxis: {
        type: 'category',
        data: activities,
        axisLabel: { color: '#9ca3af' },
        axisLine: { lineStyle: { color: '#374151' } },
      },
      series: [
        {
          data: counts,
          type: 'bar',
          itemStyle: { color: '#14b8a6' },
          label: {
            show: true,
            position: 'right',
            color: '#9ca3af',
            fontSize: 12,
          },
        },
      ],
      tooltip: {
        backgroundColor: '#1f2937',
        borderColor: '#374151',
        textStyle: { color: '#f3f4f6' },
        formatter: (params: any) => {
          if (Array.isArray(params)) params = params[0];
          return `${params.name}: ${params.value}`;
        },
      },
    };
  }, [data?.type_distribution]);

  if (isLoading) {
    return (
      <div className="p-6">
        <h1 className="text-2xl font-bold text-white mb-4">Workouts</h1>
        <p className="text-gray-500">Loading...</p>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="p-6">
        <h1 className="text-2xl font-bold text-white mb-4">Workouts</h1>
        <p className="text-red-500">Error loading workout data</p>
      </div>
    );
  }

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white mb-2">Workouts</h1>
          <p className="text-gray-500">Last {data.range_days} days</p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={openAdd}
            className="px-3 py-1.5 text-sm bg-teal-600 hover:bg-teal-500 text-white rounded-md transition-colors"
          >
            + Add Workout
          </button>
          <ExportButton metric="workouts" range="365d" />
        </div>
      </div>

      {/* Section 1: Weekly Load Line Chart */}
      <div>
        <h2 className="text-lg font-semibold text-white mb-4">Weekly Load</h2>
        <ChartContainer isLoading={false} error={null}>
          <LineChart option={weeklyLoadOption} style={{ height: '260px' }} />
        </ChartContainer>
      </div>

      {/* Section 2: Activity Distribution (Donut + Bar) */}
      <div>
        <h2 className="text-lg font-semibold text-white mb-4">Activity Distribution</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <ChartContainer isLoading={false} error={null}>
            <DonutChart option={donutOption} style={{ height: '280px' }} />
          </ChartContainer>
          <ChartContainer isLoading={false} error={null}>
            <BarChart option={barOption} style={{ height: '280px' }} />
          </ChartContainer>
        </div>
      </div>

      {/* Section 3: Recent Sessions Table */}
      <div>
        <h2 className="text-lg font-semibold text-white mb-4">Recent Sessions</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm border-collapse">
            <thead>
              <tr className="bg-gray-800 text-gray-400">
                <th className="px-4 py-2 text-left">Date</th>
                <th className="px-4 py-2 text-left">Activity</th>
                <th className="px-4 py-2 text-right">Duration</th>
                <th className="hidden md:table-cell px-4 py-2 text-right w-16"></th>
              </tr>
            </thead>
          </table>
          <div className="overflow-y-auto" style={{ maxHeight: '370px' }}>
            <table className="w-full text-sm border-collapse">
              <tbody>
                {[...data.sessions]
                  .sort((a, b) => new Date(b.start_time).getTime() - new Date(a.start_time).getTime())
                  .map(session => (
                    <React.Fragment key={session.id}>
                      <tr
                        className="border-b border-gray-800 hover:bg-gray-800/50 transition-colors md:cursor-default cursor-pointer"
                        onClick={() => setExpandedRowId(expandedRowId === session.id ? null : session.id)}
                      >
                        <td className="px-4 py-2 text-gray-300">
                          {new Date(session.start_time).toLocaleDateString()}
                        </td>
                        <td className="px-4 py-2 text-gray-300">
                          <span>{session.activity_name}</span>
                          {session.id.startsWith('manual-') && (
                            <span className="ml-2 text-xs text-teal-500">manual</span>
                          )}
                        </td>
                        <td className="px-4 py-2 text-right text-gray-300">
                          {session.duration_minutes} min
                        </td>
                        <td className="hidden md:table-cell px-4 py-2 text-right">
                          <div className="flex items-center justify-end gap-2">
                            <button
                              onClick={e => { e.stopPropagation(); openEdit(session); }}
                              className="text-gray-600 hover:text-teal-400 transition-colors"
                              title="Edit workout"
                            >
                              ✎
                            </button>
                            {session.id.startsWith('manual-') && (
                              <button
                                onClick={e => { e.stopPropagation(); deleteMutation.mutate(session.id); }}
                                disabled={deleteMutation.isPending}
                                className="text-gray-600 hover:text-red-400 transition-colors disabled:opacity-40"
                                title="Delete manual workout"
                              >
                                ✕
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                      {expandedRowId === session.id && (
                        <tr className="md:hidden bg-gray-800/60 border-b border-gray-700">
                          <td colSpan={3} className="px-4 py-2">
                            <div className="flex items-center gap-3">
                              <button
                                onClick={e => { e.stopPropagation(); setExpandedRowId(null); openEdit(session); }}
                                className="flex items-center gap-1 text-sm text-teal-400 hover:text-teal-300 transition-colors"
                              >
                                ✎ Edit
                              </button>
                              {session.id.startsWith('manual-') && (
                                <button
                                  onClick={e => { e.stopPropagation(); setExpandedRowId(null); deleteMutation.mutate(session.id); }}
                                  disabled={deleteMutation.isPending}
                                  className="flex items-center gap-1 text-sm text-red-400 hover:text-red-300 transition-colors disabled:opacity-40"
                                >
                                  ✕ Delete
                                </button>
                              )}
                              <button
                                onClick={e => { e.stopPropagation(); setExpandedRowId(null); }}
                                className="ml-auto text-xs text-gray-500 hover:text-gray-300 transition-colors"
                              >
                                Cancel
                              </button>
                            </div>
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Add / Edit Workout Modal */}
      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
          <div className="bg-gray-900 border border-gray-700 rounded-xl p-6 w-full max-w-md shadow-2xl">
            <h3 className="text-lg font-semibold text-white mb-4">
              {editingId ? 'Edit Workout' : 'Log a Workout'}
            </h3>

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
                onClick={() => { setShowModal(false); setFormError(null); setEditingId(null); }}
                className="px-4 py-2 text-sm text-gray-400 hover:text-white transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={() => {
                  if (editingId) {
                    editMutation.mutate({ id: editingId, f: form });
                  } else {
                    addMutation.mutate(form);
                  }
                }}
                disabled={!isFormValid || isMutating}
                className="px-4 py-2 text-sm bg-teal-600 hover:bg-teal-500 text-white rounded-md transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
              >
                {isMutating ? 'Saving…' : editingId ? 'Save Changes' : 'Save Workout'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
