<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import * as echarts from 'echarts/core'
import { BarChart } from 'echarts/charts'
import {
  TooltipComponent,
  GridComponent,
  LegendComponent,
  AriaComponent,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { colors, methodName, categories, type Metric } from '../api/audit'
import { useTheme } from '../composables/useTheme'
import { precisionEase } from '../composables/useMicroInteractions'
import { exportChartPng, getEchartsPalette } from '../utils/echartsTheme'

echarts.use([
  BarChart,
  TooltipComponent,
  GridComponent,
  LegendComponent,
  AriaComponent,
  CanvasRenderer,
])

const props = defineProps<{ metrics: Metric[]; kind: 'overall' | 'category' }>()
const { isDark } = useTheme()
const root = ref<HTMLElement>()
let chart: echarts.ECharts | undefined
let resize: ResizeObserver | undefined

function render() {
  if (!chart) return
  const palette = getEchartsPalette(isDark.value)
  const methods = [...new Set(props.metrics.map((r) => r.method))]
  const overall = props.kind === 'overall'
  const labels = overall
    ? ['Precision', 'Recall', 'F1-score']
    : Object.values(categories)
  const keys = overall ? ['precision', 'recall', 'f1'] : Object.keys(categories)

  chart.setOption(
    {
      backgroundColor: 'transparent',
      animationEasing: precisionEase,
      animationEasingUpdate: precisionEase,
      animationDurationUpdate: matchMedia('(prefers-reduced-motion: reduce)')
        .matches
        ? 0
        : 240,
      animationDuration: matchMedia('(prefers-reduced-motion: reduce)').matches
        ? 0
        : 240,
      aria: {
        enabled: true,
        label: {
          description: methods
            .map(
              (m) =>
                methodName[m] +
                '：' +
                keys
                  .map((k, i) => {
                    const row = props.metrics.find(
                      (r) =>
                        r.method === m && r.category === (overall ? 'all' : k),
                    )
                    const v = overall
                      ? row?.[k as 'precision' | 'recall' | 'f1']
                      : row?.f1
                    return (
                      labels[i] +
                      (v == null ? '不适用' : `${(v * 100).toFixed(2)}%`)
                    )
                  })
                  .join('，'),
            )
            .join('。'),
        },
      },
      textStyle: {
        fontFamily: "'JetBrains Mono', 'PingFang SC', monospace",
        color: palette.muted,
      },
      grid: { left: 48, right: 16, top: 20, bottom: 56 },
      legend: {
        bottom: 0,
        icon: 'rect',
        itemWidth: 10,
        itemHeight: 10,
        textStyle: { color: palette.text, fontSize: 10 },
      },
      tooltip: {
        trigger: 'axis',
        backgroundColor: palette.tooltipBg,
        borderColor: palette.tooltipBorder,
        textStyle: {
          color: palette.tooltipText,
          fontFamily: "'JetBrains Mono', monospace",
          fontSize: 12,
        },
        valueFormatter: (v: any) =>
          v == null ? '—' : `${Number(v).toFixed(2)}%`,
      },
      xAxis: {
        type: 'category',
        data: labels,
        axisLine: { lineStyle: { color: palette.axisLine } },
        axisTick: { show: false },
        axisLabel: { color: palette.text, fontSize: 11, interval: 0 },
      },
      yAxis: {
        type: 'value',
        min: 0,
        max: 100,
        interval: 25,
        axisLabel: {
          formatter: '{value}%',
          color: palette.muted,
          fontSize: 10,
          fontFamily: "'JetBrains Mono', monospace",
        },
        splitLine: { lineStyle: { color: palette.splitLine, type: 'dashed' } },
      },
      series: methods.map((m) => ({
        name: methodName[m],
        type: 'bar',
        barMaxWidth: 26,
        itemStyle: { color: colors[m], borderRadius: [3, 3, 0, 0] },
        emphasis: { focus: 'series' },
        data: keys.map((k) => {
          const row = props.metrics.find(
            (r) => r.method === m && r.category === (overall ? 'all' : k),
          )
          const v = overall
            ? row?.[k as 'precision' | 'recall' | 'f1']
            : row?.f1
          return v == null ? null : Number((v * 100).toFixed(2))
        }),
      })),
    },
    true,
  )
}

function exportPng(filename: string) {
  exportChartPng(chart, filename, isDark.value)
}

defineExpose({ exportPng })

onMounted(() => {
  if (!root.value) return
  chart = echarts.init(root.value)
  resize = new ResizeObserver(() => {
    if (root.value?.clientWidth) chart?.resize()
  })
  resize.observe(root.value)
  render()
})

watch(() => [props.metrics, props.kind, isDark.value], render, { deep: true })

onUnmounted(() => {
  resize?.disconnect()
  chart?.dispose()
})
</script>

<template>
  <div
    ref="root"
    class="result-chart"
    role="img"
    :aria-label="
      kind === 'overall'
        ? 'Precision、Recall、F1 对比图'
        : '按漏洞类别的 F1 对比图'
    "
  />
</template>

<style scoped>
.result-chart {
  height: 240px;
  width: 100%;
  padding: 10px 6px 4px;
}
</style>
