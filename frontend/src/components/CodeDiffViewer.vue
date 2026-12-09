<script setup lang="ts">
import { computed, ref, watch, nextTick, onUnmounted } from 'vue'
import {
  Check,
  Copy,
  GitCompareArrows,
  ArrowUp,
  ArrowDown,
} from 'lucide-vue-next'
import { useMessage } from 'naive-ui'
import CodeViewer from './CodeViewer.vue'
import {
  useCopyFeedback,
  scrollPrecisely,
} from '../composables/useMicroInteractions'
import { useTheme } from '../composables/useTheme'

type DiffMode = 'split' | 'unified' | 'original' | 'modified'

interface UnifiedLine {
  type: 'hunk' | 'meta' | 'context' | 'add' | 'del'
  text: string
  oldNo: number | null
  newNo: number | null
}

interface SplitRow {
  type: 'hunk' | 'pair'
  hunkText?: string
  leftNo: number | null
  leftText: string
  leftKind: 'context' | 'del' | 'empty'
  rightNo: number | null
  rightText: string
  rightKind: 'context' | 'add' | 'empty'
}

const props = withDefaults(
  defineProps<{
    original: string
    modified: string | null
    diff: string | null
    originalName?: string
    modifiedName?: string
    ide?: boolean
    focusSide?: 'original' | 'modified' | null
    focusTick?: number
  }>(),
  {
    originalName: 'original.sol',
    modifiedName: 'fixed.sol',
    ide: false,
    focusSide: null,
    focusTick: 0,
  },
)

const mode = ref<DiffMode>('split')
const root = ref<HTMLElement>()
const hunkIndex = ref(-1)
const focusedSide = ref<'original' | 'modified' | null>(null)
let flashTimer: ReturnType<typeof setTimeout> | undefined
let flashed: HTMLElement[] = []

const { active: copyState, confirm: confirmCopy } = useCopyFeedback<'copy'>()
const copied = computed(() => copyState.value !== null)
const message = useMessage()
const { theme } = useTheme()
interface SyntaxToken {
  content: string
  color?: string
}
const originalTokens = ref<SyntaxToken[][]>([])
const modifiedTokens = ref<SyntaxToken[][]>([])
let generation = 0
watch(
  () => [props.original, props.modified, theme.value],
  async () => {
    const current = ++generation
    originalTokens.value = []
    modifiedTokens.value = []
    try {
      const { highlight } = await import('../highlight')
      const [before, after] = await Promise.all([
        highlight(props.original, theme.value),
        highlight(props.modified || '', theme.value),
      ])
      if (current !== generation) return
      originalTokens.value = before.tokens
      modifiedTokens.value = after.tokens
    } catch {
      // 高亮加载失败时继续显示完整的纯文本 Diff。
    }
  },
  { immediate: true },
)
watch(
  () => [props.original, props.diff],
  () => {
    if (props.ide) mode.value = props.diff ? 'split' : 'original'
    hunkIndex.value = -1
  },
  { immediate: true },
)
function syntaxTokens(side: 'original' | 'modified', line: number | null) {
  return line
    ? (side === 'original' ? originalTokens.value : modifiedTokens.value)[
        line - 1
      ] || []
    : []
}

