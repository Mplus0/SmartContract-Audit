<script setup lang="ts">
import { ref, watch, nextTick, computed } from 'vue'
import { Copy, Check, WrapText, Code2 } from 'lucide-vue-next'
import { useMessage } from 'naive-ui'
import { useTheme } from '../composables/useTheme'

export interface CodeHighlightRange {
  start: number
  end: number
  severity?: string
}

const props = withDefaults(
  defineProps<{
    source: string
    fileName?: string
    start?: number
    end?: number
    locateTick?: number
    highlights?: CodeHighlightRange[]
    compact?: boolean
  }>(),
  {
    fileName: 'input.sol',
    start: 0,
    end: 0,
    locateTick: 0,
    highlights: () => [],
    compact: false,
  },
)

const { theme } = useTheme()
const root = ref<HTMLElement>()
const tokens = ref<any[]>([])
const wrap = ref(false)
const copied = ref(false)
const flashing = ref(false)
const message = useMessage()
let generation = 0
let flashTimer: ReturnType<typeof setTimeout> | null = null

async function runHighlight() {
  const current = ++generation
  tokens.value = []
  if (!props.source) return
  try {
    const { highlight } = await import('../highlight')
    const result = await highlight(props.source, theme.value)
    if (current === generation) {
      tokens.value = result.tokens
    }
  } catch {
    // 忽略高亮异常，保持纯文本渲染
  }
}

watch(() => [props.source, theme.value], runHighlight, { immediate: true })

const lines = computed(() => (props.source ? props.source.split('\n') : []))

function lineSeverity(lineNumber: number): string | null {
  let matched: string | null = null
  for (const h of props.highlights) {
    const end = h.end || h.start
    if (lineNumber >= h.start && lineNumber <= end) {
      if (h.severity === 'high') return 'high'
      if (h.severity === 'medium' && matched !== 'high') matched = 'medium'
      else if (!matched) matched = h.severity || 'low'
    }
  }
  return matched
}

function isFocused(lineNumber: number): boolean {
  if (!props.start) return false
  const end = props.end || props.start
  return lineNumber >= props.start && lineNumber <= end
}

watch(
  () => [props.start, props.end, props.locateTick],
  async () => {
    await nextTick()
    if (!props.start) return
    const target = root.value?.querySelector(`[data-line="${props.start}"]`)
    if (target) {
      target.scrollIntoView({
        block: 'center',
        behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth',
      })
      flashing.value = false
      requestAnimationFrame(() => {
        flashing.value = true
      })
      if (flashTimer) clearTimeout(flashTimer)
      flashTimer = setTimeout(() => {
        flashing.value = false
      }, 1200)
    }
  },
)

async function copyCode() {
  if (!props.source) return
  try {
    await navigator.clipboard.writeText(props.source)
    copied.value = true
    setTimeout(() => {
      copied.value = false
    }, 1500)
  } catch {
    message.error('复制失败，请手动选择代码复制')
  }
}
</script>

<template>
  <section class="cv-root" :class="{ compact }" aria-label="合约源码">
    <div class="cv-toolbar">
      <div class="cv-file">
        <Code2 :size="15" />
        <span class="mono-num" :title="fileName">{{ fileName }}</span>
      </div>
      <div class="cv-actions">
        <button
          type="button"
          class="cv-tool"
          :class="{ active: wrap }"
          aria-label="切换自动换行"
          :aria-pressed="wrap"
          title="自动换行"
          @click="wrap = !wrap"
        >
          <WrapText :size="15" />
        </button>
        <button
          type="button"
          class="cv-tool"
          :aria-label="copied ? '已复制' : '复制代码'"
          title="复制源码"
          @click="copyCode"
        >
          <Check v-if="copied" :size="15" />
          <Copy v-else :size="15" />
        </button>
      </div>
    </div>

    <div ref="root" class="cv-body" :class="{ wrap }" tabindex="0" aria-label="可滚动源码及行号">
      <template v-if="source">
        <div
          v-for="(lineText, index) in lines"
          :key="index"
          class="cv-line"
          :class="[
            lineSeverity(index + 1) ? `sev-${lineSeverity(index + 1)}` : '',
            { focused: isFocused(index + 1), flashing: isFocused(index + 1) && flashing },
          ]"
          :data-line="index + 1"
        >
          <span class="cv-ln mono-num">{{ String(index + 1).padStart(3, '0') }}</span>
          <code class="mono-num">
            <template v-if="tokens[index]">
              <span v-for="(token, j) in tokens[index]" :key="j" :style="{ color: token.color }">{{
                token.content
              }}</span>
            </template>
            <template v-else>{{ lineText || ' ' }}</template>
          </code>
        </div>
      </template>

      <div v-else class="cv-placeholder">
        <Code2 :size="36" />
        <strong>等待加载 Solidity 合约</strong>
        <p>在上方选择内置样本或上传 `.sol` 文件<br />在此定位源码行号与检测证据</p>
      </div>
    </div>

    <div class="cv-bottom mono-num">
      <span>SOLIDITY · UTF-8 · READ-ONLY</span>
      <span>{{ source ? `${lines.length} LINES · ${source.length} CHARS` : '0 LINES' }}</span>
    </div>
  </section>
