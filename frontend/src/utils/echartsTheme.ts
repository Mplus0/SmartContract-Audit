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
      axisLine: 'rgba(255, 255, 255, 0.14)',
      splitLine: 'rgba(255, 255, 255, 0.08)',
      tooltipBg: '#20100E',
      tooltipBorder: 'rgba(255, 255, 255, 0.16)',
      tooltipText: '#FFFFFF',
      surfaceBg: '#160B0A',
      heatmapZero: '#1E0F0D',
      heatmapLow: '#681C13',
      heatmapMid: '#BD411E',
      heatmapHigh: '#F27D3D',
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
    heatmapLow: '#FED7AA',
    heatmapMid: '#FB923C',
    heatmapHigh: '#E85A2A',
  }
}

export function exportChartPng(chart: echarts.ECharts | undefined, filename: string, isDark: boolean) {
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