const parsedUnified = computed<UnifiedLine[]>(() => {
  if (!props.diff) return []
  const lines = props.diff.split('\n')
  const out: UnifiedLine[] = []
  let oldLine = 0
  let newLine = 0

  for (const raw of lines) {
    if (raw.startsWith('---') || raw.startsWith('+++')) {
      out.push({ type: 'meta', text: raw, oldNo: null, newNo: null })
      continue
    }
    if (raw.startsWith('@@')) {
      const m = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(raw)
      if (m) {
        oldLine = Number(m[1])
        newLine = Number(m[2])
      }
      out.push({ type: 'hunk', text: raw, oldNo: null, newNo: null })
      continue
    }
    if (raw.startsWith('+')) {
      out.push({
        type: 'add',
        text: raw.slice(1),
        oldNo: null,
        newNo: newLine++,
      })
      continue
    }
    if (raw.startsWith('-')) {
      out.push({
        type: 'del',
        text: raw.slice(1),
        oldNo: oldLine++,
        newNo: null,
      })
      continue
    }
    if (raw.startsWith('\\')) {
      out.push({ type: 'meta', text: raw, oldNo: null, newNo: null })
      continue
    }
    const content = raw.startsWith(' ') ? raw.slice(1) : raw
    out.push({
      type: 'context',
      text: content,
      oldNo: oldLine ? oldLine++ : null,
      newNo: newLine ? newLine++ : null,
    })
  }
  return out
})

const splitRows = computed<SplitRow[]>(() => {
  const rows: SplitRow[] = []
  const unified = parsedUnified.value
  let i = 0

  while (i < unified.length) {
    const line = unified[i]!
    if (line.type === 'meta') {
      i++
      continue
    }
    if (line.type === 'hunk') {
      rows.push({
        type: 'hunk',
        hunkText: line.text,
        leftNo: null,
        leftText: '',
        leftKind: 'empty',
        rightNo: null,
        rightText: '',
        rightKind: 'empty',
      })
      i++
      continue
    }
    if (line.type === 'context') {
      rows.push({
        type: 'pair',
        leftNo: line.oldNo,
        leftText: line.text,
        leftKind: 'context',
        rightNo: line.newNo,
        rightText: line.text,
        rightKind: 'context',
      })
      i++
      continue
    }
    // 配对连续删除与新增块
    const dels: UnifiedLine[] = []
    const adds: UnifiedLine[] = []
    while (i < unified.length && unified[i]!.type === 'del') {
      dels.push(unified[i++]!)
    }
    while (i < unified.length && unified[i]!.type === 'add') {
      adds.push(unified[i++]!)
    }
    const count = Math.max(dels.length, adds.length)
    for (let k = 0; k < count; k++) {
      const d = dels[k]
      const a = adds[k]
      rows.push({
        type: 'pair',
        leftNo: d ? d.oldNo : null,
        leftText: d ? d.text : '',
        leftKind: d ? 'del' : 'empty',
        rightNo: a ? a.newNo : null,
        rightText: a ? a.text : '',
        rightKind: a ? 'add' : 'empty',
      })
    }
  }
  return rows
})

const stats = computed(() => {
  let added = 0
  let removed = 0
  for (const l of parsedUnified.value) {
    if (l.type === 'add') added++
    if (l.type === 'del') removed++
  }
  return { added, removed }
})

