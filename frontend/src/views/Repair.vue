<script setup lang="ts">
import { computed, ref, onActivated, onDeactivated, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NAlert, NButton, NSpin, NTabs, NTabPane } from 'naive-ui'
import {
  Wrench,
  History,
  CheckCircle2,
  XCircle,
  Clock3,
  ShieldCheck,
  Terminal,
  FlaskConical,
  GitCompareArrows,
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
  findings?: { vulnerability_type: string; start_line: number; description: string }[]
  checks?: { name: string; group: string; status: string; reason: string | null }[]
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
  stages: Record<'before' | 'after' | 'generation' | 'compile' | 'foundry', Stage>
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

const caseId = computed(() => String(route.query.case || rows.value[0]?.category || 'reentrancy'))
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
      const data = await api<Job>('/api/audits/' + encodeURIComponent(auditId.value))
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
  if (!record.value) return []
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
      meta: st.generation.elapsed_seconds ? `${st.generation.elapsed_seconds.toFixed(2)}s` : 'LLM',
    },
    {
      index: '02',
      title: 'solc 编译',
      status: st.compile.status,
      text: label(st.compile.status),
      meta: `solc ${record.value.compiler_version}`,
    },
    {
      index: '03',
      title: 'Foundry 回归测试',
      status: st.foundry.status,
      text: label(st.foundry.status),
      meta: st.foundry.checks?.length
        ? `${st.foundry.checks.filter((c) => c.status === 'Success').length}/${st.foundry.checks.length} PASSED`
        : st.foundry.reason || 'SUITE',
    },
    {
      index: '04',
      title: '修复后协同复检',
      status: st.after.status,
      text: deltaText,
      meta: st.after.elapsed_seconds ? `${st.after.elapsed_seconds.toFixed(2)}s` : 'SLITHER + LLM',
    },
  ]
})

const securityChecks = computed(
  () => record.value?.stages.foundry.checks?.filter((c) => c.group === 'security') || [],
)
const functionalChecks = computed(
  () => record.value?.stages.foundry.checks?.filter((c) => c.group !== 'security') || [],
)
</script>

