<script setup lang="ts">
import { computed, ref, onActivated, onDeactivated, watch } from 'vue'
import { usePersistentSidebar } from '../composables/useMicroInteractions'
import { useRoute, useRouter } from 'vue-router'
import { NAlert, NButton, NSpin } from 'naive-ui'
import {
  Wrench,
  Check,
  X,
  Clock3,
  PanelLeftClose,
  PanelLeftOpen,
  ChevronDown,
  ChevronUp,
  ExternalLink,
} from 'lucide-vue-next'
import CodeDiffViewer from '../components/CodeDiffViewer.vue'
import { api, categories, type Job } from '../api/audit'

defineOptions({ name: 'Repair' })

interface Usage {
  api_calls: number
  input_tokens: number
  output_tokens: number
  lower_usd: number
  upper_usd: number
  unknown_cost_calls: number
}

interface Stage {
  status: string
  error?: string
  reason?: string
  elapsed_seconds?: number
  explanation?: string
  findings?: {
    vulnerability_type: string
    start_line: number
    description: string
  }[]
  checks?: {
    name: string
    group: string
    status: string
    reason: string | null
  }[]
  diagnostics?: { formattedMessage: string }[]
  diagnostic?: string
  stderr?: string
}

interface Repair {
  status: string
  error?: string
  case: string | null
  requirements: string
  file_name: string
  compiler_version: string
  original: string
  candidate: string | null
  diff: string | null
  usage?: Usage
  stages: Record<
    'before' | 'after' | 'generation' | 'compile' | 'foundry',
    Stage
  >
  origin?: { audit_id?: string; case_id?: string }
  reference?: { run: string; inputs_match: boolean; case: { status: string } }
}

interface Row {
  category: string
  contract: string
  before_count: number | null
  after_count: number | null
  generation: string
  compile: string
  security_pass: number
  security_expected: number
  functional_pass: number
  functional_expected: number
  generation_seconds: number | null
}

const route = useRoute()
const router = useRouter()

const rows = ref<Row[]>([])
const record = ref<Repair | null>(null)
const audit = ref<Job | null>(null)
const requirements = ref('')
const busy = ref(false)
const posting = ref(false)
const error = ref('')
const request = ref('')
const collapsed = usePersistentSidebar('repair')
const strategyOpen = ref(false)
const terminalOpen = ref(true)
const selectedStep = ref<string | null>(null)
const evidenceTab = ref<'compile' | 'foundry' | 'triage'>('compile')
const evidenceTabs = [
  { id: 'compile', label: '01. solc 编译诊断' },
  { id: 'foundry', label: '02. Foundry 安全与功能回归' },
  { id: 'triage', label: '03. 修复前后协同检测对比' },
] as const
const running = computed(
  () =>
    posting.value || ['queued', 'running'].includes(record.value?.status || ''),
)
const currentAuditId = computed(
  () => auditId.value || record.value?.origin?.audit_id || '',
)
const activeCase = computed(() => record.value?.case || caseId.value)
const nextCandidateQuery = computed(() =>
  currentAuditId.value
    ? { audit: currentAuditId.value }
    : record.value?.case
      ? { case: record.value.case }
      : null,
)

function selectEvidence(tab: 'compile' | 'foundry' | 'triage') {
  evidenceTab.value = tab
  selectedStep.value = { compile: '02', foundry: '03', triage: '04' }[tab]
  terminalOpen.value = true
}

function openEvidence(index: string) {
  const tab = { '02': 'compile', '03': 'foundry', '04': 'triage' } as const
  if (index in tab) {
    selectedStep.value = index
    evidenceTab.value = tab[index as keyof typeof tab]
    terminalOpen.value = true
  }
}
function evidenceKey(event: KeyboardEvent) {
  if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
  event.preventDefault()
  const i = evidenceTabs.findIndex((t) => t.id === evidenceTab.value)
  const next =
    event.key === 'Home'
      ? 0
      : event.key === 'End'
        ? evidenceTabs.length - 1
        : (i + (event.key === 'ArrowRight' ? 1 : -1) + evidenceTabs.length) %
          evidenceTabs.length
  selectEvidence(evidenceTabs[next]!.id)
  ;(event.currentTarget as HTMLElement)
    .querySelectorAll<HTMLButtonElement>('[role="tab"]')
    [next]?.focus()
}

const caseId = computed(() =>
  String(route.query.case || rows.value[0]?.category || 'reentrancy'),
)
const auditId = computed(() => String(route.query.audit || ''))
const jobId = computed(() => String(route.query.job || ''))

const labels: Record<string, string> = {
  queued: '排队中',
  running: '执行中',
  finished: '已完成',
  error: '失败',
  failed: '失败',
  passed: '通过',
  success: '通过',
  Success: '通过',
  Failure: '失败',
  Skipped: '跳过',
  interrupted: '已中断',
  not_run: '未执行',
  not_applicable: '无匹配套件',
}

const label = (s: string) => labels[s] || s

function badgeKind(s: string): 'pass' | 'fail' | 'running' | 'neutral' {
  if (['passed', 'success', 'Success', 'finished'].includes(s)) return 'pass'
  if (['error', 'failed', 'Failure', 'interrupted'].includes(s)) return 'fail'
  if (['queued', 'running'].includes(s)) return 'running'
  return 'neutral'
}