const hunkCount = computed(
  () => parsedUnified.value.filter((line) => line.type === 'hunk').length,
)
function clearFlash() {
  flashed.forEach((el) => el.removeAttribute('data-jump-flash'))
  flashed = []
}
function centerTarget(viewport: HTMLElement, target: HTMLElement) {
  const top =
    target.getBoundingClientRect().top -
    viewport.getBoundingClientRect().top +
    viewport.scrollTop
  scrollPrecisely(viewport, top - 12)
}
async function stepHunk(direction: number) {
  if (!hunkCount.value) return
  if (mode.value === 'original' || mode.value === 'modified')
    mode.value = 'split'
  await nextTick()
  const viewport = root.value?.querySelector<HTMLElement>('.diff-scroll')
  const hunks = viewport?.querySelectorAll<HTMLElement>(
    '.diff-hunk-row, .uni-row.hunk',
  )
  if (!viewport || !hunks?.length) return
  hunkIndex.value =
    hunkIndex.value < 0
      ? direction > 0
        ? 0
        : hunks.length - 1
      : (hunkIndex.value + direction + hunks.length) % hunks.length
  const target = hunks[hunkIndex.value]!
  clearTimeout(flashTimer)
  clearFlash()
  const start = target.getBoundingClientRect().top
  const end =
    hunks[hunkIndex.value + 1]?.getBoundingClientRect().top ?? Infinity
  flashed = [
    target,
    ...Array.from(
      viewport.querySelectorAll<HTMLElement>(
        '.split-cell.del, .split-cell.add, .uni-row.del, .uni-row.add',
      ),
    ).filter((el) => {
      const top = el.getBoundingClientRect().top
      return top >= start && top < end
    }),
  ]
  flashed.forEach((el) => el.setAttribute('data-jump-flash', 'true'))
  centerTarget(viewport, target)
  flashTimer = setTimeout(clearFlash, 500)
}
async function focusChange(side: 'original' | 'modified') {
  focusedSide.value = side
  if (mode.value === 'original' || mode.value === 'modified')
    mode.value = 'split'
  await nextTick()
  const viewport = root.value?.querySelector<HTMLElement>('.diff-scroll')
  const target = viewport?.querySelector<HTMLElement>(
    side === 'original'
      ? '.split-cell.del, .uni-row.del'
      : '.split-cell.add, .uni-row.add',
  )
  if (viewport && target) centerTarget(viewport, target)
}
watch(
  () => [props.focusSide, props.focusTick],
  () => {
    if (props.focusSide) focusChange(props.focusSide)
    else focusedSide.value = null
  },
)
onUnmounted(() => {
  clearTimeout(flashTimer)
  clearFlash()
})

async function copyDiff() {
  if (!props.diff) return
  try {
    await navigator.clipboard.writeText(props.diff)
    confirmCopy('copy')
  } catch {
    message.error('复制失败，请手动复制')
  }
}
</script>