</template>

<style scoped>
.cv-root {
  display: flex;
  flex-direction: column;
  background: var(--bg-code);
  border: 1px solid var(--border-subtle);
  border-radius: 14px;
  overflow: hidden;
  min-width: 0;
  flex: 1;
  box-shadow: 0 12px 32px rgba(14, 6, 6, 0.22);
}

.cv-toolbar,
.cv-bottom {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 14px;
  background: var(--bg-elevated);
  color: var(--text-muted);
  flex-shrink: 0;
}

.cv-toolbar {
  height: 40px;
  border-bottom: 1px solid var(--border-subtle);
  font-size: 12px;
}

.cv-file {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  color: var(--text-primary);
}

.cv-file span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cv-file svg {
  color: var(--brand);
  flex-shrink: 0;
}

.cv-actions {
  display: flex;
  align-items: center;
  gap: 4px;
}

.cv-tool {
  border: 1px solid transparent;
  background: transparent;
  color: var(--text-secondary);
  width: 28px;
  height: 28px;
  border-radius: 999px;
  display: grid;
  place-items: center;
  transition: background-color 0.14s ease, color 0.14s ease, border-color 0.14s ease;
}

.cv-tool:hover,
.cv-tool.active {
  color: var(--brand);
  background: var(--brand-soft);
  border-color: var(--brand-border);
}

.cv-body {
  overflow: auto;
  padding: 12px 0;
  min-height: 440px;
  max-height: 680px;
  flex: 1;
  scrollbar-color: var(--scrollbar-thumb) var(--scrollbar-track);
}

.cv-root.compact .cv-body {
  min-height: 220px;
  max-height: 520px;
}

.cv-line {
  display: flex;
  min-width: max-content;
  min-height: 22px;
  line-height: 22px;
  font-size: 12px;
  border-left: 3px solid transparent;
  transition: background-color 0.15s ease;
}

.cv-line.sev-high {
  background: rgba(244, 63, 94, 0.1);
  border-left-color: var(--sem-rose);
}

.cv-line.sev-medium {
  background: rgba(245, 158, 11, 0.1);
  border-left-color: var(--sem-amber);
}

.cv-line.sev-low,
.cv-line.sev-informational,
.cv-line.sev-optimization {
  background: rgba(56, 189, 248, 0.08);
  border-left-color: var(--sem-sky);
}

.cv-line.focused {
  background: var(--brand-soft);
  border-left-color: var(--brand);
}

.cv-line.flashing {
  animation: solbit-flash 1.1s ease-out;
}

.cv-ln {
  user-select: none;
  flex-shrink: 0;
  width: 50px;
  padding-right: 14px;
  text-align: right;
  font-size: 11px;
  color: var(--text-muted);
}

.cv-line code {
  padding-right: 20px;
  white-space: pre;
  font-size: 12px;
  line-height: 22px;
}

.cv-body.wrap .cv-line {
  min-width: 0;
}

.cv-body.wrap code {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  min-width: 0;
}

.cv-bottom {
  height: 30px;
  border-top: 1px solid var(--border-subtle);
  font-size: 10px;
  letter-spacing: 0.05em;
}

.cv-placeholder {
  min-height: 400px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  gap: 10px;
  padding: 24px;
  color: var(--text-muted);
}

.cv-placeholder svg {
  color: var(--brand);
  opacity: 0.7;
}

.cv-placeholder strong {
  font-size: 14px;
  color: var(--text-primary);
}

.cv-placeholder p {
  font-size: 12px;
  line-height: 1.7;
}
</style>