<template>
  <div class="ws-page repair-page">
    <div class="ws-header">
      <div>
        <div class="ws-eyebrow"><span class="ws-eyebrow-dot" /> AI REPAIR &amp; VERIFICATION STUDIO</div>
        <h1 class="ws-title">AI 辅助修复工坊<span class="ws-title-accent">.</span></h1>
        <p class="ws-subtitle">基于协同审计证据生成完整修复候选，串行验证 solc 编译、Foundry 回归与复检消警效果。</p>
      </div>
      <div class="ws-header-actions">
        <RouterLink class="sb-btn sm" to="/audit">返回合约审计</RouterLink>
        <RouterLink class="sb-btn sm" to="/manual-repair">标准修复案例库</RouterLink>
      </div>
    </div>

    <NAlert v-if="error" type="error" class="sb-alert" :bordered="false">
      <div class="repair-err-row">
        <span>{{ error }}</span>
        <NButton size="small" @click="refresh">重新读取</NButton>
      </div>
    </NAlert>

    <!-- 教学修复实验速览 -->
    <section class="sb-panel repair-block">
      <div class="sb-panel-head">
        <div class="sb-panel-title">
          <History :size="16" />
          <span>内置教学修复实验（ai-repair-v2）</span>
        </div>
        <span class="sb-micro">CLICK CONTRACT TO INSPECT</span>
      </div>
      <div class="sb-table-wrap">
        <table class="sb-table">
          <thead>
            <tr>
              <th>教学合约</th>
              <th>目标类别</th>
              <th>协同发现 · 前 → 后</th>
              <th>编译</th>
              <th>安全测试</th>
              <th>功能回归</th>
              <th>生成耗时</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in rows" :key="r.category">
              <td>
                <RouterLink class="sb-link mono-num" :to="{ path: '/repair', query: { case: r.category } }">
                  {{ r.contract }}
                </RouterLink>
              </td>
              <td>{{ categories[r.category] }}</td>
              <td class="mono-num">{{ r.before_count ?? '—' }} → {{ r.after_count ?? '—' }}</td>
              <td>{{ label(r.compile) }}</td>
              <td class="mono-num">{{ r.security_pass }} / {{ r.security_expected }}</td>
              <td class="mono-num">{{ r.functional_pass }} / {{ r.functional_expected }}</td>
              <td class="mono-num">{{ r.generation_seconds?.toFixed(2) ?? '—' }} s</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- 发起修复任务表单 -->
    <section v-if="!jobId" class="sb-panel repair-block">
      <div class="sb-panel-head">
        <div class="sb-panel-title">
          <Wrench :size="16" />
          <span>{{ auditId ? '从协同审计生成修复候选' : '针对当前教学案例生成新候选' }}</span>
        </div>
        <span class="sb-tag mono-num">
          {{ auditId ? `${audit?.input.file_name || '加载中…'} · ${liveFindingCount} 条发现` : record?.file_name || caseId }}
        </span>
      </div>
      <div class="sb-panel-body repair-form">
        <p v-if="!auditId && record?.requirements" class="req-context">
          <strong>当前预设约束：</strong>{{ record.requirements }}
        </p>
        <label class="req-label" for="repair-requirements">
          {{ auditId ? '必须保留的合约原有功能说明（必填）' : '补充功能要求（可选）' }}
        </label>
        <textarea
          id="repair-requirements"
          v-model="requirements"
          class="req-textarea"
          maxlength="6000"
          rows="2"
          placeholder="例如：保持原有 deposit/withdraw 接口签名及正常存款提款逻辑，确保转账失败时完整回滚。"
          @input="request = ''"
        />
        <div class="req-actions">
          <span class="req-hint">源码与协同发现将发送至 DeepSeek API 生成候选并运行本地复检。</span>
          <NButton
            type="primary"
            :loading="posting"
            :disabled="busy || (!auditId && !record) || (!!auditId && (!liveFindingCount || !requirements.trim()))"
            @click="generate"
          >
            <template #icon><Wrench :size="15" /></template>
            生成修复候选
          </NButton>
        </div>
      </div>
    </section>

    <div v-if="busy && !record && !audit" class="sb-loading">
      <NSpin />
      <span>正在读取修复记录与验证证据…</span>
    </div>

    <template v-if="record">
      <!-- 横向 4 步验证流水线 -->
      <section class="sb-panel repair-block" aria-label="4 步验证流水线">
        <div class="sb-panel-head">
          <div class="sb-panel-title">
            <ShieldCheck :size="16" />
            <span class="mono-num">{{ record.file_name }}</span>
          </div>
          <div class="pipeline-meta-tags">
            <span class="sb-tag mono-num">{{ jobId ? 'LIVE TASK' : 'ARCHIVE' }}</span>
            <span class="sb-tag mono-num">{{ label(record.status) }}</span>
          </div>
        </div>

        <div class="pipeline-grid">
          <div
            v-for="step in pipelineSteps"
            :key="step.index"
            class="pipe-step"
            :class="badgeKind(step.status)"
          >
            <div class="pipe-top">
              <span class="pipe-num mono-num">{{ step.index }}</span>
              <span class="pipe-badge" :class="badgeKind(step.status)">
                <CheckCircle2 v-if="badgeKind(step.status) === 'pass'" :size="12" />
                <XCircle v-else-if="badgeKind(step.status) === 'fail'" :size="12" />
                <NSpin v-else-if="badgeKind(step.status) === 'running'" :size="10" />
                <Clock3 v-else :size="12" />
                <span>{{ step.text }}</span>
              </span>
            </div>
            <strong class="pipe-title">{{ step.title }}</strong>
            <small class="pipe-sub mono-num">{{ step.meta }}</small>
          </div>
        </div>

        <div v-if="record.error || record.stages.generation.error" class="pipeline-alerts">
          <NAlert v-if="record.error" type="warning" :bordered="false">{{ record.error }}</NAlert>
          <NAlert v-if="record.stages.generation.error" type="error" :bordered="false">{{
            record.stages.generation.error
          }}</NAlert>
        </div>

        <div v-if="record.stages.generation.explanation || record.usage" class="pipeline-summary">
          <p v-if="record.stages.generation.explanation" class="ai-explain">
            <strong>AI 修复策略摘要：</strong>{{ record.stages.generation.explanation }}
          </p>
          <div v-if="record.usage" class="usage-strip mono-num">
            <span>API {{ record.usage.api_calls }} 次</span>
            <span>{{ record.usage.input_tokens }} 输入 / {{ record.usage.output_tokens }} 输出 Token</span>
            <span>估算费用 ${{ record.usage.lower_usd.toFixed(6) }}–${{ record.usage.upper_usd.toFixed(6) }}</span>
          </div>
        </div>
      </section>

      <!-- 代码 Diff 对比（支持 Split / Unified 切换） -->
      <div class="repair-block">
        <CodeDiffViewer
          :original="record.original"
          :modified="record.candidate"
          :diff="record.diff"
          :original-name="record.file_name"
          :modified-name="`candidate_${record.file_name}`"
        />
      </div>

      <!-- 下方 Tab 证据面板 -->
      <section class="sb-panel">
        <div class="sb-panel-head">
          <div class="sb-panel-title">
            <GitCompareArrows :size="16" />
            <span>分阶段验证证据详情</span>
          </div>
          <RouterLink
            v-if="record.case"
            class="sb-link"
            :to="{ path: '/manual-repair', query: { case: record.case } }"
          >
            <span>对照人工标准修复</span>
            <ExternalLink :size="13" />
          </RouterLink>
        </div>

        <div class="sb-panel-body">
          <NTabs type="line" animated>
            <!-- Tab 1: 编译诊断 -->
            <NTabPane name="compile" tab="01. solc 编译诊断">
              <div class="tab-stack">
                <div class="tab-status-row">
                  <span class="sb-tag mono-num">编译器: solc {{ record.compiler_version }}</span>
                  <span class="sb-tag">状态: {{ label(record.stages.compile.status) }}</span>
                  <span v-if="record.stages.compile.reason" class="tab-reason">{{
                    record.stages.compile.reason
                  }}</span>
                </div>
                <template v-if="record.stages.compile.diagnostics?.some((d) => d.formattedMessage)">
                  <pre
                    v-for="(d, i) in record.stages.compile.diagnostics.filter((x) => x.formattedMessage)"
                    :key="i"
                    class="evidence-pre mono-num"
                    >{{ d.formattedMessage }}</pre
                  >
                </template>
                <p v-else class="tab-empty">无额外编译告警或错误输出。</p>
              </div>
            </NTabPane>

            <!-- Tab 2: Foundry 断言明细 -->
            <NTabPane name="foundry" tab="02. Foundry 安全与功能回归">
              <div class="tab-stack">
                <div class="tab-status-row">
                  <span class="sb-tag">状态: {{ label(record.stages.foundry.status) }}</span>
                  <span v-if="record.stages.foundry.reason" class="tab-reason">{{
                    record.stages.foundry.reason
                  }}</span>
                  <span v-if="record.reference" class="sb-tag mono-num">
                    人工参考 {{ record.reference.run }} · {{ label(record.reference.case.status) }} ·
                    {{ record.reference.inputs_match ? '哈希核对一致' : '哈希存在差异' }}
                  </span>
                </div>

                <div v-if="record.stages.foundry.checks?.length" class="foundry-split">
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
                          <span class="sb-tag mono-num">{{ label(c.status) }}</span>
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
                          <span class="sb-tag mono-num">{{ label(c.status) }}</span>
                        </div>
                        <p v-if="c.reason">{{ c.reason }}</p>
                      </div>
                    </div>
                  </div>
                </div>

                <pre
                  v-if="record.stages.foundry.diagnostic || record.stages.foundry.stderr"
                  class="evidence-pre mono-num"
                  >{{ record.stages.foundry.diagnostic || record.stages.foundry.stderr }}</pre
                >
                <p v-else-if="!record.stages.foundry.checks?.length" class="tab-empty">
                  当前合约未匹配内置 Foundry 回归测试套件（仅内置三类教学案例提供自动回归）。
                </p>
              </div>
            </NTabPane>

            <!-- Tab 3: 修复前后协同检测对比 -->
            <NTabPane name="triage" tab="03. 修复前后协同检测对比">
              <div class="before-after-grid">
                <div
                  v-for="stageKey in ['before', 'after'] as const"
                  :key="stageKey"
                  class="stage-col"
                >
                  <div class="stage-col-head">
                    <strong>{{ stageKey === 'before' ? '修复前 · 协同检测' : '修复后 · 协同复检' }}</strong>
                    <span class="sb-tag mono-num">
                      {{ label(record.stages[stageKey].status) }}
                      <template v-if="record.stages[stageKey].status === 'success'">
                        · {{ record.stages[stageKey].findings?.length || 0 }} 条发现
                      </template>
                    </span>
                  </div>
                  <p v-if="record.stages[stageKey].error" class="stage-err">
                    {{ record.stages[stageKey].error }}
                  </p>
                  <ul v-if="record.stages[stageKey].findings?.length" class="finding-ul">
                    <li v-for="(f, i) in record.stages[stageKey].findings" :key="i">
                      <strong class="mono-num">
                        {{ categories[f.vulnerability_type] || f.vulnerability_type }} · L{{ f.start_line }}
                      </strong>
                      <p>{{ f.description }}</p>
                    </li>
                  </ul>
                  <p v-else-if="record.stages[stageKey].status === 'success'" class="tab-empty">
                    未检出三类目标漏洞。
                  </p>
                </div>
              </div>
            </NTabPane>
          </NTabs>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.repair-err-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.repair-block {
  margin-bottom: 16px;
}

