import { ref } from 'vue'

const online = ref(false)
const checked = ref(false)
const checking = ref(false)

let timer: ReturnType<typeof setInterval> | null = null
let refCount = 0

export async function checkHealth() {
  if (checking.value) return
  checking.value = true
  try {
    const controller = new AbortController()
    const timeout = setTimeout(() => controller.abort(), 5000)
    const res = await fetch('/health', { signal: controller.signal })
    clearTimeout(timeout)
    online.value = res.ok
  } catch {
    online.value = false
  } finally {
    checked.value = true
    checking.value = false
  }
}

export function useHealth() {
  function retain() {
    refCount++
    if (refCount === 1) {
      void checkHealth()
      timer = setInterval(() => {
        void checkHealth()
      }, 20000)
    }
  }

  function release() {
    refCount = Math.max(0, refCount - 1)
    if (refCount === 0 && timer) {
      clearInterval(timer)
      timer = null
    }
  }

  return {
    online,
    checked,
    checking,
    checkHealth,
    retain,
    release,
  }
}
