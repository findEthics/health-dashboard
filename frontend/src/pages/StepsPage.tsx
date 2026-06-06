import { useMemo } from 'react';
import { useStepsDailyData } from '../hooks/useStepsDailyData';
import { useStepsIntradayData } from '../hooks/useStepsIntradayData';
import { useUIStore } from '../store/uiStore';
import { BarChart } from '../components/charts/BarChart';
import { chartWithGridDefaults } from '../components/charts/chartDefaults';
import { ChartContainer } from '../components/shared/ChartContainer';
import { IntradayPanel } from '../components/shared/IntradayPanel';
import { ExportButton } from '../components/shared/ExportButton';
import type { EChartsOption } from 'echarts';

export function StepsPage() {
  const { data, isLoading, error } = useStepsDailyData();
  const { data: intradayData, isLoading: intradayLoading, error: intradayError } = useStepsIntradayData();
  const { intradayDate, setIntradayDate } = useUIStore();

  // Build daily steps chart option
  const dailyChartOption: EChartsOption = useMemo(() => {
    if (!data?.data) {
      return { ...chartWithGridDefaults };
    }

    const dates = data.data.map((d) => d.date);
    const values = data.data.map((d) => d.value ?? 0);

    return {
      ...chartWithGridDefaults,
      xAxis: {
        type: 'category',
        data: dates,
        axisLabel: {
          fontSize: 12,
          color: '#9ca3af',
        },
      },
      yAxis: {
        type: 'value',
        axisLabel: {
          fontSize: 12,
          color: '#9ca3af',
        },
      },
      legend: {
        data: ['Daily Steps', '7d avg', '30d avg'],
        textStyle: {
          color: '#e5e7eb',
          fontSize: 12,
        },
        bottom: 'bottom',
      },
      series: [
        {
          name: 'Daily Steps',
          type: 'bar',
          data: values,
          itemStyle: {
            color: (params: any) => {
              const value = params.value ?? 0;
              return value >= 8000 ? '#14b8a6' : '#4b5563';
            },
          },
        },
        {
          name: '7d avg',
          type: 'line',
          data: data.rolling_7d.map((d) => d.value ?? 0),
          lineStyle: {
            type: 'dashed',
            color: '#14b8a6',
          },
          symbol: 'none',
          smooth: true,
          showSymbol: false,
        },
        {
          name: '30d avg',
          type: 'line',
          data: data.rolling_30d.map((d) => d.value ?? 0),
          lineStyle: {
            type: 'dashed',
            color: '#f59e0b',
          },
          symbol: 'none',
          smooth: true,
          showSymbol: false,
        },
      ],
    };
  }, [data]);

  // Build weekday heatmap (average by day of week)
  const weekdayChartOption: EChartsOption = useMemo(() => {
    if (!data?.data) {
      return { ...chartWithGridDefaults };
    }

    const weekdayTotals = [0, 0, 0, 0, 0, 0, 0];
    const weekdayCount = [0, 0, 0, 0, 0, 0, 0];

    data.data.forEach((d) => {
      const date = new Date(d.date);
      const dayOfWeek = date.getUTCDay();
      if (d.value !== null && d.value !== undefined) {
        weekdayTotals[dayOfWeek] += d.value;
        weekdayCount[dayOfWeek] += 1;
      }
    });

    const weekdayAverage = weekdayTotals.map((total, i) =>
      weekdayCount[i] > 0 ? Math.round(total / weekdayCount[i]) : 0
    );

    const weekdayLabels = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];

    return {
      ...chartWithGridDefaults,
      xAxis: {
        type: 'category',
        data: weekdayLabels,
        axisLabel: {
          fontSize: 12,
          color: '#9ca3af',
        },
      },
      yAxis: {
        type: 'value',
        axisLabel: {
          fontSize: 12,
          color: '#9ca3af',
        },
      },
      series: [
        {
          type: 'bar',
          data: weekdayAverage,
          itemStyle: {
            color: '#14b8a6',
          },
        },
      ],
    };
  }, [data]);

  // Build intraday chart option
  const intradayChartOption: EChartsOption = useMemo(() => {
    if (!intradayData?.cumulative) {
      return { ...chartWithGridDefaults };
    }

    return {
      ...chartWithGridDefaults,
      xAxis: {
        type: 'category',
        data: intradayData.cumulative.map((p) => p.time.slice(11, 16)),
        axisLabel: {
          fontSize: 12,
          color: '#9ca3af',
        },
      },
      yAxis: {
        type: 'value',
        axisLabel: {
          fontSize: 12,
          color: '#9ca3af',
        },
      },
      series: [
        {
          type: 'line',
          data: intradayData.cumulative.map((p) => p.value),
          smooth: true,
          areaStyle: {
            color: 'rgba(20, 184, 166, 0.2)',
          },
          lineStyle: {
            color: '#14b8a6',
          },
          showSymbol: false,
        },
      ],
    };
  }, [intradayData]);

  if (error) {
    return (
      <div className="p-6 text-red-400">
        <h1 className="text-2xl font-bold mb-4">Steps</h1>
        <p>Error loading steps data: {error.message}</p>
      </div>
    );
  }

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-3xl font-bold text-white">Steps</h1>
        <ExportButton metric="steps" range="365d" />
      </div>

      {/* Daily Steps Chart */}
      <div>
        <h2 className="text-xl font-semibold text-gray-100 mb-4">Daily Steps</h2>
        <ChartContainer isLoading={isLoading} error={error}>
          <BarChart option={dailyChartOption} style={{ height: 320 }} />
        </ChartContainer>
      </div>

      {/* Weekday Heatmap */}
      <div>
        <h2 className="text-xl font-semibold text-gray-100 mb-4">Average Steps by Day of Week</h2>
        <ChartContainer isLoading={isLoading} error={error}>
          <BarChart option={weekdayChartOption} style={{ height: 200 }} />
        </ChartContainer>
      </div>

      {/* Intraday Panel */}
      {intradayDate !== null && (
        <IntradayPanel
          title="Daily Steps"
          date={intradayDate}
          isLoading={intradayLoading}
          error={intradayError}
          chartOption={intradayChartOption}
          onClose={() => setIntradayDate(null)}
        />
      )}
    </div>
  );
}
