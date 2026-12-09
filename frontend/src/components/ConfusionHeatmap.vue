<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch, computed } from 'vue'
import * as echarts from 'echarts/core'
import { HeatmapChart } from 'echarts/charts'
import {
  TooltipComponent,
  GridComponent,
  VisualMapComponent,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { methodName, type Method, type Metric } from '../api/audit'
import { useTheme } from '../composables/useTheme'
import { precisionEase } from '../composables/useMicroInteractions'
import { exportChartPng, getEchartsPalette } from '../utils/echartsTheme'

echarts.use([
  HeatmapChart,
  TooltipComponent,
  GridComponent,
  VisualMapComponent,
  CanvasRenderer,
])

const props = defineProps<{
  metrics: Metric[]
  methods: Method[]
  focusedMethod?: Method | null
}>()
const chartHeight = ref(174)
const chartInset = ref(6)
const focusedRow = computed(() =>
  props.focusedMethod ? props.methods.indexOf(props.focusedMethod) : -1,
)
const { isDark } = useTheme()
const root = ref<HTMLElement>()
let chart: echarts.ECharts | undefined
let resize: ResizeObserver | undefined

const cols = ['TP', 'FP', 'TN', 'FN'] as const

function render() {
  if (!chart) return
  const palette = getEchartsPalette(isDark.value)
  const yLabels = props.methods.map((m) => methodName[m])
  const data: [number, number, number][] = []
  let maxVal = 1

  props.methods.forEach((m, rowIdx) => {
    const row = props.metrics.find((item) => item.method === m)
    cols.forEach((col, colIdx) => {
      const val = row ? row[col] : 0
      if (val > maxVal) maxVal = val
      data.push([colIdx, rowIdx, val])
    })
  })

  chart.setOption(
    {
      backgroundColor: 'transparent',
      animationEasing: precisionEase,
      animationEasingUpdate: precisionEase,
      animationDurationUpdate: matchMedia('(prefers-reduced-motion: reduce)')
        .matches
        ? 0
        : 200,
      animationDuration: matchMedia('(prefers-reduced-motion: reduce)').matches
        ? 0
        : 200,
      grid: { left: 96, right: 20, top: 14, bottom: 32 },
      tooltip: {
        position: 'top',
        backgroundColor: palette.tooltipBg,
        borderColor: palette.tooltipBorder,
        textStyle: {
          color: palette.tooltipText,
          fontFamily: "'JetBrains Mono', monospace",
          fontSize: 12,
        },
        formatter: (params: any) => {
          const [cIdx, rIdx, val] = params.value as [number, number, number]
          return `${yLabels[rIdx]} · ${cols[cIdx]} = <b>${val}</b>`
        },
      },
      xAxis: {
        type: 'category',
        data: [...cols],
        splitArea: { show: false },
        axisLine: { lineStyle: { color: palette.axisLine } },
        axisTick: { show: false },
        axisLabel: {
          color: palette.text,
          fontFamily: "'JetBrains Mono', monospace",
          fontWeight: 600,
          fontSize: 11,
        },
      },
      yAxis: {
        type: 'category',
        data: yLabels,
        inverse: true,
        axisLine: { lineStyle: { color: palette.axisLine } },
        axisTick: { show: false },
        axisLabel: { color: palette.text, fontSize: 11, fontWeight: 500 },
      },
      visualMap: {
        min: 0,
        max: maxVal,
        show: false,
        inRange: {
          color: [
            palette.heatmapZero,
            palette.heatmapLow,
            palette.heatmapMid,
            palette.heatmapHigh,
          ],
        },
      },
      series: [
        {
          name: 'Confusion Matrix',
          type: 'heatmap',
          data,
          label: {
            show: true,
            fontFamily: "'JetBrains Mono', monospace",
            fontWeight: 600,
            fontSize: 12,
            color: isDark.value ? '#F4EDE8' : '#1C0E0C',
          },
          itemStyle: {
            borderColor: palette.surfaceBg,
            borderWidth: 1,
            borderRadius: 2,
          },
        },
      ],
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
  chartHeight.value = chart.getHeight()
  chartInset.value = parseFloat(getComputedStyle(root.value).paddingTop) || 0
  resize = new ResizeObserver(() => {
    if (root.value?.clientWidth) {
      chart?.resize()
      chartHeight.value = chart?.getHeight() || 174
      chartInset.value =
        parseFloat(getComputedStyle(root.value).paddingTop) || 0
    }
  })
  resize.observe(root.value)
  render()
})

watch(() => [props.metrics, props.methods, isDark.value], render, {
  deep: true,
})

onUnmounted(() => {
  resize?.disconnect()
  chart?.dispose()
})
</script>

<template>
  <div class="heatmap-shell">
    <div
      ref="root"
      class="heatmap-chart"
      role="img"
      aria-label="混淆矩阵热力图"
    />
    <span
      v-if="focusedRow >= 0"
      class="heatmap-method-indicator"
      aria-hidden="true"
      :style="{
        top: `${chartInset + 14 + ((chartHeight - 46) / methods.length) * focusedRow}px`,
        height: `${(chartHeight - 46) / methods.length}px`,
      }"
    />
  </div>
</template>

<style scoped>
.heatmap-chart {
  height: 180px;
  width: 100%;
  padding: 6px 8px 0;
}

.heatmap-shell {
  position: relative;
  min-width: 0;
}
.heatmap-method-indicator {
  position: absolute;
  left: 1px;
  width: 2px;
  border-radius: 1px;
  background: var(--brand);
  pointer-events: none;
  transition:
    top 200ms var(--motion-ease),
    height 200ms var(--motion-ease);
}
</style>