<template>
  <section
    ref="root"
    class="diff-shell"
    :class="{
      ide,
      'focus-original': focusedSide === 'original',
      'focus-modified': focusedSide === 'modified',
    }"
    aria-label="修复代码差异"
  >
    <div class="diff-bar">
      <div class="diff-bar-left">
        <GitCompareArrows :size="16" />
        <span
          class="diff-names mono-num"
          :title="`${originalName} → ${modifiedName}`"
          >{{ originalName }} → {{ modifiedName }}</span
        >
        <span v-if="diff" class="diff-stat mono-num">
          <span class="stat-add">+{{ stats.added }}</span>
          <span class="stat-del">-{{ stats.removed }}</span>
        </span>
        <slot name="metadata" />
      </div>

      <div class="diff-bar-right">
        <div class="sb-segmented" role="group" aria-label="代码差异视图">
          <button
            v-for="[id, label] in [
              ['split', 'Split 并排'],
              ['unified', 'Unified 行内'],
              ['original', '原始源码'],
              ['modified', '修复源码'],
            ] as const"
            :key="id"
            type="button"
            :class="{ active: mode === id }"
            :aria-pressed="mode === id"
            @click="mode = id"
          >
            {{ label }}
          </button>
        </div>
        <div
          v-if="ide && diff"
          class="hunk-controls"
          role="group"
          aria-label="差异块导航"
        >
          <button
            type="button"
            class="hunk-button"
            aria-label="上一处修改"
            title="上一处修改"
            :disabled="!hunkCount"
            @click="stepHunk(-1)"
          >
            <ArrowUp :size="13" /></button
          ><span class="mono-num" aria-live="polite"
            >{{ hunkIndex < 0 ? '—' : hunkIndex + 1 }}/{{ hunkCount }}</span
          ><button
            type="button"
            class="hunk-button"
            aria-label="下一处修改"
            title="下一处修改"
            :disabled="!hunkCount"
            @click="stepHunk(1)"
          >
            <ArrowDown :size="13" />
          </button>
        </div>
        <button
          v-if="diff"
          type="button"
          class="sb-btn sm"
          :class="{ 'copy-confirmed': copied }"
          @click="copyDiff"
        >
          <Check v-if="copied" :size="13" />
          <Copy v-else :size="13" />
          <span>{{ copied ? '已复制' : '复制 Diff' }}</span>
        </button>
      </div>
    </div>

    <template v-if="mode === 'original'">
      <CodeViewer
        :source="original"
        :file-name="originalName"
        :ide="ide"
        compact
      />
    </template>

    <template v-else-if="mode === 'modified'">
      <CodeViewer
        v-if="modified"
        :source="modified"
        :file-name="modifiedName"
        :ide="ide"
        compact
      />
      <div v-else class="diff-empty">当前尚未生成候选源码。</div>
    </template>

    <template v-else-if="!diff">
      <div class="diff-empty">
        当前阶段尚无代码差异（或候选源码与原始源码一致）。
      </div>
    </template>

    <!-- Split 并排差异 -->
    <div v-else-if="mode === 'split'" class="diff-scroll" tabindex="0">
      <div class="split-head mono-num">
        <div>{{ originalName }}（修复前）</div>
        <div>{{ modifiedName }}（修复后）</div>
      </div>
      <div v-for="(row, idx) in splitRows" :key="idx">
        <div v-if="row.type === 'hunk'" class="diff-hunk-row mono-num">
          {{ row.hunkText }}
        </div>
        <div v-else class="split-row mono-num">
          <div class="split-cell" :class="row.leftKind">
            <span class="diff-ln">{{ row.leftNo ?? '' }}</span>
            <span class="diff-sign">{{
              row.leftKind === 'del' ? '-' : ' '
            }}</span>
            <code
              ><template v-if="syntaxTokens('original', row.leftNo).length"
                ><span
                  v-for="(token, i) in syntaxTokens('original', row.leftNo)"
                  :key="i"
                  :style="{ color: token.color }"
                  >{{ token.content }}</span
                ></template
              ><template v-else>{{ row.leftText || ' ' }}</template></code
            >
          </div>
          <div class="split-cell" :class="row.rightKind">
            <span class="diff-ln">{{ row.rightNo ?? '' }}</span>
            <span class="diff-sign">{{
              row.rightKind === 'add' ? '+' : ' '
            }}</span>
            <code
              ><template v-if="syntaxTokens('modified', row.rightNo).length"
                ><span
                  v-for="(token, i) in syntaxTokens('modified', row.rightNo)"
                  :key="i"
                  :style="{ color: token.color }"
                  >{{ token.content }}</span
                ></template
              ><template v-else>{{ row.rightText || ' ' }}</template></code
            >
          </div>
        </div>
      </div>
    </div>

    <!-- Unified 行内差异 -->
    <div v-else class="diff-scroll" tabindex="0">
      <div
        v-for="(line, idx) in parsedUnified"
        :key="idx"
        class="uni-row mono-num"
        :class="line.type"
      >
        <span class="diff-ln">{{ line.oldNo ?? '' }}</span>
        <span class="diff-ln">{{ line.newNo ?? '' }}</span>
        <span class="diff-sign">{{
          line.type === 'add' ? '+' : line.type === 'del' ? '-' : ' '
        }}</span>
        <code
          ><template
            v-if="
              syntaxTokens(
                line.type === 'del' ? 'original' : 'modified',
                line.type === 'del' ? line.oldNo : line.newNo,
              ).length
            "
            ><span
              v-for="(token, i) in syntaxTokens(
                line.type === 'del' ? 'original' : 'modified',
                line.type === 'del' ? line.oldNo : line.newNo,
              )"
              :key="i"
              :style="{ color: token.color }"
              >{{ token.content }}</span
            ></template
          ><template v-else>{{ line.text || ' ' }}</template></code
        >
      </div>
    </div>
  </section>
</template>

<style scoped>
.diff-shell {
  border: 1px solid var(--border-subtle);
  border-radius: 8px;
  overflow: hidden;
  background: var(--bg-code);
  box-shadow: 0 12px 32px rgba(14, 6, 6, 0.22);
}

