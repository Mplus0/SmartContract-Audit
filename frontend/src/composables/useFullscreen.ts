import { computed, ref } from 'vue'

const isFullscreen = ref(false)
const pending = ref(false)
const fullscreenError = ref('')
const supported = computed(
  () =>
    document.fullscreenEnabled &&
    typeof document.documentElement.requestFullscreen === 'function',
)

function syncFullscreen() {
  isFullscreen.value = !!document.fullscreenElement
}

async function toggleFullscreen() {
  if (pending.value) return
  fullscreenError.value = ''
  if (!supported.value && !document.fullscreenElement) {
    fullscreenError.value = '当前浏览器不支持网页全屏，请使用浏览器的全屏菜单。'
    return
  }
  pending.value = true
  try {
    if (document.fullscreenElement) await document.exitFullscreen()
    else await document.documentElement.requestFullscreen()
  } catch {
    fullscreenError.value =
      '浏览器未允许切换全屏，请使用浏览器的全屏菜单或稍后重试。'
  } finally {
    syncFullscreen()
    pending.value = false
  }
}

export function useFullscreen() {
  return {
    isFullscreen,
    supported,
    pending,
    fullscreenError,
    syncFullscreen,
    toggleFullscreen,
  }
}
