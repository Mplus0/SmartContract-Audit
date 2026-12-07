<script setup lang="ts">
import { computed, ref } from 'vue'
import { Check, Copy, GitCompareArrows } from 'lucide-vue-next'
import { useMessage } from 'naive-ui'
import CodeViewer from './CodeViewer.vue'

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
  }>(),
  {
    originalName: 'original.sol',
    modifiedName: 'fixed.sol',
  },
)

const mode = ref<DiffMode>('split')
const copied = ref(false)
const message = useMessage()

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
      out.push({ type: 'add', text: raw.slice(1), oldNo: null, newNo: newLine++ })
      continue
    }
    if (raw.startsWith('-')) {
      out.push({ type: 'del', text: raw.slice(1), oldNo: oldLine++, newNo: null })
      continue
    }
    if (raw.startsWith('\\')) {
      out.push({ type: 'meta', text: raw, oldNo: null, newNo: null })
      continue
    }
    const content = raw.startsWith(' ') ? raw.slice(1) : raw
    out.push({ type: 'context', text: content, oldNo: oldLine ? oldLine++ : null, newNo: newLine ? newLine++ : null })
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

async function copyDiff() {
  if (!props.diff) return
  try {
    await navigator.clipboard.writeText(props.diff)
    copied.value = true
    setTimeout(() => {
      copied.value = false
    }, 1500)
  } catch {
    message.error('复制失败，请手动复制')
  }
}
</script>

<template>
  <section class="diff-shell">
    <div class="diff-bar">
      <div class="diff-bar-left">
        <GitCompareArrows :size="16" />
        <span class="diff-names mono-num">{{ originalName }} → {{ modifiedName }}</span>
        <span v-if="diff" class="diff-stat mono-num">
          <span class="stat-add">+{{ stats.added }}</span>
          <span class="stat-del">-{{ stats.removed }}</span>
        </span>
      </div>

      <div class="diff-bar-right">
        <div class="sb-segmented">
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
            @click="mode = id"
          >
            {{ label }}
          </button>
        </div>
        <button v-if="diff" type="button" class="sb-btn sm" @click="copyDiff">
          <Check v-if="copied" :size="13" />
          <Copy v-else :size="13" />
          <span>{{ copied ? '已复制' : '复制 Diff' }}</span>
        </button>
      </div>
    </div>

    <template v-if="mode === 'original'">
      <CodeViewer :source="original" :file-name="originalName" compact />
    </template>

    <template v-else-if="mode === 'modified'">
      <CodeViewer
        v-if="modified"
        :source="modified"
        :file-name="modifiedName"
        compact
      />
      <div v-else class="diff-empty">当前尚未生成候选源码。</div>
    </template>

    <template v-else-if="!diff">
      <div class="diff-empty">当前阶段尚无代码差异（或候选源码与原始源码一致）。</div>
    </template>

    <!-- Split 并排差异 -->
    <div v-else-if="mode === 'split'" class="diff-scroll" tabindex="0">
      <div class="split-head mono-num">
        <div>{{ originalName }}（修复前）</div>
        <div>{{ modifiedName }}（修复后）</div>
      </div>
      <div v-for="(row, idx) in splitRows" :key="idx">
        <div v-if="row.type === 'hunk'" class="diff-hunk-row mono-num">{{ row.hunkText }}</div>
        <div v-else class="split-row mono-num">
          <div class="split-cell" :class="row.leftKind">
            <span class="diff-ln">{{ row.leftNo ?? '' }}</span>
            <span class="diff-sign">{{ row.leftKind === 'del' ? '-' : ' ' }}</span>
            <code>{{ row.leftText || ' ' }}</code>
          </div>
          <div class="split-cell" :class="row.rightKind">
            <span class="diff-ln">{{ row.rightNo ?? '' }}</span>
            <span class="diff-sign">{{ row.rightKind === 'add' ? '+' : ' ' }}</span>
            <code>{{ row.rightText || ' ' }}</code>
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
        <span class="diff-sign">{{ line.type === 'add' ? '+' : line.type === 'del' ? '-' : ' ' }}</span>
        <code>{{ line.text || ' ' }}</code>
      </div>
    </div>
  </section>
</template>

<style scoped>
.diff-shell {
  border: 1px solid var(--border-subtle);
  border-radius: 14px;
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
</style>