.diff-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 10px 14px;
  background: var(--bg-elevated);
  border-bottom: 1px solid var(--border-subtle);
}

.diff-bar-left,
.diff-bar-right {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.diff-bar-left svg {
  color: var(--brand);
}

.diff-names {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-primary);
}

.diff-stat {
  display: inline-flex;
  gap: 8px;
  font-size: 11px;
  padding: 3px 10px;
  border-radius: 999px;
  background: var(--bg-panel);
  border: 1px solid var(--border-subtle);
}

.stat-add {
  color: var(--sem-emerald);
}

.stat-del {
  color: var(--sem-rose);
}

.diff-scroll {
  overflow: auto;
  max-height: 560px;
  scrollbar-color: var(--scrollbar-thumb) var(--scrollbar-track);
}

.split-head {
  display: grid;
  grid-template-columns: 1fr 1fr;
  background: var(--bg-panel);
  border-bottom: 1px solid var(--border-subtle);
  font-size: 11px;
  color: var(--text-muted);
  position: sticky;
  top: 0;
  z-index: 2;
}

.split-head > div {
  padding: 8px 14px;
}

.split-head > div:first-child {
  border-right: 1px solid var(--border-subtle);
}

.diff-hunk-row {
  padding: 6px 14px;
  background: var(--diff-hunk-bg);
  color: var(--diff-hunk-fg);
  font-size: 11px;
  border-top: 1px solid var(--border-subtle);
  border-bottom: 1px solid var(--border-subtle);
}

.split-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  font-size: 12px;
  line-height: 22px;
}

.split-cell {
  display: flex;
  min-width: 0;
  padding-right: 10px;
}

.split-cell:first-child {
  border-right: 1px solid var(--border-subtle);
}

.split-cell.del,
.uni-row.del {
  background: var(--diff-del-bg);
  color: var(--diff-del-fg);
}

.split-cell.add,
.uni-row.add {
  background: var(--diff-add-bg);
  color: var(--diff-add-fg);
}

.split-cell.empty {
  background: var(--bg-panel);
  opacity: 0.45;
}

.uni-row {
  display: flex;
  min-width: max-content;
  font-size: 12px;
  line-height: 22px;
  padding-right: 16px;
}

.uni-row.hunk {
  background: var(--diff-hunk-bg);
  color: var(--diff-hunk-fg);
  margin: 4px 0;
}

.uni-row.meta {
  color: var(--text-muted);
  font-size: 11px;
}

.diff-ln {
  flex-shrink: 0;
  width: 44px;
  padding-right: 10px;
  text-align: right;
  font-size: 11px;
  color: var(--text-muted);
  user-select: none;
}

.diff-sign {
  flex-shrink: 0;
  width: 16px;
  text-align: center;
  user-select: none;
  opacity: 0.8;
}

.split-cell code,
.uni-row code {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  min-width: 0;
  font-family: var(--font-mono);
}

.uni-row code {
  white-space: pre;
}

.diff-empty {
  padding: 40px 20px;
  text-align: center;
  color: var(--text-muted);
  font-size: 12px;
}

@media (max-width: 900px) {
  .split-head,
  .split-row {
    grid-template-columns: 1fr;
  }
  .split-cell:first-child,
  .split-head > div:first-child {
    border-right: 0;
    border-bottom: 1px solid var(--border-subtle);
  }
}