let ticket = 0
let timer: ReturnType<typeof setTimeout> | undefined
let active = false

async function refresh() {
  if (!active || route.path !== '/repair') return
  const n = ++ticket
  clearTimeout(timer)
  busy.value = true
  error.value = ''
  try {
    if (!rows.value.length) {
      rows.value = (await api<{ cases: Row[] }>('/api/repairs/history')).cases
    }
    if (n !== ticket) return
    if (jobId.value || !auditId.value) {
      const url = jobId.value
        ? '/api/repairs/jobs/' + encodeURIComponent(jobId.value)
        : '/api/repairs/history/' + encodeURIComponent(caseId.value)
      const data = await api<Repair>(url)
      if (n !== ticket) return
      record.value = data
      if (['queued', 'running'].includes(data.status)) {
        timer = setTimeout(refresh, 2000)
      }
    } else {
      const data = await api<Job>(
        '/api/audits/' + encodeURIComponent(auditId.value),
      )
      if (n === ticket) audit.value = data
    }
  } catch (e) {
    if (n === ticket) error.value = (e as Error).message
  } finally {
    if (n === ticket) busy.value = false
  }
}

function enter() {
  clearTimeout(timer)
  ticket++
  record.value = null
  audit.value = null
  requirements.value = ''
  request.value = ''
  strategyOpen.value = false
  refresh()
}

watch(
  () => route.fullPath,
  () => {
    if (active && route.path === '/repair') enter()
  },
)

onActivated(() => {
  active = true
  enter()
})

onDeactivated(() => {
  active = false
  ticket++
  clearTimeout(timer)
})

async function generate() {
  if (posting.value) return
  posting.value = true
  error.value = ''
  request.value ||= crypto.randomUUID()
  const query = route.fullPath
  try {
    const result = await api<{ id: string }>('/api/repairs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        request_id: request.value,
        case_id: auditId.value ? undefined : caseId.value,
        audit_id: auditId.value || undefined,
        requirements: requirements.value,
      }),
    })
    if (query === route.fullPath) {
      await router.push({ path: '/repair', query: { job: result.id } })
    }
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    posting.value = false
  }
}

const liveFindingCount = computed(
  () => audit.value?.methods.collaborative?.result?.findings.length || 0,
)

const pipelineSteps = computed(() => {
  if (!record.value)
    return [
      {
        index: '01',
        title: '候选生成',
        status: posting.value ? 'running' : 'not_run',
        text: posting.value ? '执行中' : '未执行',
        meta: 'LLM',
      },
      {
        index: '02',
        title: 'solc 编译',
        status: 'not_run',
        text: '未执行',
        meta: '等待候选',
      },
      {
        index: '03',
        title: 'Foundry 回归',
        status: 'not_run',
        text: '未执行',
        meta: '等待编译',
      },
      {
        index: '04',
        title: '修复后协同复检',
        status: 'not_run',
        text: '未执行',
        meta: '等待验证',
      },
    ]
  const st = record.value.stages
  const beforeCount = st.before?.findings?.length
  const afterCount = st.after?.findings?.length
  const deltaText =
    st.before?.status === 'success' && st.after?.status === 'success'
      ? `漏洞 ${beforeCount ?? '—'} → ${afterCount ?? '—'}`
      : label(st.after.status)

  return [
    {
      index: '01',
      title: '候选生成',
      status: st.generation.status,
      text: label(st.generation.status),
      meta: st.generation.elapsed_seconds
        ? `${st.generation.elapsed_seconds.toFixed(2)}s`
        : 'LLM',
    },
    {
      index: '02',
      title: 'solc 编译',
      status: st.compile.status,
      text: label(st.compile.status),
      meta:
        st.compile.elapsed_seconds != null
          ? `${st.compile.elapsed_seconds.toFixed(2)}s`
          : `solc ${record.value.compiler_version}`,
    },
    {
      index: '03',
      title: 'Foundry 回归',
      status: st.foundry.status,
      text: label(st.foundry.status),
      meta: st.foundry.checks?.length
        ? `${st.foundry.checks.filter((c) => c.status === 'Success').length}/${st.foundry.checks.length}`
        : st.foundry.reason || 'SUITE',
    },
    {
      index: '04',
      title: '修复后协同复检',
      status: st.after.status,
      text: deltaText,
      meta: st.after.elapsed_seconds
        ? `${st.after.elapsed_seconds.toFixed(2)}s`
        : 'SLITHER + LLM',
    },
  ]
})

const securityChecks = computed(
  () =>
    record.value?.stages.foundry.checks?.filter(
      (c) => c.group === 'security',
    ) || [],
)
const functionalChecks = computed(
  () =>
    record.value?.stages.foundry.checks?.filter(
      (c) => c.group !== 'security',
    ) || [],
)
</script>

