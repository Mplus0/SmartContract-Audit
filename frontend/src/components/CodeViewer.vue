<script setup lang="ts">
import { ref, watch, nextTick, computed, onUnmounted } from 'vue'
import { Copy, Check, WrapText, Code2 } from 'lucide-vue-next'
import { useMessage } from 'naive-ui'
import {
  useCopyFeedback,
  scrollPrecisely,
} from '../composables/useMicroInteractions'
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
    ide?: boolean
    findingCount?: number
    executionSummary?: string
    scanning?: boolean
    hoverRange?: CodeHighlightRange | null
  }>(),
  {
    fileName: 'input.sol',
    start: 0,
    end: 0,
    locateTick: 0,
    highlights: () => [],
    compact: false,
    ide: false,
    findingCount: 0,
    executionSummary: '引擎待命',
    scanning: false,
    hoverRange: null,
  },
)

const emit = defineEmits<{ 'hover-line': [line: number] }>()
const localHover = ref(0)
function hoverLine(line: number) {
  localHover.value = lineSeverity(line) ? line : 0
  emit('hover-line', localHover.value)
}
function hoverMatches(start: number, end = start) {
  const range = props.hoverRange
  return (
    (localHover.value >= start && localHover.value <= end) ||
    !!(range && start <= (range.end || range.start) && end >= range.start)
  )
}
const { theme } = useTheme()
const root = ref<HTMLElement>()
const tokens = ref<any[]>([])
const wrap = ref(false)
const { active: copyState, confirm: confirmCopy } = useCopyFeedback<'copy'>()
const copied = computed(() => copyState.value !== null)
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
// 多引擎命中同一行时合并标尺，避免重叠按钮拦截点击。
const minimapMarkers = computed(() => {
  const markers = new Map<number, CodeHighlightRange>()
  for (const range of props.highlights) {
    if (range.start <= 0) continue
    const existing = markers.get(range.start)
    markers.set(range.start, {
      ...range,
      end: Math.max(existing?.end || range.start, range.end || range.start),
      severity: existing?.severity === 'high' ? 'high' : range.severity,
    })
  }
  return [...markers.values()]
})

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
  return (
    localStart.value > 0 &&
    lineNumber >= localStart.value &&
    lineNumber <= localEnd.value
  )
}

const localStart = ref(0)
const localEnd = ref(0)
function scrollToLine(start: number, end = start) {
  const viewport = root.value
  const target = viewport?.querySelector<HTMLElement>(`[data-line="${start}"]`)
  if (!viewport || !target) return
  localStart.value = start
  localEnd.value = end
  const top =
    target.getBoundingClientRect().top -
    viewport.getBoundingClientRect().top +
    viewport.scrollTop
  scrollPrecisely(
    viewport,
    top - viewport.clientHeight / 2 + target.offsetHeight / 2,
  )
  flashing.value = false
  requestAnimationFrame(() => {
    flashing.value = true
  })
  if (flashTimer) clearTimeout(flashTimer)
  flashTimer = setTimeout(() => {
    flashing.value = false
  }, 350)
}
watch(
  () => [props.start, props.end, props.locateTick],
  async () => {
    await nextTick()
    if (props.start) scrollToLine(props.start, props.end || props.start)
    else {
      localStart.value = 0
      localEnd.value = 0
    }
  },
)
onUnmounted(() => {
  if (flashTimer) clearTimeout(flashTimer)
})

async function copyCode() {
  if (!props.source) return
  try {
    await navigator.clipboard.writeText(props.source)
    confirmCopy('copy')
  } catch {
    message.error('复制失败，请手动选择代码复制')
  }
}
</script>

<template>
  <section class="cv-root" :class="{ compact, ide }" aria-label="合约源码">
    <div class="cv-toolbar">
      <div class="cv-file">
        <Code2 :size="15" />
        <span class="mono-num" :title="fileName">{{ fileName }}</span><small
          v-if="ide"
          class="cv-readonly mono-num"
          >只读</small
        >
      </div>
      <div class="cv-actions">
        <span v-if="ide" class="cv-count mono-num"
          >{{ findingCount }} 漏洞</span
        >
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
          :class="{ 'copy-confirmed': copied }"
          :aria-label="copied ? '已复制' : '复制代码'"
          title="复制源码"
          @click="copyCode"
        >
          <Check v-if="copied" :size="15" />
          <Copy v-else :size="15" />
        </button>
      </div>
    </div>

    <div class="cv-canvas" @mouseleave="hoverLine(0)">
      <div v-if="scanning && source" class="cv-scan-line" aria-hidden="true" />
      <div
        ref="root"
        class="cv-body"
        :class="{ wrap }"
        tabindex="0"
        aria-label="可滚动源码及行号"
      >
        <template v-if="source">
          <div
            v-for="(lineText, index) in lines"
            :key="index"
            class="cv-line"
            :class="[
              lineSeverity(index + 1) ? `sev-${lineSeverity(index + 1)}` : '',
              {
                linked: hoverMatches(index + 1),
                focused: isFocused(index + 1),
                flashing: isFocused(index + 1) && flashing,
              },
            ]"
            :data-line="index + 1"
            @mouseenter="hoverLine(index + 1)"
          >
            <span class="cv-ln mono-num">{{
              String(index + 1).padStart(3, '0')
            }}</span>
            <code class="mono-num">
              <template v-if="tokens[index]">
                <span
                  v-for="(token, j) in tokens[index]"
                  :key="j"
                  :style="{ color: token.color }"
                  >{{ token.content }}</span
                >
              </template>
              <template v-else>{{ lineText || ' ' }}</template>
            </code>
          </div>
        </template>

        <div v-else class="cv-placeholder">
          <Code2 :size="36" />
          <strong>等待加载 Solidity 合约</strong>
          <p>
            在任务配置中选择内置样本或上传 `.sol` 文件<br />在此定位源码行号与检测证据
          </p>
        </div>
      </div>

      <div v-if="ide" class="cv-minimap" aria-label="漏洞行号标尺">
        <button
          v-for="(h, i) in minimapMarkers"
          :key="i"
          class="cv-marker"
          :class="{
            amber: h.severity !== 'high',
            linked: hoverMatches(h.start, h.end || h.start),
          }"
          :style="{
            top: `${Math.min(99, Math.max(0, ((h.start - 1) / Math.max(1, lines.length - 1)) * 100))}%`,
          }"
          :title="`L${h.start}–${h.end || h.start} · ${h.severity || '漏洞'}`"
          :aria-label="`定位漏洞至第 ${h.start} 行`"
          @click="scrollToLine(h.start, h.end || h.start)"
        />
      </div>
    </div>
    <div class="cv-bottom mono-num">
      <span
        >SOLIDITY · UTF-8 · {{ lines.length }} 行 /
        {{ source.length }} 字符</span
      >
      <span v-if="ide" :title="executionSummary">{{
        executionSummary
      }}</span><span v-else>READ-ONLY</span>
    </div>
  </section>
