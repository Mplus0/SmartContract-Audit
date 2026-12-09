import { onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'

export const motionQuery = '(prefers-reduced-motion: reduce)'
export const reducedMotion = () => window.matchMedia(motionQuery).matches

export function useReducedMotion() {
  const reduced = ref(reducedMotion())
  const media = window.matchMedia(motionQuery)
  const update = () => {
    reduced.value = media.matches
  }
  onMounted(() => media.addEventListener('change', update))
  onUnmounted(() => media.removeEventListener('change', update))
  return reduced
}

export function usePersistentSidebar(name: string) {
  const key = `solbit-sidebar-${name}`
  const collapsed = ref(false)
  try {
    collapsed.value = localStorage.getItem(key) === 'true'
  } catch {
    /* 存储不可用时仍可折叠。 */
  }
  watch(
    collapsed,
    (value) => {
      try {
        localStorage.setItem(key, String(value))
      } catch {
        /* 保留本次交互状态。 */
      }
    },
    { flush: 'sync' },
  )
  return collapsed
}

export function useCopyFeedback<T extends string>() {
  const active = shallowRef<T | null>(null)
  let timer: ReturnType<typeof setTimeout> | undefined
  function confirm(key: T) {
    clearTimeout(timer)
    active.value = key
    timer = setTimeout(() => {
      active.value = null
    }, 1500)
  }
  onUnmounted(() => clearTimeout(timer))
  return { active, confirm }
}

// 与 CSS cubic-bezier(0.22, 1, 0.36, 1) 使用相同曲线。
export function precisionEase(progress: number) {
  if (progress <= 0) return 0
  if (progress >= 1) return 1
  let low = 0,
    high = 1
  for (let i = 0; i < 14; i++) {
    const t = (low + high) / 2
    const x = 3 * (1 - t) ** 2 * t * 0.22 + 3 * (1 - t) * t ** 2 * 0.36 + t ** 3
    if (x < progress) low = t
    else high = t
  }
  return 1 - (1 - (low + high) / 2) ** 3
}

const scrollFrames = new WeakMap<HTMLElement, number>()
export function scrollPrecisely(element: HTMLElement, target: number) {
  cancelAnimationFrame(scrollFrames.get(element) || 0)
  const top = Math.max(
    0,
    Math.min(target, element.scrollHeight - element.clientHeight),
  )
  if (reducedMotion()) {
    element.scrollTop = top
    return
  }
  const from = element.scrollTop
  const started = performance.now()
  const frame = (time: number) => {
    if (!element.isConnected) return
    const progress = Math.min(1, (time - started) / 250)
    element.scrollTop = from + (top - from) * precisionEase(progress)
    if (progress < 1 && !reducedMotion())
      scrollFrames.set(element, requestAnimationFrame(frame))
    else {
      element.scrollTop = top
      scrollFrames.delete(element)
    }
  }
  scrollFrames.set(element, requestAnimationFrame(frame))
}