<template>
  <div class="repair-workbench" :class="{ collapsed }">
    <aside class="repair-sidebar" aria-label="修复案例与候选配置">
      <div class="sidebar-head">
        <span v-if="!collapsed"
          >修复控制台 <small class="mono-num">/ REPAIR</small></span
        >
        <button
          type="button"
          class="icon-button"
          :aria-label="collapsed ? '展开修复控制台' : '收起修复控制台'"
          :title="collapsed ? '展开修复控制台' : '收起修复控制台'"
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
        <Wrench :size="17" />
      </div>
      <div v-show="!collapsed" class="sidebar-scroll">
        <section class="case-section" aria-label="内置教学修复案例">
          <div class="section-label">
            教学修复案例 <span class="mono-num">ai-repair-v2</span>
          </div>
          <nav class="case-list" aria-label="选择教学修复案例">
            <RouterLink
              v-for="r in rows"
              :key="r.category"
              :to="{ path: '/repair', query: { case: r.category } }"
              class="case-row"
              :class="{
                selected: !currentAuditId && activeCase === r.category,
              }"
              :aria-current="
                !currentAuditId && activeCase === r.category
                  ? 'page'
                  : undefined
              "
              :title="`编译：${label(r.compile)} · 安全 ${r.security_pass}/${r.security_expected} · 功能 ${r.functional_pass}/${r.functional_expected}`"
            >
              <span class="case-copy"
                ><strong class="mono-num">{{ r.contract }}</strong
                ><span class="case-category">{{
                  categories[r.category]
                }}</span></span
              >
              <span class="case-metrics mono-num"
                ><span
                  >{{ r.before_count ?? '—' }}→{{ r.after_count ?? '—' }}</span
                ><small>{{
                  r.generation_seconds != null
                    ? `${r.generation_seconds.toFixed(2)}s`
                    : '—'
                }}</small></span
              >
            </RouterLink>
            <RouterLink
              v-if="currentAuditId"
              :to="{ path: '/repair', query: { audit: currentAuditId } }"
              class="case-row selected"
              aria-current="page"
            >
              <span class="case-copy"
                ><strong class="mono-num">{{
                  audit?.input.file_name || record?.file_name || '审计合约'
                }}</strong
                ><span class="case-category">从审计工作台带入</span></span
              >
              <span class="case-metrics mono-num"
                >{{
                  audit
                    ? liveFindingCount
                    : (record?.stages.before.findings?.length ?? '—')
                }}
                条</span
              >
            </RouterLink>
          </nav>
        </section>

        <section class="candidate-config" aria-label="生成新候选">
          <div class="section-label">
            {{ jobId ? '当前候选任务' : '生成新候选'
            }}<span v-if="jobId" class="mono-num">LIVE TASK</span>
          </div>
          <details v-if="record?.requirements" class="preset-requirements">
            <summary>当前预设约束</summary>
            <p>{{ record.requirements }}</p>
          </details>
          <template v-if="!jobId">
            <label for="repair-requirements" class="requirements-label">{{
              auditId ? '必须保留的原有功能（必填）' : '补充功能要求（可选）'
            }}</label>
            <textarea
              id="repair-requirements"
              v-model="requirements"
              maxlength="6000"
              rows="4"
              :disabled="posting"
              placeholder="例如：保持 deposit / withdraw 接口与正常存取款逻辑，转账失败时完整回滚。"
              @input="request = ''"
            />
            <NButton
              type="primary"
              block
              :loading="posting"
              :disabled="
                busy ||
                (!auditId && !record) ||
                (!!auditId && (!liveFindingCount || !requirements.trim()))
              "
              @click="generate"
              ><template #icon><Wrench :size="14" /></template
              >生成修复候选</NButton
            >
            <p class="config-hint">
              源码、协同发现与功能要求将发送至 DeepSeek API。
            </p>
          </template>
          <template v-else>
            <div class="task-status mono-num">
              <span
                class="evidence-badge"
                :class="badgeKind(record?.status || 'queued')"
                >{{ label(record?.status || 'queued') }}</span><span
                :title="jobId"
                >{{ jobId.slice(0, 8) }}</span
              >
            </div>
            <RouterLink
              v-if="!running && nextCandidateQuery"
              :to="{ path: '/repair', query: nextCandidateQuery }"
              class="next-candidate-link"
              >配置下一次候选生成 ↗</RouterLink
            >
          </template>
          <NAlert
            v-if="error"
            type="error"
            :bordered="false"
            class="sidebar-alert"
            ><p>{{ error }}</p>
            <button class="text-button" type="button" @click="refresh">
              重新读取
            </button></NAlert
          >
          <NSpin v-if="busy && !record && !audit" :size="16" />
        </section>

        <section class="usage-telemetry mono-num" aria-label="API 消耗遥测">
          <div class="telemetry-title"><span />API TELEMETRY</div>
          <dl>
            <div>
              <dt>API 次数</dt>
              <dd>{{ record?.usage?.api_calls ?? '—' }}</dd>
            </div>
            <div>
              <dt>输入 Token</dt>
              <dd>{{ record?.usage?.input_tokens ?? '—' }}</dd>
            </div>
            <div>
              <dt>输出 Token</dt>
              <dd>{{ record?.usage?.output_tokens ?? '—' }}</dd>
            </div>
          </dl>
          <p class="cost-label">估算费用 · USD</p>
          <p class="cost-value">
            {{
              record?.usage
                ? `$${record.usage.lower_usd.toFixed(6)}–$${record.usage.upper_usd.toFixed(6)}`
                : '—'
            }}
          </p>
          <p v-if="record?.usage?.unknown_cost_calls" class="unknown-cost">
            另有 {{ record.usage.unknown_cost_calls }} 次费用未知
          </p>
        </section>
      </div>
    </aside>

    <main class="repair-stage" aria-label="AI 修复与验证工作区">
      <div class="pipeline-bar" aria-label="4 步验证流水线">
        <div class="pipeline-track" :class="{ 'is-generating': running }">
          <button
            v-for="step in pipelineSteps"
            :key="step.index"
            type="button"
            class="pipeline-node"
            :class="[
              badgeKind(step.status),
              { selected: selectedStep === step.index },
            ]"
            :aria-pressed="selectedStep === step.index"
            :title="`${step.title} · ${step.text} · ${step.meta}`"
            :disabled="step.index === '01'"
            @click="openEvidence(step.index)"
          >
            <span class="step-index mono-num">{{ step.index }}</span>
            <span class="step-copy"
              ><span class="step-title">{{ step.title }}</span
              ><span class="step-meta mono-num"
                ><Check v-if="badgeKind(step.status) === 'pass'" :size="11" /><X
                  v-else-if="badgeKind(step.status) === 'fail'"
                  :size="11"
                /><span
                  v-else-if="badgeKind(step.status) === 'running'"
                  class="running-dot"
                /><Clock3 v-else :size="10" />{{
                  step.index === '04' &&
                  record?.stages.before.status === 'success' &&
                  record?.stages.after.status === 'success'
                    ? `${record.stages.before.findings?.length ?? 0}→${record.stages.after.findings?.length ?? 0}`
                    : step.meta
                }}</span
              ></span
            >
          </button>
        </div>
        <RouterLink
          class="reference-link"
          :to="{
            path: '/manual-repair',
            query: record?.case ? { case: record.case } : {},
          }"
          >对照人工标准修复 <ExternalLink :size="11"
        /></RouterLink>
      </div>

      <div class="strategy-strip" :class="{ expanded: strategyOpen }">
        <button
          type="button"
          class="strategy-toggle"
          :aria-expanded="strategyOpen"
          aria-controls="repair-strategy-description"
          @click="strategyOpen = !strategyOpen"
        >
          <span class="strategy-label">AI 修复策略摘要</span
          ><span class="strategy-preview">{{
            record?.stages.generation.explanation ||
            (running
              ? '候选生成中，等待修复策略返回…'
              : '生成候选后在此查看策略与兼容性说明')
          }}</span
          ><ChevronUp v-if="strategyOpen" :size="13" /><ChevronDown
            v-else
            :size="13"
          />
        </button>
        <div
          id="repair-strategy-description"
          class="strategy-description"
          :aria-hidden="!strategyOpen"
        >
          <div>
            <p>
              {{ record?.stages.generation.explanation || '暂无修复策略。' }}
            </p>
          </div>
        </div>
      </div>
      <div
        v-if="record?.error || record?.stages.generation.error"
        class="stage-alerts"
      >
        <NAlert v-if="record.error" type="warning" :bordered="false">{{
          record.error
        }}</NAlert><NAlert
          v-if="record.stages.generation.error"
          type="error"
          :bordered="false"
          >{{ record.stages.generation.error }}</NAlert
        >
      </div>

      <div class="diff-stage">
        <CodeDiffViewer
          :key="record?.file_name || audit?.input.file_name || 'pending'"
          :original="record?.original || audit?.input.source || ''"
          :modified="record?.candidate || null"
          :diff="record?.diff || null"
          :original-name="
            record?.file_name || audit?.input.file_name || '等待合约.sol'
          "
          :modified-name="`candidate_${record?.file_name || audit?.input.file_name || 'input.sol'}`"
          ide
        />
      </div>

      <section
        class="evidence-terminal"
        :class="{ folded: !terminalOpen }"
        aria-label="分阶段验证证据终端"
      >
        <div class="terminal-head">
          <div
            class="evidence-tabs"
            role="tablist"
            aria-label="验证证据"
            @keydown="evidenceKey"
          >
            <button
              v-for="tab in evidenceTabs"
              :id="`evidence-${tab.id}-tab`"
              :key="tab.id"
              role="tab"
              type="button"
              :aria-selected="evidenceTab === tab.id"
              :aria-controls="`evidence-${tab.id}-panel`"
              :tabindex="evidenceTab === tab.id ? 0 : -1"
              :class="{ active: evidenceTab === tab.id }"
              @click="selectEvidence(tab.id)"
            >
              {{ tab.label }}
            </button>
          </div>
          <button
            type="button"
            class="icon-button"
            :aria-expanded="terminalOpen"
            aria-controls="repair-terminal-body"
            :aria-label="terminalOpen ? '折叠证据终端' : '展开证据终端'"
            :title="terminalOpen ? '折叠证据终端' : '展开证据终端'"
            @click="terminalOpen = !terminalOpen"
          >
            <ChevronDown v-if="terminalOpen" :size="15" /><ChevronUp
              v-else
              :size="15"
            />
          </button>
        </div>
        <div
          v-show="terminalOpen"
          id="repair-terminal-body"
          class="terminal-body"
        >
          <template v-if="record"
            ><div
              v-show="evidenceTab === 'compile'"
              id="evidence-compile-panel"
              role="tabpanel"
              aria-labelledby="evidence-compile-tab"
            >
              <div class="tab-stack">
                <div class="tab-status-row">
                  <span class="sb-tag mono-num"
                    >编译器: solc {{ record.compiler_version }}</span
                  >
                  <span
                    class="evidence-badge"
                    :class="badgeKind(record.stages.compile.status)"
                    >状态: {{ label(record.stages.compile.status) }}</span
                  >
                  <span
                    v-if="record.stages.compile.reason"
                    class="tab-reason"
                    >{{ record.stages.compile.reason }}</span
                  >
                </div>
                <p v-if="record.stages.compile.error" class="stage-err">
                  {{ record.stages.compile.error }}
                </p>
                <pre
                  v-if="
                    record.stages.compile.diagnostic ||
                    record.stages.compile.stderr
                  "
                  class="evidence-pre mono-num"
                  >{{
                    record.stages.compile.diagnostic ||
                    record.stages.compile.stderr
                  }}</pre>
                <template
                  v-if="
                    record.stages.compile.diagnostics?.some(
                      (d) => d.formattedMessage,
                    )
                  "
                >
                  <pre
                    v-for="(d, i) in record.stages.compile.diagnostics.filter(
                      (x) => x.formattedMessage,
                    )"
                    :key="i"
                    class="evidence-pre mono-num"
                    >{{ d.formattedMessage }}</pre>
                </template>
                <p v-else class="tab-empty">无额外编译告警或错误输出。</p>
              </div>
            </div>
            <div
              v-show="evidenceTab === 'foundry'"
              id="evidence-foundry-panel"
              role="tabpanel"
              aria-labelledby="evidence-foundry-tab"
            >
              <div class="tab-stack">
                <div class="tab-status-row">
                  <span
                    class="evidence-badge"
                    :class="badgeKind(record.stages.foundry.status)"
                    >状态: {{ label(record.stages.foundry.status) }}</span
                  >
                  <span
                    v-if="record.stages.foundry.reason"
                    class="tab-reason"
                    >{{ record.stages.foundry.reason }}</span
                  >
                  <span v-if="record.reference" class="sb-tag mono-num">
                    人工参考 {{ record.reference.run }} ·
                    {{ label(record.reference.case.status) }} ·
                    {{
                      record.reference.inputs_match
                        ? '哈希核对一致'
                        : '哈希存在差异'
                    }}
                  </span>
                </div>

                <p v-if="record.stages.foundry.error" class="stage-err">
                  {{ record.stages.foundry.error }}
                </p>
                <div
                  v-if="record.stages.foundry.checks?.length"
                  class="foundry-split"
                >
                  <div>
                    <h4 class="group-title">安全回归断言（Security）</h4>
                    <div class="check-list">
                      <div
                        v-for="c in securityChecks"
                        :key="c.name"
                        class="check-card"
                        :class="badgeKind(c.status)"
                      >
                        <div class="check-top">
                          <code class="mono-num">{{ c.name }}</code>
                          <span
                            class="evidence-badge mono-num"
                            :class="badgeKind(c.status)"
                            >{{ label(c.status) }}</span
                          >
                        </div>
                        <p v-if="c.reason">{{ c.reason }}</p>
                      </div>
                    </div>
                  </div>
                  <div>
                    <h4 class="group-title">功能回归断言（Functional）</h4>
                    <div class="check-list">
                      <div
                        v-for="c in functionalChecks"
                        :key="c.name"
                        class="check-card"
                        :class="badgeKind(c.status)"
                      >
                        <div class="check-top">
                          <code class="mono-num">{{ c.name }}</code>
                          <span
                            class="evidence-badge mono-num"
                            :class="badgeKind(c.status)"
                            >{{ label(c.status) }}</span
                          >
                        </div>
                        <p v-if="c.reason">{{ c.reason }}</p>
                      </div>
                    </div>
                  </div>
                </div>

                <pre
                  v-if="
                    record.stages.foundry.diagnostic ||
                    record.stages.foundry.stderr
                  "
                  class="evidence-pre mono-num"
                  >{{
                    record.stages.foundry.diagnostic ||
                    record.stages.foundry.stderr
                  }}</pre>
                <p
                  v-else-if="!record.stages.foundry.checks?.length"
                  class="tab-empty"
                >
                  {{
                    record.stages.foundry.status === 'not_applicable'
                      ? '当前合约未匹配内置 Foundry 回归测试套件（仅内置三类教学案例提供自动回归）。'
                      : `${label(record.stages.foundry.status)} · 暂无回归断言结果。`
                  }}
                </p>
              </div>
            </div>
            <div
              v-show="evidenceTab === 'triage'"
              id="evidence-triage-panel"
              role="tabpanel"
              aria-labelledby="evidence-triage-tab"
            >
              <div class="before-after-grid">
                <div
                  v-for="stageKey in ['before', 'after'] as const"
                  :key="stageKey"
                  class="stage-col"
                >
                  <div class="stage-col-head">
                    <strong>{{
                      stageKey === 'before'
                        ? '修复前 · 协同检测'
                        : '修复后 · 协同复检'
                    }}</strong>
                    <span
                      class="evidence-badge mono-num"
                      :class="badgeKind(record.stages[stageKey].status)"
                    >
                      {{ label(record.stages[stageKey].status) }}
                      <template
                        v-if="record.stages[stageKey].status === 'success'"
                      >
                        ·
                        {{ record.stages[stageKey].findings?.length || 0 }}
                        条发现
                      </template>
                    </span>
                  </div>
                  <p v-if="record.stages[stageKey].error" class="stage-err">
                    {{ record.stages[stageKey].error }}
                  </p>
                  <ul
                    v-if="record.stages[stageKey].findings?.length"
                    class="finding-ul"
                  >
                    <li
                      v-for="(f, i) in record.stages[stageKey].findings"
                      :key="i"
                    >
                      <strong class="mono-num">
                        {{
                          categories[f.vulnerability_type] ||
                          f.vulnerability_type
                        }}
                        · L{{ f.start_line }}
                      </strong>
                      <p>{{ f.description }}</p>
                    </li>
                  </ul>
                  <p
                    v-else-if="record.stages[stageKey].status === 'success'"
                    class="tab-empty"
                  >
                    未检出三类目标漏洞。
                  </p>
                </div>
              </div>
            </div></template
          >
          <div v-else class="terminal-waiting mono-num">
            <span>WAITING FOR EVIDENCE</span>
            <p>
              {{
                audit
                  ? '从左侧生成候选后，查看编译、回归与协同复检证据。'
                  : busy
                    ? '正在读取修复记录与验证证据…'
                    : '尚无验证证据。'
              }}
            </p>
          </div>
        </div>
      </section>
    </main>
  </div>
