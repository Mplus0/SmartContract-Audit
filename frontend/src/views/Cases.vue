<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import {
  usePersistentSidebar,
  useCopyFeedback,
} from '../composables/useMicroInteractions'
import { useRoute, useRouter } from 'vue-router'
import { NAlert, NSpin, useMessage } from 'naive-ui'
import {
  Check,
  Copy,
  Download,
  ShieldCheck,
  PanelLeftClose,
  PanelLeftOpen,
  ChevronDown,
  ChevronUp,
} from 'lucide-vue-next'
import CodeDiffViewer from '../components/CodeDiffViewer.vue'
import { api, categories, date } from '../api/audit'
import { sha256Hex } from '../utils/hash'

defineOptions({ name: 'Cases' })

interface CaseDetail {
  id: string
  title: string
  intro: string
  sample_id: string
  contract: string
  steps: string[]
  fix: string
  original: string
  fixed: string
  diff: string
  scope: string
  validation: {
    status: string
    checks: { test: string; status: string; reason: string | null }[]
  } | null
  report_id: string | null
  report_matches_source: boolean
  generated_at: string | null
  environment: any
}

const route = useRoute()
const router = useRouter()
const message = useMessage()

const list = ref<{ id: string; title: string; sample_id: string }[]>([])
const data = ref<CaseDetail | null>(null)
const selected = ref('reentrancy')
const loading = ref(false)
const error = ref('')
const origHash = ref('')
const fixedHash = ref('')
const { active: copiedKey, confirm: confirmHash } = useCopyFeedback<
  'orig' | 'fixed'
>()
const collapsed = usePersistentSidebar('cases')
const terminalOpen = ref(true)
const hoverSide = ref<'original' | 'modified' | null>(null)
const pinnedSide = ref<'original' | 'modified' | null>(null)
const focusTick = ref(0)
function pinSide(side: 'original' | 'modified') {
  pinnedSide.value = side
  focusTick.value++
}
watch(selected, () => {
  hoverSide.value = null
  pinnedSide.value = null
})
const current = computed(() =>
  !loading.value && data.value?.id === selected.value ? data.value : null,
)
const contractNames: Record<string, string> = {
  reentrancy: 'ReentrancyVault',
  access_control: 'InitializableWallet',
  unchecked_external_call: 'UncheckedPayout',
}
let generation = 0

async function load(id: string) {
  const g = ++generation
  selected.value = id
  loading.value = true
  error.value = ''
  origHash.value = ''
  fixedHash.value = ''
  try {
    const c = await api<CaseDetail>(`/api/cases/${id}`)
    if (g !== generation || route.path !== '/manual-repair') return
    data.value = c
    router.replace({ path: '/manual-repair', query: { case: id } })
    const [oh, fh] = await Promise.all([
      sha256Hex(c.original),
      sha256Hex(c.fixed),
    ])
    if (g === generation) {
      origHash.value = oh
      fixedHash.value = fh
    }
  } catch (e) {
    if (g === generation) {
      error.value = (e as Error).message
      data.value = null
    }
  } finally {
    if (g === generation) loading.value = false
  }
}

const passed = computed(
  () =>
    data.value?.validation?.checks.filter((t) => t.status === 'Success')
      .length || 0,
)

function checkLabel(name: string) {
  if (name.includes('OriginalAttack')) return '原始漏洞复现断言'
  if (name.includes('BlocksAttack')) return '修复版阻断攻击断言'
  if (name.includes('NormalFlow')) return '正常业务流回归断言'
  return '异常回滚与重试断言'
}

async function copyHash(key: 'orig' | 'fixed', value: string) {
  if (!value) return
  try {
    await navigator.clipboard.writeText(value)
    confirmHash(key)
  } catch {
    message.error('复制失败，请手动复制哈希')
  }
}

watch(
  () => [route.path, route.query.case],
  ([path, val]) => {
    if (path !== '/manual-repair') return
    const target = String(val || selected.value)
    if (
      target &&
      (target !== selected.value || data.value?.id !== target) &&
      list.value.some((c) => c.id === target)
    ) {
      load(target)
    }
  },
)

onMounted(async () => {
  try {
    list.value = await api('/api/cases')
    const initial = list.value.some((c) => c.id === route.query.case)
      ? String(route.query.case)
      : 'reentrancy'
    await load(initial)
  } catch (e) {
    error.value = (e as Error).message
  }
})
</script>

