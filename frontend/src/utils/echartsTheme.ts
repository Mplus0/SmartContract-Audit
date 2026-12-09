import type * as echarts from 'echarts/core'

export interface EchartsPalette {
  text: string
  muted: string
  axisLine: string
  splitLine: string
  tooltipBg: string
  tooltipBorder: string
  tooltipText: string
  surfaceBg: string
  heatmapZero: string
  heatmapLow: string
  heatmapMid: string
  heatmapHigh: string
}

export function getEchartsPalette(isDark: boolean): EchartsPalette {
  if (isDark) {
    return {
      text: 'rgba(255, 255, 255, 0.88)',
      muted: 'rgba(255, 255, 255, 0.52)',
      axisLine: 'rgba(255, 255, 255, 0.06)',
      splitLine: 'rgba(255, 255, 255, 0.05)',
      tooltipBg: '#110C0B',
      tooltipBorder: 'rgba(255, 255, 255, 0.06)',
      tooltipText: '#FFFFFF',
      surfaceBg: '#0B0707',
      heatmapZero: '#1B100C',
      heatmapLow: '#57321D',
      heatmapMid: '#9C542B',
      heatmapHigh: '#E85A2A',
    }
  }
  return {
    text: '#1C0E0C',
    muted: '#5B4540',
    axisLine: 'rgba(28, 14, 12, 0.16)',
    splitLine: 'rgba(28, 14, 12, 0.08)',
    tooltipBg: '#FFFFFF',
    tooltipBorder: 'rgba(28, 14, 12, 0.14)',
    tooltipText: '#1C0E0C',
    surfaceBg: '#FFFFFF',
    heatmapZero: '#F4EEEA',
    heatmapLow: '#E7C8A5',
    heatmapMid: '#CF8B50',
    heatmapHigh: '#E85A2A',
  }
}

export function exportChartPng(
  chart: echarts.ECharts | undefined,
  filename: string,
  isDark: boolean,
) {
  if (!chart) return
  const palette = getEchartsPalette(isDark)
  const url = chart.getDataURL({
    type: 'png',
    pixelRatio: 2,
    backgroundColor: palette.surfaceBg,
  })
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
}