</template>

<style scoped>
.repair-workbench {
  display: grid;
  grid-template-columns: 280px minmax(0, 1fr);
  height: calc(100dvh - 52px);
  min-height: 0;
  overflow: hidden;
}
.repair-workbench.collapsed {
  grid-template-columns: 48px minmax(0, 1fr);
}
.repair-sidebar {
  display: flex;
  flex-direction: column;
  min-height: 0;
  min-width: 0;
  background: var(--bg-panel-solid);
  border-right: 1px solid var(--border-subtle);
}
.sidebar-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 40px;
  flex-shrink: 0;
  padding: 0 12px 0 16px;
  border-bottom: 1px solid var(--border-subtle);
  font-size: 12px;
}
.sidebar-head small {
  margin-left: 6px;
  color: var(--text-muted);
  font-size: 9px;
}
.collapsed .sidebar-head {
  padding: 0;
  justify-content: center;
}
.icon-button {
  width: 28px;
  height: 28px;
  display: grid;
  place-items: center;
  flex-shrink: 0;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text-muted);
}
.icon-button:hover {
  background: var(--bg-hover);
  color: var(--text-primary);
}
.sidebar-scroll {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
  overflow: auto;
}
.case-section {
  padding: 20px 12px 18px;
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
.case-section .section-label {
  padding: 0 4px;
}
.case-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.case-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 64px;
  padding: 10px;
  gap: 8px;
  border-left: 2px solid transparent;
  border-radius: 0 6px 6px 0;
}
.case-row:hover {
  background: var(--bg-elevated);
}
.case-row.selected {
  border-left-color: var(--brand);
  background: var(--repair-selected);
}
.case-copy {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
}
.case-copy strong {
  font-size: 11px;
  font-weight: 500;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.case-category {
  font-size: 10px;
  color: var(--text-muted);
}
.case-metrics {
  display: flex;
  flex-direction: column;
  gap: 8px;
  align-items: flex-end;
  flex-shrink: 0;
  font-size: 10px;
  color: var(--text-secondary);
}
.case-metrics small {
  color: var(--text-muted);
  font-size: 9px;
}
.candidate-config {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 20px 16px;
  border-top: 1px solid var(--border-subtle);
}
.candidate-config .section-label {
  margin-bottom: 0;
}
.preset-requirements {
  font-size: 11px;
  color: var(--text-muted);
  line-height: 1.8;
}
.preset-requirements summary {
  cursor: pointer;
}
.preset-requirements p {
  color: var(--text-secondary);
  padding-top: 8px;
}
.requirements-label {
  font-size: 11px;
  color: var(--text-secondary);
}
#repair-requirements {
  width: 100%;
  min-height: 100px;
  max-height: 200px;
  padding: 10px;
  background: var(--bg-code);
  border: 1px solid var(--border-subtle);
  border-radius: 6px;
  color: var(--text-primary);
  font-size: 11px;
  line-height: 1.8;
  resize: vertical;
}
#repair-requirements::placeholder {
  color: var(--text-muted);
}
.config-hint {
  color: var(--text-muted);
  font-size: 10px;
  line-height: 1.8;
}
.sidebar-alert {
  font-size: 11px;
  overflow-wrap: anywhere;
}
.text-button {
  border: 0;
  background: transparent;
  padding: 8px 0 0;
  font-size: 11px;
  text-decoration: underline;
}
.task-status {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 10px;
  color: var(--text-muted);
}
.next-candidate-link {
  font-size: 11px;
  color: var(--text-secondary);
}
.usage-telemetry {
  margin-top: auto;
  padding: 24px 16px 20px;
  color: var(--text-muted);
  border-top: 1px solid var(--border-subtle);
  font-size: 10px;
}
.telemetry-title {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 9px;
  letter-spacing: 0.1em;
  margin-bottom: 18px;
}
.telemetry-title > span {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: var(--text-muted);
}
.usage-telemetry dl {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 0;
}
.usage-telemetry dl > div {
  display: flex;
  justify-content: space-between;
  gap: 12px;
}
.usage-telemetry dd {
  margin: 0;
  color: var(--text-secondary);
}
.cost-label {
  margin-top: 20px;
  font-size: 9px;
}
.cost-value {
  margin-top: 8px;
  color: var(--text-secondary);
  font-size: 10px;
}
.unknown-cost {
  margin-top: 8px;
  color: var(--sem-amber);
}
.repair-stage {
  display: flex;
  flex-direction: column;
  min-height: 0;
  min-width: 0;
  background: var(--bg-code);
}
.pipeline-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  height: 48px;
  flex-shrink: 0;
  padding: 0 14px;
  border-bottom: 1px solid var(--border-subtle);
  background: var(--bg-panel-solid);
}
.pipeline-track {
  display: flex;
  align-items: center;
  flex: 1;
  min-width: 0;
}
.pipeline-node {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
  position: relative;
  min-width: 0;
  border: 0;
  background: transparent;
  text-align: left;
  padding: 5px 12px 5px 0;
  color: var(--text-secondary);
  border-radius: 6px;
}
.pipeline-node + .pipeline-node::before {
  content: '→';
  position: absolute;
  left: -14px;
  top: 50%;
  transform: translateY(-50%);
  color: var(--border-strong);
  font-family: var(--font-mono);
  font-size: 11px;
}
.pipeline-node + .pipeline-node {
  margin-left: 16px;
}
.pipeline-node:disabled {
  cursor: default;
}
.pipeline-node:hover:not(:disabled) {
  background: var(--bg-elevated);
}
.step-index {
  font-size: 9px;
  color: var(--text-muted);
}
.step-copy {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
}
.step-title {
  font-size: 11px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.step-meta {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 9px;
  color: var(--text-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.pass .step-meta {
  color: var(--repair-pass);
}
.fail .step-meta {
  color: var(--sem-rose);
}
.running .step-meta {
  color: var(--sem-amber);
}
.running-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: currentColor;
  animation: solbit-pulse 350ms infinite;
}
.reference-link {
  display: flex;
  align-items: center;
  gap: 5px;
  flex-shrink: 0;
  font-size: 10px;
  color: var(--text-muted);
}
.reference-link:hover {
  color: var(--text-primary);
}
.strategy-strip {
  background: var(--bg-panel-solid);
  border-bottom: 1px solid var(--border-subtle);
  flex-shrink: 0;
}
.strategy-toggle {
  display: flex;
  align-items: center;
  gap: 16px;
  width: 100%;
  min-height: 36px;
  border: 0;
  padding: 0 14px;
  background: transparent;
  text-align: left;
  color: var(--text-muted);
}
.strategy-label {
  color: var(--text-secondary);
  font-size: 10px;
  flex-shrink: 0;
}
.strategy-preview {
  flex: 1;
  min-width: 0;
  font-size: 10px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.strategy-toggle > svg {
  flex-shrink: 0;
}
.strategy-description {
  display: grid;
  grid-template-rows: 0fr;
  transition: grid-template-rows 0.2s var(--motion-ease);
}
.strategy-strip.expanded .strategy-description {
  grid-template-rows: 1fr;
}
.strategy-description > div {
  overflow: hidden;
  min-height: 0;
}
.strategy-description p {
  padding: 0 14px 12px;
  max-height: 140px;
  overflow: auto;
  font-size: 12px;
  line-height: 1.8;
  color: var(--text-secondary);
}
.stage-alerts {
  flex-shrink: 0;
  max-height: 100px;
  overflow: auto;
  font-size: 11px;
}
.diff-stage {
  display: flex;
  flex: 1;
  min-height: 0;
  min-width: 0;
  overflow: hidden;
}
.evidence-terminal {
  display: flex;
  flex-direction: column;
  height: 210px;
  flex: 0 0 210px;
  min-height: 0;
  background: var(--bg-code);
  border-top: 1px solid var(--border-subtle);
}
.evidence-terminal.folded {
  height: 36px;
  flex-basis: 36px;
}
.terminal-head {
  height: 36px;
  flex: 0 0 36px;
  display: flex;
  align-items: center;
  gap: 8px;
  justify-content: space-between;
  padding: 0 8px;
  background: var(--bg-panel-solid);
  border-bottom: 1px solid var(--border-subtle);
}
.evidence-tabs {
  display: flex;
  align-items: center;
  gap: 2px;
  min-width: 0;
  overflow-x: auto;
  height: 100%;
}
.evidence-tabs button {
  white-space: nowrap;
  padding: 5px 10px;
  border: 0;
  background: transparent;
  color: var(--text-muted);
  font-size: 10px;
  border-radius: 6px;
}
.evidence-tabs button.active {
  background: var(--bg-selected);
  color: var(--text-primary);
}
.terminal-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 14px 16px;
  font-size: 11px;
}
.terminal-waiting {
  color: var(--text-muted);
  font-size: 9px;
  letter-spacing: 0.08em;
}
.terminal-waiting p {
  font-family: var(--font-sans);
  letter-spacing: 0;
  font-size: 11px;
  padding-top: 12px;
}
.tab-stack {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.tab-status-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.tab-reason {
  color: var(--text-secondary);
  font-size: 11px;
}
.evidence-badge {
  display: inline-flex;
  align-items: center;
  padding: 2px 6px;
  border: 0;
  border-radius: 4px;
  font-size: 10px;
  color: var(--text-muted);
  background: var(--bg-elevated);
}
.evidence-badge.pass {
  color: var(--repair-pass);
  background: var(--sem-emerald-soft);
}
.evidence-badge.fail {
  color: var(--sem-rose);
  background: var(--sem-rose-soft);
}
.evidence-badge.running {
  color: var(--sem-amber);
  background: var(--sem-amber-soft);
}
.evidence-pre {
  margin: 0;
  padding: 8px 0;
  color: var(--text-secondary);
  font-size: 11px;
  line-height: 1.7;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.tab-empty {
  color: var(--text-muted);
  font-size: 11px;
  padding: 8px 0;
}
.foundry-split,
.before-after-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 24px;
}
.group-title {
  margin: 0 0 8px;
  font-size: 11px;
  font-weight: 500;
  color: var(--text-secondary);
}
.check-card {
  padding: 8px 0;
  border-bottom: 1px solid var(--border-subtle);
}
.check-top {
  display: flex;
  align-items: center;
  gap: 12px;
  justify-content: space-between;
}
.check-top code {
  font-size: 10px;
  overflow-wrap: anywhere;
  min-width: 0;
}
.check-card p {
  margin-top: 6px;
  color: var(--text-muted);
  font-size: 10px;
}
.stage-col {
  min-width: 0;
}
.stage-col-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 10px;
}
.stage-col-head strong {
  font-size: 11px;
  font-weight: 500;
}
.stage-err {
  color: var(--sem-rose);
  overflow-wrap: anywhere;
}
.finding-ul {
  padding: 0;
  margin: 0;
  list-style: none;
}
.finding-ul li {
  padding: 8px 0;
  border-bottom: 1px solid var(--border-subtle);
}
.finding-ul strong {
  font-weight: 400;
  font-size: 10px;
}
.finding-ul p {
  margin-top: 6px;
  color: var(--text-secondary);
  font-size: 11px;
  line-height: 1.7;
}
.repair-workbench {
  --repair-pass: #87b6a0;
  --repair-selected: rgba(255, 255, 255, 0.06);
}
:global([data-theme='light']) .repair-workbench {
  --repair-pass: #41785b;
  --repair-selected: rgba(28, 14, 12, 0.06);
}
@media (max-width: 1100px) and (min-width: 901px) {
  .pipeline-bar {
    gap: 8px;
    padding: 0 10px;
  }
  .pipeline-node {
    gap: 5px;
    padding-right: 4px;
  }
  .pipeline-node + .pipeline-node {
    margin-left: 10px;
  }
  .pipeline-node + .pipeline-node::before {
    left: -10px;
  }
  .step-title {
    font-size: 10px;
  }
  .reference-link {
    font-size: 9px;
  }
}
@media (max-width: 900px) {
  .repair-workbench,
  .repair-workbench.collapsed {
    grid-template-columns: 1fr;
    height: auto;
    overflow: visible;
    min-height: calc(100dvh - 52px);
  }
  .sidebar-scroll {
    overflow: visible;
    display: grid;
    grid-template-columns: 1fr 1fr;
  }
  .candidate-config {
    border-top: 0;
    border-left: 1px solid var(--border-subtle);
  }
  .usage-telemetry {
    grid-column: 1 / -1;
    padding: 14px 16px;
  }
  .usage-telemetry dl {
    flex-direction: row;
    gap: 24px;
    flex-wrap: wrap;
  }
  .usage-telemetry dl > div {
    gap: 12px;
  }
  .telemetry-title {
    margin-bottom: 12px;
  }
  .cost-label {
    margin-top: 12px;
  }
  .repair-stage {
    min-height: 700px;
  }
  .pipeline-bar {
    overflow-x: auto;
  }
  .pipeline-track {
    min-width: 540px;
  }
  .reference-link {
    margin-left: 8px;
  }
  .diff-stage {
    height: 60dvh;
    flex: none;
    min-height: 340px;
  }
  .strategy-preview {
    display: none;
  }
  .strategy-toggle {
    justify-content: space-between;
  }
  .evidence-terminal {
    height: 260px;
    flex-basis: 260px;
  }
  .foundry-split,
  .before-after-grid {
    gap: 14px;
  }
}
@media (max-width: 520px) {
  .sidebar-scroll {
    display: flex;
  }
  .candidate-config {
    border-left: 0;
    border-top: 1px solid var(--border-subtle);
  }
  .foundry-split,
  .before-after-grid {
    grid-template-columns: 1fr;
  }
}

.pipeline-node {
  box-shadow: inset 0 0 0 1px transparent;
  transition:
    box-shadow 200ms var(--motion-ease),
    background-color 200ms var(--motion-ease);
}
.pipeline-node.selected {
  box-shadow: inset 0 0 0 1px rgba(232, 90, 42, 0.38);
  background: rgba(232, 90, 42, 0.035);
}
.is-generating .pipeline-node + .pipeline-node::before {
  color: var(--brand);
  animation: connector-flow 350ms var(--motion-ease) infinite alternate;
}
@keyframes connector-flow {
  from {
    opacity: 0.25;
  }
  to {
    opacity: 0.8;
  }
}
</style>