/* 修复 IDE 的高度由工作台分配，代码区始终独立滚动。 */
.diff-shell.ide {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
  min-width: 0;
  border: 0;
  border-radius: 0;
  box-shadow: none;
}
.ide .diff-bar {
  height: 40px;
  min-height: 40px;
  flex-shrink: 0;
  flex-wrap: nowrap;
  gap: 12px;
  padding: 0 14px;
  background: var(--bg-panel-solid);
}
.ide .diff-bar-left {
  flex: 1;
  min-width: 0;
  flex-wrap: nowrap;
  gap: 8px;
}
.ide .diff-bar-left > svg {
  flex-shrink: 0;
  color: var(--text-muted);
}
.ide .diff-names {
  min-width: 0;
  white-space: nowrap;
  text-overflow: ellipsis;
  overflow: hidden;
  font-size: 10px;
  font-weight: 400;
}
.ide .diff-stat {
  border: 0;
  background: transparent;
  padding: 0;
  font-size: 10px;
  flex-shrink: 0;
}
.ide .diff-bar-right {
  flex-shrink: 0;
  flex-wrap: nowrap;
  gap: 8px;
}
.ide .sb-segmented {
  background: transparent;
  padding: 0;
}
.ide .sb-segmented button {
  font-size: 10px;
  padding: 5px 8px;
  border-radius: 6px;
}
.ide .diff-bar-right > button {
  background: transparent;
  border: 0;
  font-size: 10px;
  padding: 0 6px;
}
.ide .diff-scroll {
  flex: 1;
  min-height: 0;
  max-height: none;
}
.ide .diff-empty {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
}
.ide :deep(.cv-root) {
  min-height: 0;
  border: 0;
  border-radius: 0;
  box-shadow: none;
}
.ide :deep(.cv-toolbar),
.ide :deep(.cv-bottom) {
  display: none;
}
.ide .split-head {
  font-size: 10px;
}
.ide .split-head > div {
  padding: 7px 14px;
  white-space: nowrap;
  text-overflow: ellipsis;
  overflow: hidden;
}
@media (min-width: 901px) and (max-width: 1150px) {
  .ide .diff-bar {
    gap: 6px;
    padding: 0 10px;
  }
  .ide .diff-bar-left > svg {
    display: none;
  }
  .ide .diff-bar-right {
    gap: 4px;
  }
  .ide .sb-segmented button {
    padding: 5px 6px;
    font-size: 9px;
  }
}
@media (max-width: 900px) {
  .ide .diff-bar {
    height: auto;
    flex-wrap: wrap;
    padding: 8px 12px;
    gap: 8px;
  }
  .ide .diff-bar-left {
    flex-basis: 100%;
  }
  .ide .diff-bar-right {
    max-width: 100%;
    overflow-x: auto;
  }
  .ide .sb-segmented button {
    padding: 5px 6px;
  }
}

.hunk-controls {
  display: flex;
  align-items: center;
  gap: 2px;
  flex-shrink: 0;
}
.hunk-controls span {
  font-size: 8px;
  color: var(--text-muted);
  min-width: 22px;
  text-align: center;
}
.hunk-button {
  width: 22px;
  height: 26px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text-muted);
  display: grid;
  place-items: center;
}
.hunk-button:hover {
  color: var(--text-primary);
  background: var(--bg-selected);
}
[data-jump-flash] {
  animation: hunk-glow 250ms var(--motion-ease) 2 alternate;
}
.focus-original .split-cell.del,
.focus-original .uni-row.del {
  box-shadow: inset 2px 0 var(--sem-rose);
  background: rgba(199, 135, 125, 0.18);
  transition:
    background-color 200ms var(--motion-ease),
    box-shadow 200ms var(--motion-ease);
}
.focus-modified .split-cell.add,
.focus-modified .uni-row.add {
  box-shadow: inset 2px 0 #87b6a0;
  background: rgba(135, 182, 160, 0.18);
  transition:
    background-color 200ms var(--motion-ease),
    box-shadow 200ms var(--motion-ease);
}
@keyframes hunk-glow {
  from {
    box-shadow: inset 0 0 0 999px rgba(212, 154, 90, 0.025);
  }
  to {
    box-shadow: inset 0 0 0 999px rgba(212, 154, 90, 0.13);
  }
}
</style>