.repair-form {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.req-context {
  font-size: 12px;
  color: var(--text-secondary);
  padding: 8px 12px;
  border-radius: 6px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
}

.req-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-primary);
}

.req-textarea {
  width: 100%;
  padding: 10px 12px;
  border-radius: 6px;
  border: 1px solid var(--border-strong);
  background: var(--bg-elevated);
  color: var(--text-primary);
  font-size: 13px;
  line-height: 1.5;
  resize: vertical;
}

.req-textarea:focus {
  border-color: var(--brand);
  outline: none;
}

.req-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.req-hint {
  font-size: 11px;
  color: var(--text-muted);
}

.pipeline-meta-tags {
  display: flex;
  gap: 8px;
}

.pipeline-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  padding: 16px;
}

.pipe-step {
  padding: 13px 15px;
  border-radius: 11px;
  border: 1px solid var(--border-subtle);
  border-top: 3px solid var(--border-strong);
  background: var(--bg-elevated);
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.pipe-step.pass { border-top-color: var(--sem-emerald); }
.pipe-step.fail { border-top-color: var(--sem-rose); }
.pipe-step.running { border-top-color: var(--sem-sky); }

.pipe-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.pipe-num {
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 700;
  color: var(--brand-light);
}

.pipe-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 7px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 600;
  background: var(--bg-panel);
  color: var(--text-secondary);
}