</template>

<style scoped>
.cv-root {
  display: flex;
  flex-direction: column;
  background: var(--bg-code);
  border: 1px solid var(--border-subtle);
  border-radius: 8px;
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
  border-radius: 6px;
  display: grid;
  place-items: center;
  transition:
    background-color 0.15s var(--motion-ease),
    color 0.15s var(--motion-ease),
    border-color 0.15s var(--motion-ease);
}

.cv-tool:hover,
.cv-tool.active {
  color: var(--text-primary);
  background: var(--bg-selected);
  border-color: transparent;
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
  border-left: 2px solid transparent;
  transition: background-color 0.15s var(--motion-ease);
}

.cv-line.sev-high {
  background: rgba(244, 63, 94, 0.045);
  border-left-color: var(--sem-rose);
}

.cv-line.sev-medium {
  background: rgba(244, 63, 94, 0.035);
  border-left-color: var(--sem-rose);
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
  animation: solbit-flash 350ms var(--motion-ease);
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

.cv-canvas {
  position: relative;
  display: flex;
  flex: 1;
  min-height: 0;
}
.cv-body {
  width: 100%;
}
.cv-root.ide {
  border: 0;
  border-radius: 0;
  box-shadow: none;
  min-height: 0;
}
.cv-root.ide .cv-body {
  min-height: 0;
  max-height: none;
  padding-right: 10px;
}
.cv-root.ide .cv-toolbar,
.cv-root.ide .cv-bottom {
  background: var(--bg-panel-solid);
}
.cv-root.ide .cv-bottom {
  height: 28px;
  gap: 12px;
  font-size: 9px;
  letter-spacing: 0;
}
.cv-root.ide .cv-bottom span {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.cv-root.ide .cv-bottom span:last-child {
  text-align: right;
}
.cv-readonly {
  color: var(--text-muted);
  font-size: 9px;
  flex-shrink: 0;
}
.cv-count {
  background: var(--sem-rose-soft);
  color: var(--sem-rose);
  border-radius: 4px;
  font-size: 9px;
  padding: 3px 6px;
  margin-right: 6px;
  white-space: nowrap;
}
.cv-minimap {
  position: absolute;
  right: 0;
  top: 8px;
  bottom: 8px;
  width: 10px;
  background: var(--bg-panel-solid);
  border-left: 1px solid var(--border-subtle);
}
.cv-marker {
  position: absolute;
  width: 8px;
  height: 4px;
  border: 0;
  padding: 0;
  left: 0;
  border-radius: 1px;
  background: var(--sem-rose);
}
.cv-marker.amber {
  background: var(--sem-amber);
}
.cv-marker:hover {
  height: 7px;
  filter: brightness(1.3);
}
.cv-root.ide .cv-placeholder {
  min-height: 0;
  height: 100%;
}

.cv-scan-line {
  position: absolute;
  inset: 0 10px auto 0;
  height: 1px;
  z-index: 3;
  pointer-events: none;
  background: linear-gradient(
    90deg,
    transparent,
    rgba(232, 90, 42, 0.65),
    transparent
  );
  animation: code-scan 350ms var(--motion-ease) forwards;
}
.cv-line.linked {
  background: rgba(232, 90, 42, 0.09);
  animation: code-link 350ms var(--motion-ease);
}
.cv-marker {
  transition:
    transform 200ms var(--motion-ease),
    filter 200ms var(--motion-ease);
  transform-origin: center;
}
.cv-marker.linked {
  transform: scale(1.25, 1.5);
  filter: brightness(1.25);
  background: var(--brand);
}
@keyframes code-scan {
  from {
    top: 0;
    opacity: 0.1;
  }
  25% {
    opacity: 0.8;
  }
  to {
    top: 100%;
    opacity: 0;
  }
}
@keyframes code-link {
  45% {
    background: rgba(232, 90, 42, 0.14);
  }
}
@media (prefers-reduced-motion: reduce) {
  .cv-scan-line {
    display: none;
  }
  .cv-line.linked {
    animation: none;
  }
}
</style>
