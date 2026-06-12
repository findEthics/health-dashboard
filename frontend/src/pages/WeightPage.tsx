import { useMemo } from 'react';
import { useWeightData, BodyFatPoint } from '../hooks/useWeightData';
import { LineChart } from '../components/charts/LineChart';
import { BarChart } from '../components/charts/BarChart';
import { ChartContainer } from '../components/shared/ChartContainer';
import { ExportButton } from '../components/shared/ExportButton';
import { chartWithGridDefaults } from '../components/charts/chartDefaults';
import { EChartsOption } from 'echarts';

function bmiCategory(bmi: number): { label: string; color: string } {
  if (bmi < 18.5) return { label: 'Underweight', color: 'text-amber-400' };
  if (bmi < 25)   return { label: 'Normal',      color: 'text-teal-400' };
  if (bmi < 30)   return { label: 'Overweight',  color: 'text-amber-400' };
  return                  { label: 'Obese',       color: 'text-rose-400' };
}

export function WeightPage() {
  const weightQuery = useWeightData();

  // Body fat & BMI KPI stats
  const { currentBodyFat, currentBmi, bodyFatHasData } = useMemo(() => {
    const bf: BodyFatPoint[] = weightQuery.data?.body_fat ?? [];
    let latestBf: number | null = null;
    let latestBmi: number | null = null;
    for (let i = bf.length - 1; i >= 0; i--) {
      if (latestBf === null && bf[i].body_fat_pct !== null) latestBf = bf[i].body_fat_pct;
      if (latestBmi === null && bf[i].bmi !== null) latestBmi = bf[i].bmi;
      if (latestBf !== null && latestBmi !== null) break;
    }
    return {
      currentBodyFat: latestBf,
      currentBmi: latestBmi,
      bodyFatHasData: bf.some((p) => p.body_fat_pct !== null),
    };
  }, [weightQuery.data]);

  // Compute rate of change and KPI stats
  const { rocData, currentWeight, change30d, minWeight, maxWeight } = useMemo(() => {
    if (!weightQuery.data) {
      return { rocData: [], currentWeight: null, change30d: null, minWeight: null, maxWeight: null };
    }

    const { data, rolling_7d } = weightQuery.data;

    // Get current weight (latest non-null value from data)
    let current = null;
    for (let i = data.length - 1; i >= 0; i--) {
      if (data[i].value !== null) {
        current = data[i].value;
        break;
      }
    }

    // Get min/max from data
    let min = null,
      max = null;
    for (const point of data) {
      if (point.value !== null) {
        if (min === null || point.value < min) min = point.value;
        if (max === null || point.value > max) max = point.value;
      }
    }

    // Compute 7-day rolling rate of change
    const roc = [];
    for (let i = 7; i < rolling_7d.length; i++) {
      const current_val = rolling_7d[i].value;
      const past_val = rolling_7d[i - 7].value;
      if (current_val !== null && past_val !== null) {
        roc.push({
          date: rolling_7d[i].date,
          value: current_val - past_val, // kg/week
        });
      }
    }

    // Calculate 30-day change (latest rolling_7d minus rolling_7d from ~30 days ago)
    let change30 = null;
    const latest_rolling = rolling_7d[rolling_7d.length - 1];
    if (latest_rolling && latest_rolling.value !== null) {
      // Find value from ~30 days ago (index offset by ~30)
      const pastIndex = Math.max(0, rolling_7d.length - 1 - 30);
      const past_rolling = rolling_7d[pastIndex];
      if (past_rolling && past_rolling.value !== null) {
        change30 = latest_rolling.value - past_rolling.value;
      }
    }

    return {
      rocData: roc,
      currentWeight: current,
      change30d: change30,
      minWeight: min,
      maxWeight: max,
    };
  }, [weightQuery.data]);

  // Build weight trend chart option
  const weightChartOption = useMemo(() => {
    if (!weightQuery.data) return {};

    const { data, rolling_7d } = weightQuery.data;

    // Get min/max for Y-axis scaling
    let minVal = null,
      maxVal = null;
    for (const point of data) {
      if (point.value !== null) {
        if (minVal === null || point.value < minVal) minVal = point.value;
        if (maxVal === null || point.value > maxVal) maxVal = point.value;
      }
    }

    const yMin = minVal !== null ? Math.floor(minVal - 1) : 0;
    const yMax = maxVal !== null ? Math.ceil(maxVal + 1) : 100;

    const option: EChartsOption = {
      ...chartWithGridDefaults,
      xAxis: {
        type: 'category',
        data: data.map((d) => d.date),
        boundaryGap: false,
        axisLabel: { color: '#9ca3af' },
        axisLine: { lineStyle: { color: '#374151' } },
      },
      yAxis: {
        type: 'value',
        min: yMin,
        max: yMax,
        axisLabel: { color: '#9ca3af' },
        axisLine: { lineStyle: { color: '#374151' } },
        splitLine: { lineStyle: { color: '#1f2937' } },
      },
      series: [
        {
          name: 'Daily Weight',
          type: 'scatter',
          data: data.map((d) => d.value),
          symbolSize: 6,
          itemStyle: {
            color: '#14b8a6', // teal
          },
        },
        {
          name: '7-day Average',
          type: 'line',
          data: rolling_7d.map((d) => d.value),
          smooth: true,
          showSymbol: false,
          lineStyle: {
            color: '#f59e0b', // amber
            width: 2,
          },
        },
      ],
      tooltip: {
        trigger: 'axis',
        backgroundColor: '#1f2937',
        borderColor: '#374151',
        textStyle: { color: '#f3f4f6' },
      },
    };

    return option;
  }, [weightQuery.data]);

  // Build rate of change chart option
  const rocChartOption = useMemo(() => {
    if (rocData.length === 0) return {};

    const option: EChartsOption = {
      ...chartWithGridDefaults,
      xAxis: {
        type: 'category',
        data: rocData.map((d) => d.date),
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
          name: 'Rate of Change (kg/week)',
          type: 'bar',
          data: rocData.map((d) => d.value),
          markLine: {
            data: [{ yAxis: 0, lineStyle: { color: '#6b7280', type: 'solid', width: 1 } }],
          },
          itemStyle: {
            color: (params: any) => {
              const value = params.value;
              return value >= 0 ? '#f43f5e' : '#14b8a6'; // rose for gain, teal for loss
            },
          },
        },
      ],
      tooltip: {
        trigger: 'axis',
        backgroundColor: '#1f2937',
        borderColor: '#374151',
        textStyle: { color: '#f3f4f6' },
        formatter: (params: any) => {
          if (Array.isArray(params) && params.length > 0) {
            const p = params[0];
            return `${p.axisValue}<br/>${p.seriesName}: ${p.value.toFixed(2)} kg/week`;
          }
          return '';
        },
      },
    };

    return option;
  }, [rocData]);

  // Body fat % trend chart
  const bodyFatChartOption = useMemo((): EChartsOption => {
    const bf = weightQuery.data?.body_fat ?? [];
    if (!bf.some((p) => p.body_fat_pct !== null)) return {};
    const dates = bf.map((p) => p.date);
    const raw = bf.map((p) => p.body_fat_pct ?? null);
    const avg = bf.map((p) => p.body_fat_7d_avg ?? null);
    const vals = raw.filter((v): v is number => v !== null);
    const yMin = vals.length ? Math.floor(Math.min(...vals) - 1) : 0;
    const yMax = vals.length ? Math.ceil(Math.max(...vals) + 1) : 50;
    return {
      ...chartWithGridDefaults,
      xAxis: {
        type: 'category', data: dates, boundaryGap: false,
        axisLabel: { color: '#9ca3af' }, axisLine: { lineStyle: { color: '#374151' } },
      },
      yAxis: {
        type: 'value', min: yMin, max: yMax,
        axisLabel: { color: '#9ca3af', formatter: '{value}%' },
        axisLine: { lineStyle: { color: '#374151' } },
        splitLine: { lineStyle: { color: '#1f2937' } },
      },
      series: [
        {
          name: 'Body Fat %', type: 'scatter', data: raw, symbolSize: 6,
          itemStyle: { color: '#a78bfa' },
        },
        {
          name: '7-day Average', type: 'line', data: avg, smooth: true, showSymbol: false,
          lineStyle: { color: '#f59e0b', width: 2 },
        },
      ],
      tooltip: {
        trigger: 'axis', backgroundColor: '#1f2937', borderColor: '#374151',
        textStyle: { color: '#f3f4f6' },
        formatter: (params: any) => {
          if (!Array.isArray(params) || !params.length) return '';
          const lines = params.filter((p: any) => p.value !== null).map((p: any) =>
            `${p.marker}${p.seriesName}: ${p.value !== null ? p.value.toFixed(1) + '%' : '—'}`
          );
          return `${params[0].axisValue}<br/>${lines.join('<br/>')}`;
        },
      },
    };
  }, [weightQuery.data]);

  const isLoading = weightQuery.isLoading;
  const isError = weightQuery.isError;
  const bmiInfo = currentBmi !== null ? bmiCategory(currentBmi) : null;

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-3xl font-bold text-white">Weight</h1>
        <ExportButton metric="weight" range="365d" />
      </div>

      {/* KPI Summary Cards — Weight */}
      <div className="grid grid-cols-3 gap-4">
        {/* Current Weight */}
        <div className="bg-gray-800 rounded-lg p-4 border border-gray-700">
          <p className="text-gray-400 text-sm mb-1">Current Weight</p>
          <p className="text-2xl font-bold text-white">
            {currentWeight !== null ? `${currentWeight.toFixed(1)} kg` : '—'}
          </p>
        </div>

        {/* 30-day Change */}
        <div className="bg-gray-800 rounded-lg p-4 border border-gray-700">
          <p className="text-gray-400 text-sm mb-1">30-day Change</p>
          <p
            className={`text-2xl font-bold ${
              change30d === null
                ? 'text-gray-300'
                : change30d >= 0
                  ? 'text-rose-400'
                  : 'text-teal-400'
            }`}
          >
            {change30d !== null
              ? `${change30d >= 0 ? '+' : ''}${change30d.toFixed(1)} kg`
              : '—'}
          </p>
        </div>

        {/* Min / Max */}
        <div className="bg-gray-800 rounded-lg p-4 border border-gray-700">
          <p className="text-gray-400 text-sm mb-1">Min / Max</p>
          <p className="text-2xl font-bold text-white">
            {minWeight !== null && maxWeight !== null
              ? `${minWeight.toFixed(1)} / ${maxWeight.toFixed(1)} kg`
              : '—'}
          </p>
        </div>
      </div>

      {/* KPI Summary Cards — Body Composition */}
      <div className="grid grid-cols-2 gap-4">
        {/* Body Fat % */}
        <div className="bg-gray-800 rounded-lg p-4 border border-gray-700">
          <p className="text-gray-400 text-sm mb-1">Body Fat %</p>
          <p className="text-2xl font-bold text-violet-400">
            {currentBodyFat !== null ? `${currentBodyFat.toFixed(1)}%` : '—'}
          </p>
          {!bodyFatHasData && (
            <p className="text-xs text-gray-500 mt-1">Sync Renpho scale via Health Connect to see this</p>
          )}
        </div>

        {/* BMI */}
        <div className="bg-gray-800 rounded-lg p-4 border border-gray-700">
          <p className="text-gray-400 text-sm mb-1">BMI</p>
          {currentBmi !== null ? (
            <div className="flex items-baseline gap-2">
              <p className="text-2xl font-bold text-white">{currentBmi.toFixed(1)}</p>
              {bmiInfo && (
                <span className={`text-sm font-medium ${bmiInfo.color}`}>{bmiInfo.label}</span>
              )}
            </div>
          ) : (
            <>
              <p className="text-2xl font-bold text-gray-500">—</p>
              <p className="text-xs text-gray-500 mt-1">Enter your height in Settings to calculate BMI</p>
            </>
          )}
        </div>
      </div>

      {/* Weight Trend Chart */}
      <div>
        <h2 className="text-xl font-semibold text-white mb-4">Weight Trend</h2>
        <ChartContainer isLoading={isLoading} error={isError ? new Error('Failed to load') : null}>
          <LineChart option={weightChartOption} style={{ height: 300 }} />
        </ChartContainer>
      </div>

      {/* Body Fat % Trend Chart */}
      <div>
        <h2 className="text-xl font-semibold text-white mb-4">Body Fat %</h2>
        <ChartContainer
          isLoading={isLoading}
          error={isError ? new Error('Failed to load') : null}
          isEmpty={!bodyFatHasData}
          emptyMessage="No body fat data yet. Sync your Renpho scale via Google Health Connect."
        >
          <LineChart option={bodyFatChartOption} style={{ height: 260 }} />
        </ChartContainer>
      </div>

      {/* Rate of Change Chart */}
      <div>
        <h2 className="text-xl font-semibold text-white mb-4">Rate of Change</h2>
        <ChartContainer isLoading={isLoading} error={isError ? new Error('Failed to load') : null} isEmpty={rocData.length === 0} emptyMessage="Insufficient data for rate of change.">
          <BarChart option={rocChartOption} style={{ height: 220 }} />
        </ChartContainer>
      </div>
    </div>
  );
}