<template>
  <div class="cases-workbench" :class="{ collapsed }">
    <aside class="cases-sidebar" aria-label="标准案例与攻击解剖">
      <div class="sidebar-head">
        <span v-if="!collapsed"
          >标准修复案例 <small class="mono-num">/ REFERENCE</small></span
        >
        <button
          class="icon-button"
          type="button"
          :aria-label="collapsed ? '展开标准案例侧栏' : '收起标准案例侧栏'"
          :title="collapsed ? '展开标准案例侧栏' : '收起标准案例侧栏'"
          :aria-expanded="!collapsed"
          @click="collapsed = !collapsed"
        >
          <PanelLeftOpen v-if="collapsed" :size="16" /><PanelLeftClose
            v-else
            :size="16"
          />
        </button>
      </div>
      <div v-if="collapsed" class="sidebar-rail" aria-hidden="true">
        <ShieldCheck :size="17" />
      </div>
      <div v-show="!collapsed" class="sidebar-scroll">
        <nav class="case-list" aria-label="内置标准案例切换">
          <div class="section-label">
            内置标准案例
            <span class="mono-num"
              >{{ String(list.length).padStart(2, '0') }} CASES</span
            >
          </div>
          <button
            v-for="c in list"
            :key="c.id"
            class="case-row"
            type="button"
            :class="{ selected: selected === c.id }"
            :aria-pressed="selected === c.id"
            @click="load(c.id)"
          >
            <strong class="mono-num">{{
              contractNames[c.id] || c.id
            }}</strong><span
              >{{ categories[c.id] }} ·
              <span class="mono-num">{{ c.sample_id }}</span></span
            >
          </button>
        </nav>
        <section
          v-if="current"
          class="attack-anatomy"
          aria-label="漏洞攻击路径与标准修复策略"
        >
          <div class="section-label">
            漏洞攻击路径 <span class="mono-num">ATTACK PATH</span>
          </div>
          <h2>{{ current.title }}</h2>
          <p class="case-intro">{{ current.intro }}</p>
          <ol class="attack-timeline">
            <li
              v-for="(step, i) in current.steps"
              :key="i"
              tabindex="0"
              role="button"
              :aria-label="`步骤 ${i + 1}：${step}，聚焦${i < 2 ? '原始漏洞' : '修复'}代码`"
              @mouseenter="hoverSide = i < 2 ? 'original' : 'modified'"
              @mouseleave="hoverSide = null"
              @focus="hoverSide = i < 2 ? 'original' : 'modified'"
              @blur="hoverSide = null"
              @click="pinSide(i < 2 ? 'original' : 'modified')"
              @keydown.enter.prevent="pinSide(i < 2 ? 'original' : 'modified')"
              @keydown.space.prevent="pinSide(i < 2 ? 'original' : 'modified')"
            >
              <span class="step-index mono-num">{{
                String(i + 1).padStart(2, '0')
              }}</span>
              <p>{{ step }}</p>
            </li>
          </ol>
          <div class="section-label fix-label">标准修复策略</div>
          <blockquote
            class="fix-strategy"
            tabindex="0"
            role="button"
            aria-label="标准修复策略，聚焦修复代码"
            @mouseenter="hoverSide = 'modified'"
            @mouseleave="hoverSide = null"
            @focus="hoverSide = 'modified'"
            @blur="hoverSide = null"
            @click="pinSide('modified')"
            @keydown.enter.prevent="pinSide('modified')"
            @keydown.space.prevent="pinSide('modified')"
          >
            {{ current.fix }}
          </blockquote>
        </section>
        <div v-if="loading" class="sidebar-loading">
          <NSpin :size="16" /><span>正在读取案例与验证报告…</span>
        </div>
        <NAlert
          v-if="error"
          type="error"
          :bordered="false"
          class="sidebar-alert"
          ><p>{{ error }}</p>
          <button class="text-button" type="button" @click="load(selected)">
            重新查询
          </button></NAlert
        >
        <section class="hash-section" aria-label="SHA-256 快照校验">
          <div class="hash-heading">
            <span>SHA-256 快照校验</span
            ><span
              v-if="current"
              class="snapshot-badge"
              :class="current.report_matches_source ? 'pass' : 'warn'"
              ><Check v-if="current.report_matches_source" :size="10" />{{
                current.report_matches_source
                  ? '源码与报告快照一致'
                  : '快照存在差异'
              }}</span
            >
          </div>
          <div class="hash-item">
            <label class="hash-label">原始合约 SHA-256</label>
            <div class="hash-value">
              <code class="mono-num" :title="origHash">{{
                origHash || (loading ? '计算中…' : '—')
              }}</code><button
                class="icon-button"
                type="button"
                :disabled="!current || !origHash"
                :aria-label="
                  copiedKey === 'orig'
                    ? '已复制原始合约 SHA-256'
                    : '复制原始合约 SHA-256'
                "
                :title="
                  copiedKey === 'orig' ? '已复制' : '复制原始合约 SHA-256'
                "
                :class="{ 'copy-confirmed': copiedKey === 'orig' }"
                @click="copyHash('orig', origHash)"
              >
                <Check v-if="copiedKey === 'orig'" :size="13" /><Copy
                  v-else
                  :size="13"
                />
              </button>
            </div>
          </div>
          <div class="hash-item">
            <label class="hash-label">标准修复 SHA-256</label>
            <div class="hash-value">
              <code class="mono-num" :title="fixedHash">{{
                fixedHash || (loading ? '计算中…' : '—')
              }}</code><button
                class="icon-button"
                type="button"
                :disabled="!current || !fixedHash"
                :aria-label="
                  copiedKey === 'fixed'
                    ? '已复制标准修复 SHA-256'
                    : '复制标准修复 SHA-256'
                "
                :title="
                  copiedKey === 'fixed' ? '已复制' : '复制标准修复 SHA-256'
                "
                :class="{ 'copy-confirmed': copiedKey === 'fixed' }"
                @click="copyHash('fixed', fixedHash)"
              >
                <Check v-if="copiedKey === 'fixed'" :size="13" /><Copy
                  v-else
                  :size="13"
                />
              </button>
            </div>
          </div>
          <span class="sr-only" role="status">{{
            copiedKey ? 'SHA-256 已复制' : ''
          }}</span>
        </section>
      </div>
    </aside>

    <section class="reference-stage" aria-label="标准修复源码与回归断言">
      <div class="diff-stage">
        <CodeDiffViewer
          v-if="current"
          :key="current.id"
          :focus-side="hoverSide || pinnedSide"
          :focus-tick="focusTick"
          :original="current.original"
          :modified="current.fixed"
          :diff="current.diff"
          :original-name="`${current.contract}.sol`"
          :modified-name="`${current.contract}Fixed.sol`"
          ide
          ><template #metadata
            ><span class="compiler-meta mono-num"
              >SOLC 0.8.31 · PARIS EVM</span
            ></template
          ></CodeDiffViewer
        >
        <div v-else class="code-waiting">
          <NSpin v-if="loading" :size="20" /><span class="mono-num">{{
            loading
              ? 'LOADING REFERENCE SOURCE'
              : error
                ? 'REFERENCE UNAVAILABLE'
                : 'SELECT A REFERENCE CASE'
          }}</span>
          <p>
            {{
              loading
                ? '正在读取源码差异与报告快照…'
                : error
                  ? '请在侧栏重新查询案例。'
                  : '选择左侧标准案例查看代码差异。'
            }}
          </p>
        </div>
      </div>
      <section
        class="assertion-terminal"
        :class="{ folded: !terminalOpen }"
        aria-label="Foundry 回归测试断言终端"
      >
        <div class="terminal-head">
          <div class="terminal-title">
            <span>Foundry 回归测试断言</span
            ><span
              v-if="current?.validation"
              class="status-badge mono-num"
              :class="
                passed === current.validation.checks.length &&
                current.validation.checks.length > 0
                  ? 'pass'
                  : 'warn'
              "
              >{{ passed }} / {{ current.validation.checks.length }}
              {{
                passed === current.validation.checks.length &&
                current.validation.checks.length > 0
                  ? 'PASSED'
                  : 'CHECKS'
              }}</span
            >
          </div>
          <div class="terminal-actions">
            <a
              v-if="current?.validation"
              href="/api/cases/report/download"
              class="download-report"
              aria-label="下载 Foundry 原始报告"
              title="下载 Foundry 原始报告"
              ><Download :size="12" /><span>下载 Foundry 原始报告</span></a
            ><button
              type="button"
              class="icon-button"
              :aria-expanded="terminalOpen"
              aria-controls="assertion-terminal-body"
              :aria-label="terminalOpen ? '折叠断言终端' : '展开断言终端'"
              :title="terminalOpen ? '折叠断言终端' : '展开断言终端'"
              @click="terminalOpen = !terminalOpen"
            >
              <ChevronDown v-if="terminalOpen" :size="15" /><ChevronUp
                v-else
                :size="15"
              />
            </button>
          </div>
        </div>
        <div
          v-show="terminalOpen"
          id="assertion-terminal-body"
          class="terminal-body"
        >
          <template v-if="current?.validation">
            <div class="assert-grid">
              <article
                v-for="t in current.validation.checks"
                :key="t.test"
                class="assert-item"
              >
                <div class="assert-top">
                  <h3>{{ checkLabel(t.test) }}</h3>
                  <span
                    class="status-badge mono-num"
                    :class="t.status === 'Success' ? 'pass' : 'warn'"
                    >{{ t.status === 'Success' ? 'PASS' : t.status }}</span
                  >
                </div>
                <code class="assert-function mono-num">{{ t.test }}</code>
                <p class="assert-reason">
                  {{
                    t.reason ||
                    (t.status === 'Success'
                      ? '真实 Foundry 断言已执行并通过。'
                      : '此断言尚未通过，请查看原始报告。')
                  }}<template v-if="t.test.includes('OriginalAttack')"
                    >通过表示原始漏洞成功复现，用于对照验证修复必要性。</template
                  >
                </p>
              </article>
            </div>
            <p
              v-if="!current.validation.checks.length"
              class="terminal-empty mono-num"
            >
              报告未提供断言结果。
            </p>
            <NAlert
              v-if="!current.report_matches_source"
              type="warning"
              :bordered="false"
              class="snapshot-warning"
              >当前源文件与报告快照存在差异；以上结果对应保存时版本。</NAlert
            >
          </template>
          <p v-else class="terminal-empty mono-num">
            {{
              loading ? '正在读取 Foundry 验证报告…' : '尚无此案例的验证报告。'
            }}
          </p>
        </div>
      </section>
      <footer class="reference-status mono-num">
        <span :title="current?.scope">{{
          current?.scope || '教学移植，仅验证所测场景'
        }}</span><span
          :title="current?.generated_at ? date(current.generated_at) : ''"
          >{{ current?.report_id || 'NO REPORT' }} ·
          {{ current?.generated_at ? date(current.generated_at) : '—' }}</span
        >
      </footer>
    </section>
  </div>
