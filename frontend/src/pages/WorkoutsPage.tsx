import { useMemo } from 'react';
import { useWorkoutsData } from '../hooks/useWorkoutsData';
import { LineChart } from '../components/charts/LineChart';
import { DonutChart } from '../components/charts/DonutChart';
import { BarChart } from '../components/charts/BarChart';
import { ChartContainer } from '../components/shared/ChartContainer';
import { ExportButton } from '../components/shared/ExportButton';
import { chartWithGridDefaults, pieDefaults } from '../components/charts/chartDefaults';
import type { EChartsOption } from 'echarts';

export function WorkoutsPage() {
  const { data, isLoading, error } = useWorkoutsData();

  // Weekly load line chart
  const weeklyLoadOption = useMemo<EChartsOption>(() => {
    if (!data?.weekly_load) return {};

    const weeks = data.weekly_load.map(item => item.week.split('-')[1]); // Extract "W01" from "2025-W01"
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
        <ExportButton metric="workouts" range="365d" />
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
              </tr>
            </thead>
          </table>
          <div className="overflow-y-auto" style={{ maxHeight: '370px' }}>
            <table className="w-full text-sm border-collapse">
              <tbody>
                {[...data.sessions]
                  .sort((a, b) => new Date(b.start_time).getTime() - new Date(a.start_time).getTime())
                  .map(session => (
                    <tr
                      key={session.id}
                      className="border-b border-gray-800 hover:bg-gray-800/50 transition-colors"
                    >
                      <td className="px-4 py-2 text-gray-300">
                        {new Date(session.start_time).toLocaleDateString()}
                      </td>
                      <td className="px-4 py-2 text-gray-300">{session.activity_name}</td>
                      <td className="px-4 py-2 text-right text-gray-300">
                        {session.duration_minutes} min
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