.pipe-badge.pass {
  background: var(--sem-emerald-soft);
  color: var(--sem-emerald);
}

.pipe-badge.fail {
  background: var(--sem-rose-soft);
  color: var(--sem-rose);
}

.pipe-badge.running {
  background: var(--sem-sky-soft);
  color: var(--sem-sky);
}

.pipe-title {
  font-size: 13px;
  color: var(--text-primary);
}

.pipe-sub {
  font-size: 11px;
  color: var(--text-muted);
}

.pipeline-alerts {
  padding: 0 16px 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.pipeline-summary {
  padding: 12px 16px;
  border-top: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.ai-explain {
  font-size: 12px;
  line-height: 1.65;
  color: var(--text-secondary);
}

.ai-explain strong {
  color: var(--text-primary);
}

.usage-strip {
  display: flex;
  gap: 16px;
  flex-wrap: wrap;
  font-size: 11px;
  color: var(--text-muted);
}

.tab-stack {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding-top: 8px;
}

.tab-status-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.tab-reason {
  font-size: 12px;
  color: var(--text-secondary);
}

.evidence-pre {
  margin: 0;
  padding: 12px;
  border-radius: 6px;
  background: var(--bg-code);
  border: 1px solid var(--border-subtle);
  color: var(--text-primary);
  font-size: 11px;
  line-height: 1.6;
  white-space: pre-wrap;
  max-height: 360px;
  overflow: auto;
}

.tab-empty {
  font-size: 12px;
  color: var(--text-muted);
  padding: 8px 0;
}

.foundry-split,
.before-after-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.group-title {
  margin: 0 0 10px;
  font-size: 12px;
  color: var(--text-primary);
}

.check-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.check-card {
  padding: 11px 13px;
  border-radius: 10px;
  border: 1px solid var(--border-subtle);
  border-left: 3px solid var(--border-strong);
  background: var(--bg-elevated);
}

.check-card.pass { border-left-color: var(--sem-emerald); }
.check-card.fail { border-left-color: var(--sem-rose); }

.check-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.check-top code {
  font-size: 11px;
  color: var(--text-primary);
}

.check-card p {
  margin-top: 6px;
  font-size: 11px;
  color: var(--text-secondary);
}

.stage-col {
  padding: 15px;
  border-radius: 11px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
}

.stage-col-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}

.stage-err {
  color: var(--sem-rose);
  font-size: 12px;
}

.finding-ul {
  margin: 0;
  padding-left: 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.finding-ul li strong {
  font-size: 12px;
  color: var(--text-primary);
}

.finding-ul li p {
  margin-top: 3px;
  font-size: 12px;
  line-height: 1.55;
  color: var(--text-secondary);
}

@media (max-width: 960px) {
  .pipeline-grid,
  .foundry-split,
  .before-after-grid {
    grid-template-columns: 1fr;
  }
}
</style>