</template>

<style scoped>
.cases-workbench {
  display: grid;
  grid-template-columns: 300px minmax(0, 1fr);
  height: calc(100dvh - 52px);
  min-height: 0;
  overflow: hidden;
  --case-selected: rgba(255, 255, 255, 0.06);
  --case-pass: #87b6a0;
  --case-fix-bg: rgba(135, 182, 160, 0.035);
}
:global([data-theme='light']) .cases-workbench {
  --case-selected: rgba(28, 14, 12, 0.06);
  --case-pass: #41785b;
  --case-fix-bg: rgba(65, 120, 91, 0.035);
}
.cases-workbench.collapsed {
  grid-template-columns: 48px minmax(0, 1fr);
}
.cases-sidebar {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  background: var(--bg-panel-solid);
  border-right: 1px solid var(--border-subtle);
}
.sidebar-head {
  height: 40px;
  flex: 0 0 40px;
  padding: 0 12px 0 16px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  border-bottom: 1px solid var(--border-subtle);
}
.sidebar-head small {
  font-size: 8px;
  color: var(--text-muted);
  margin-left: 6px;
}
.collapsed .sidebar-head {
  justify-content: center;
  padding: 0;
}
.icon-button {
  width: 28px;
  height: 28px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text-muted);
  display: grid;
  place-items: center;
  flex-shrink: 0;
}
.icon-button:hover:not(:disabled) {
  background: var(--bg-hover);
  color: var(--text-primary);
}
.icon-button:disabled {
  opacity: 0.4;
}
.sidebar-scroll {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
  overflow: auto;
}
.section-label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 11px;
  color: var(--text-secondary);
  margin-bottom: 12px;
}
.section-label > span {
  font-size: 8px;
  color: var(--text-muted);
}
.case-list {
  padding: 20px 12px 18px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.case-list .section-label {
  margin: 0 4px 8px;
}
.case-row {
  display: flex;
  flex-direction: column;
  gap: 8px;
  text-align: left;
  padding: 12px 10px;
  min-height: 60px;
  border: 0;
  border-left: 2px solid transparent;
  border-radius: 0 6px 6px 0;
  background: transparent;
  min-width: 0;
}
.case-row:hover {
  background: var(--bg-elevated);
}
.case-row.selected {
  border-left-color: var(--brand);
  background: var(--case-selected);
}
.case-row strong {
  font-size: 11px;
  font-weight: 500;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 100%;
}
.case-row > span {
  color: var(--text-muted);
  font-size: 10px;
}
.attack-anatomy {
  padding: 20px 16px;
  border-top: 1px solid var(--border-subtle);
}
.attack-anatomy h2 {
  font-size: 13px;
  font-weight: 500;
  line-height: 1.7;
  color: var(--text-primary);
}
.case-intro {
  margin-top: 10px;
  font-size: 11px;
  line-height: 1.85;
  color: var(--text-muted);
}
.attack-timeline {
  list-style: none;
  padding: 0;
  margin: 20px 0;
}
.attack-timeline li {
  position: relative;
  display: grid;
  grid-template-columns: 22px minmax(0, 1fr);
  gap: 10px;
  padding-bottom: 16px;
}
.attack-timeline li:last-child {
  padding-bottom: 0;
}
.attack-timeline li:not(:last-child)::after {
  content: '';
  position: absolute;
  width: 1px;
  left: 8px;
  top: 20px;
  bottom: 4px;
  background: var(--border-subtle);
}
.step-index {
  padding-top: 2px;
  font-size: 10px;
  color: var(--text-muted);
}
.attack-timeline p {
  font-family: var(--font-mono);
  font-size: 11px;
  line-height: 1.8;
  color: var(--text-secondary);
}
.fix-label {
  margin-bottom: 10px;
}
.fix-strategy {
  margin: 0;
  border-left: 2px solid var(--case-pass);
  background: var(--case-fix-bg);
  padding: 8px 10px;
  font-size: 11px;
  line-height: 1.8;
  color: var(--text-secondary);
}
.sidebar-loading {
  padding: 20px 16px;
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 11px;
  color: var(--text-muted);
}
.sidebar-alert {
  margin: 12px;
  font-size: 11px;
  overflow-wrap: anywhere;
}
.text-button {
  font-size: 11px;
  border: 0;
  padding: 8px 0 0;
  background: transparent;
  text-decoration: underline;
}
.hash-section {
  margin-top: auto;
  border-top: 1px solid var(--border-subtle);
  padding: 16px;
}
.hash-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
  margin-bottom: 16px;
  font-size: 10px;
  color: var(--text-secondary);
}
.snapshot-badge {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 3px 4px;
  border-radius: 4px;
  font-size: 8px;
  white-space: nowrap;
}
.snapshot-badge.pass {
  color: var(--case-pass);
  background: var(--sem-emerald-soft);
}
.snapshot-badge.warn {
  color: var(--sem-amber);
  background: var(--sem-amber-soft);
}
.hash-item + .hash-item {
  margin-top: 10px;
}
.hash-label {
  font-family: var(--font-mono);
  font-size: 9px;
  color: var(--text-muted);
}
.hash-value {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.hash-value code {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 10px;
  color: var(--text-secondary);
}
.hash-value button:has(svg.lucide-check) {
  color: var(--case-pass);
}
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}
.reference-stage {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  background: var(--bg-code);
}
.diff-stage {
  flex: 1;
  display: flex;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
}
.compiler-meta {
  font-size: 8px;
  color: var(--text-muted);
  flex-shrink: 0;
  white-space: nowrap;
}
.code-waiting {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  flex: 1;
  padding: 24px;
  gap: 14px;
  text-align: center;
  color: var(--text-muted);
}
.code-waiting span {
  font-size: 10px;
  letter-spacing: 0.08em;
}
.code-waiting p {
  font-size: 11px;
}
.assertion-terminal {
  display: flex;
  flex-direction: column;
  height: 195px;
  flex: 0 0 195px;
  min-height: 0;
  border-top: 1px solid var(--border-subtle);
  background: var(--bg-code);
}
.assertion-terminal.folded {
  height: 36px;
  flex-basis: 36px;
}
.terminal-head {
  height: 36px;
  flex: 0 0 36px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 8px 0 14px;
  background: var(--bg-panel-solid);
  border-bottom: 1px solid var(--border-subtle);
}
.terminal-title,
.terminal-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.terminal-title > span:first-child {
  font-size: 11px;
  white-space: nowrap;
}
.status-badge {
  display: inline-flex;
  align-items: center;
  padding: 2px 5px;
  border-radius: 4px;
  border: 0;
  font-size: 9px;
  white-space: nowrap;
}
.status-badge.pass {
  color: var(--case-pass);
  background: var(--sem-emerald-soft);
}
.status-badge.warn {
  color: var(--sem-amber);
  background: var(--sem-amber-soft);
}
.download-report {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 10px;
  color: var(--text-muted);
  white-space: nowrap;
}
.download-report:hover {
  color: var(--text-primary);
}
.terminal-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
}
.assert-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.assert-item {
  padding: 10px 14px;
  min-width: 0;
}
.assert-item:nth-child(odd) {
  border-right: 1px solid var(--border-subtle);
}
.assert-item:nth-child(n + 3) {
  border-top: 1px solid var(--border-subtle);
}
.assert-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.assert-top h3 {
  font-size: 11px;
  font-weight: 500;
  min-width: 0;
}
.assert-function {
  display: block;
  font-size: 10px;
  color: var(--text-secondary);
  margin-top: 5px;
  overflow-wrap: anywhere;
}
.assert-reason {
  margin-top: 5px;
  font-size: 10px;
  line-height: 1.65;
  color: var(--text-muted);
}
.terminal-empty {
  padding: 16px;
  font-size: 10px;
  color: var(--text-muted);
}
.snapshot-warning {
  margin: 12px 14px;
  font-size: 11px;
}
.reference-status {
  height: 28px;
  flex: 0 0 28px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 14px;
  border-top: 1px solid var(--border-subtle);
  background: var(--bg-panel-solid);
  color: var(--text-muted);
  font-size: 9px;
}
.reference-status span {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
}
.reference-status span:last-child {
  flex-shrink: 0;
  text-align: right;
}
@media (max-width: 1150px) and (min-width: 901px) {
  .compiler-meta {
    font-size: 7px;
  }
  .terminal-title > span:first-child {
    font-size: 10px;
  }
  .download-report {
    font-size: 9px;
  }
  .terminal-title {
    gap: 6px;
  }
  .reference-status {
    font-size: 8px;
  }
  .reference-status span:last-child {
    flex-shrink: 1;
  }
}
@media (max-width: 900px) {
  .cases-workbench,
  .cases-workbench.collapsed {
    height: auto;
    min-height: calc(100dvh - 52px);
    grid-template-columns: 1fr;
    overflow: visible;
  }
  .sidebar-scroll {
    display: grid;
    grid-template-columns: 1fr 1fr;
    overflow: visible;
  }
  .attack-anatomy {
    border-top: 0;
    border-left: 1px solid var(--border-subtle);
  }
  .hash-section {
    grid-column: 1 / -1;
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px 20px;
  }
  .hash-heading {
    grid-column: 1 / -1;
    margin-bottom: 4px;
  }
  .hash-item + .hash-item {
    margin-top: 0;
  }
  .hash-item {
    min-width: 0;
  }
  .diff-stage {
    flex: none;
    height: 60dvh;
    min-height: 340px;
  }
  .assertion-terminal {
    height: 260px;
    flex-basis: 260px;
  }
  .terminal-title > span:first-child {
    font-size: 10px;
  }
  .terminal-title {
    gap: 6px;
  }
  .download-report span {
    display: none;
  }
  .download-report {
    padding: 5px;
  }
  .reference-status {
    font-size: 8px;
  }
  .reference-status span:last-child {
    flex-shrink: 1;
  }
}
@media (max-width: 520px) {
  .sidebar-scroll {
    display: flex;
  }
  .attack-anatomy {
    border-left: 0;
    border-top: 1px solid var(--border-subtle);
  }
  .hash-section {
    display: block;
  }
  .hash-heading {
    margin-bottom: 12px;
  }
  .hash-item + .hash-item {
    margin-top: 10px;
  }
  .assert-grid {
    grid-template-columns: 1fr;
  }
  .assert-item:nth-child(odd) {
    border-right: 0;
  }
  .assert-item + .assert-item {
    border-top: 1px solid var(--border-subtle);
  }
  .compiler-meta {
    font-size: 8px;
  }
}

.attack-timeline li,
.fix-strategy {
  cursor: pointer;
  transition:
    color 200ms var(--motion-ease),
    background-color 200ms var(--motion-ease);
}
.attack-timeline li:hover p {
  color: var(--text-primary);
}
.fix-strategy:hover {
  background: rgba(135, 182, 160, 0.07);
}
</style>
