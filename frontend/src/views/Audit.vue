<script setup lang="ts">
import { computed, ref, onMounted, onUnmounted, watchEffect } from 'vue'
import { usePersistentSidebar } from '../composables/useMicroInteractions'
import { useRoute, useRouter } from 'vue-router'
import {
  NButton,
  NSelect,
  NTabs,
  NTabPane,
  NAlert,
  NSpin,
  useMessage,
} from 'naive-ui'
import {
  UploadCloud,
  FileCode2,
  Play,
  ChevronRight,
  CheckCircle2,
  ScanLine,
  PanelLeftClose,
  PanelLeftOpen,
} from 'lucide-vue-next'
import { useCommandPalette } from '../composables/useCommandPalette'
import ReviewDetails from '../components/ReviewDetails.vue'
import CodeViewer, {
  type CodeHighlightRange,
} from '../components/CodeViewer.vue'
import {
  api,
  methods,
  methodName,
  categories,
  severity,
  type Method,
  type Job,
  type AuditInput,
  type Sample,
  type Finding,
} from '../api/audit'

defineOptions({ name: 'Audit' })

const route = useRoute()
const router = useRouter()
const message = useMessage()

const samples = ref<Sample[]>([])
const settings = ref({
  compiler_versions: [] as string[],
  max_input_bytes: 200000,
  llm_configured: false,
  llm_model: '',
})
const input = ref<AuditInput | null>(null)
const sample = ref<string | null>(null)
const compiler = ref<string | null>(null)
const mode = ref('sample')
const selected = ref<Method[]>(['rules', 'slither'])
const job = ref<Job | null>(null)
const loading = ref(false)
const submitting = ref(false)
const error = ref('')
const filter = ref('all')
const category = ref('all')
const risk = ref('all')
const line = ref(0)
const end = ref(0)
const locateTick = ref(0)
const now = ref(Date.now())
const dragging = ref(false)
const pending = ref<string | null>(null)
const collapsed = usePersistentSidebar('audit')
const diagnosticTab = ref('findings')
const hoveredFinding = ref<CodeHighlightRange | null>(null)
const hoveredCodeLine = ref(0)
function isLinkedFinding(f: Finding) {
  return (
    hoveredCodeLine.value >= f.start_line &&
    hoveredCodeLine.value <= (f.end_line || f.start_line) &&
    hoveredCodeLine.value > 0
  )
}

const executionSummary = computed(() => {
  if (!job.value) return '引擎待命'
  const states = Object.values(job.value.methods)
  const seconds = Math.max(
    0,
    ...states.map((s) => s?.result?.elapsed_seconds || 0),
  )
  return `${finished.value}/${states.length} 引擎完成 · ${seconds.toFixed(2)}s${busy.value ? ' · 运行中' : ' · 最长引擎耗时'}`
})
function reviewReasons(origins?: string[]) {
  const reviews =
    job.value?.methods.collaborative?.result?.metadata.reviews || []
  return reviews.filter((r: { id: string }) => origins?.includes(r.id))
}

let poll: ReturnType<typeof setTimeout> | undefined
let clock: ReturnType<typeof setInterval> | undefined
let inputVersion = 0

const busy = computed(
  () => submitting.value || (!!job.value && job.value.status !== 'finished'),
)
const source = computed(() => job.value?.input || input.value)
const options = computed(() =>
  samples.value.map((s) => ({ label: `${s.id} · ${s.name}`, value: s.id })),
)

const findings = computed(() =>
  methods
    .flatMap((m) =>
      (job.value?.methods[m]?.result?.findings || []).map((f, i) => ({
        ...f,
        method: m,
        origins: job.value?.methods[m]?.result?.metadata.finding_origins?.[
          i
        ] as string[] | undefined,
        key: `${m}-${i}`,
      })),
    )
    .filter(
      (f) =>
        (filter.value === 'all' || f.method === filter.value) &&
        (category.value === 'all' || f.vulnerability_type === category.value) &&
        (risk.value === 'all' || f.severity === risk.value),
    )
    .sort(
      (a, b) =>
        ['high', 'medium', 'low', 'informational', 'optimization'].indexOf(
          a.severity,
        ) -
          ['high', 'medium', 'low', 'informational', 'optimization'].indexOf(
            b.severity,
          ) || a.start_line - b.start_line,
    ),
)

const codeHighlights = computed<CodeHighlightRange[]>(() =>
  findings.value.map((f) => ({
    start: f.start_line,
    end: f.end_line || f.start_line,
    severity: f.severity,
  })),
)

const total = computed(() =>
  methods.reduce(
    (n, m) => n + (job.value?.methods[m]?.result?.findings.length || 0),
    0,
  ),
)
const finished = computed(
  () =>
    Object.values(job.value?.methods || {}).filter((s) =>
      ['success', 'error'].includes(s!.status),
    ).length,
)

const stateLabel: Record<string, string> = {
  queued: '待执行',
  running: '执行中',
  success: '完成',
  error: '失败',
}

const descriptions: Record<Method, string> = {
  rules: 'solc AST 人工规则',
  slither: '静态分析与数据流',
  llm: 'DeepSeek 独立审计',
  collaborative: 'Slither 告警复核 + 补漏',
}

function originBadge(origins?: string[]) {
  if (!origins?.length) return null
  const hasAlert = origins.some((o) => o.startsWith('A'))
  const hasLlm = origins.some((o) => o.startsWith('L'))
  if (hasAlert && hasLlm)
    return { kind: 'confirmed', text: 'Confirmed + Supplemented' }
  if (hasLlm) return { kind: 'supplemented', text: 'Supplemented' }
  return { kind: 'confirmed', text: 'Confirmed' }
}

function reset() {
  job.value = null
  error.value = ''
  line.value = 0
  end.value = 0
  filter.value = 'all'
  pending.value = null
  sessionStorage.removeItem('audit-task')
  router.replace({ path: '/audit', query: {} })
  clearTimeout(poll)
}

async function selectSample(id: string) {
  const v = ++inputVersion
  reset()
  sample.value = id
  input.value = null
  loading.value = true
  try {
    const data = await api<AuditInput>(`/api/samples/${id}`)
    if (v !== inputVersion) return
    input.value = data
    compiler.value = data.compiler_version || null
  } catch (e) {
    error.value = String(e instanceof Error ? e.message : e)
  } finally {
    if (v === inputVersion) loading.value = false
  }
}

async function upload(file?: File) {
  if (!file || busy.value) return
  reset()
  const v = ++inputVersion
  input.value = null
  sample.value = null
  loading.value = true
  try {
    const body = new FormData()
    body.append('file', file)
    const data = await api<AuditInput>('/api/uploads', { method: 'POST', body })
    if (v !== inputVersion) return
    input.value = data
    compiler.value = settings.value.compiler_versions.includes('0.8.31')
      ? '0.8.31'
      : settings.value.compiler_versions[0] || null
    message.success('源码已加载，请确认编译器版本')
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    if (v === inputVersion) loading.value = false
  }
}

function fileChange(event: Event) {
  upload((event.target as HTMLInputElement).files?.[0])
  ;(event.target as HTMLInputElement).value = ''
}

function drop(event: DragEvent) {
  dragging.value = false
  if (event.dataTransfer?.files.length !== 1) {
    message.warning('请每次上传一个自包含合约')
    return
  }
  upload(event.dataTransfer.files[0])
}

function toggleMethod(m: Method) {
  if (busy.value) return
  if ((m === 'llm' || m === 'collaborative') && !settings.value.llm_configured)
    return
  const exists = selected.value.includes(m)
  selected.value = exists
    ? selected.value.filter((x) => x !== m)
    : [...selected.value, m]
  pending.value = null
}

async function refresh(id: string) {
  clearTimeout(poll)
  try {
    const data = await api<Job>(`/api/audits/${id}`)
    if (job.value && job.value.id !== id) return
    job.value = data
    input.value = data.input
    compiler.value = data.input.compiler_version || null
    error.value = ''
    if (data.status !== 'finished') {
      poll = setTimeout(() => refresh(id), document.hidden ? 10000 : 2000)
    }
  } catch (e) {
    error.value = (e as Error).message
  }
}

async function start() {
  if (!input.value || !compiler.value || !selected.value.length || busy.value)
    return
  submitting.value = true
  error.value = ''
  pending.value ||= crypto.randomUUID()
  sessionStorage.setItem('audit-task', pending.value)
  try {
    const body = {
      request_id: pending.value,
      sample_id: sample.value || undefined,
      upload_id: sample.value
        ? undefined
        : input.value.id || input.value.sample_id,
      compiler_version: compiler.value,
      methods: selected.value,
    }
    const data = await api<Job>('/api/audits', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    job.value = data
    pending.value = null
    sessionStorage.setItem('audit-task', data.id)
    router.replace({ path: '/audit', query: { task: data.id } })
    refresh(data.id)
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    submitting.value = false
  }
}

function locate(f: Finding) {
  line.value = f.start_line
  end.value = f.end_line || f.start_line
  locateTick.value++
}

function locateLines(s: number, e: number) {
  line.value = s
  end.value = e || s
  locateTick.value++
}

function elapsed(m: Method) {
  const s = job.value?.methods[m]
  if (s?.result) return `${s.result.elapsed_seconds.toFixed(2)}s`
  return s?.started_at
    ? `${Math.max(0, Math.floor((now.value - new Date(s.started_at).getTime()) / 1000))}s`
    : '—'
}

function comparison(m: Method, c: string) {
  const s = job.value?.methods[m]
  return !s
    ? '未选择'
    : s.status === 'error'
      ? '执行失败'
      : s.status !== 'success'
        ? '尚未完成'
        : s.result?.findings.some((f) => f.vulnerability_type === c)
          ? '检出'
          : '未检出'
}

const { auditCommands } = useCommandPalette()
watchEffect(() => {
  if (route.path !== '/audit') {
    auditCommands.value = []
    return
  }
  auditCommands.value = [
    {
      id: 'audit-run',
      label: job.value ? '重新运行检测' : '运行检测',
      keywords: 'run audit scan yunxing jiance 运行审计',
      detail: '当前合约',
      disabled:
        busy.value ||
        !source.value ||
        !compiler.value ||
        !selected.value.length ||
        loading.value,
      action: start,
    },
    ...samples.value.map((s) => ({
      id: `sample-${s.id}`,
      label: `切换样本 ${s.id} · ${s.name}`,
      keywords: 'sample contract yangben 合约',
      detail: '内置样本',
      disabled: busy.value,
      action: () => {
        if (!busy.value) {
          mode.value = 'sample'
          return selectSample(s.id)
        }
      },
    })),
  ]
})

onMounted(async () => {
  clock = setInterval(() => {
    now.value = Date.now()
  }, 1000)
  try {
    ;[samples.value, settings.value] = await Promise.all([
      api<Sample[]>('/api/samples'),
      api<typeof settings.value>('/api/settings'),
    ])
    const id = String(
      route.query.task || sessionStorage.getItem('audit-task') || '',
    )
    if (id) {
      await refresh(id)
      if (job.value) {
        sample.value = samples.value.some(
          (s) => s.id === job.value!.input.sample_id,
        )
          ? job.value.input.sample_id!
          : null
        mode.value = sample.value ? 'sample' : 'upload'
        selected.value = Object.keys(job.value.methods) as Method[]
      }
    }
  } catch (e) {
    error.value = (e as Error).message
  }
})

onUnmounted(() => {
  clearTimeout(poll)
  clearInterval(clock)
})
</script>

<template>
  <div class="audit-workbench" :class="{ collapsed }">
    <aside class="task-sidebar" aria-label="审计任务配置">
      <div class="sidebar-head">
        <span v-if="!collapsed"
          >任务配置 <small class="mono-num">/ AUDIT</small></span
        >
        <button
          class="icon-button"
          :title="collapsed ? '展开任务配置' : '收起任务配置'"
          :aria-label="collapsed ? '展开任务配置' : '收起任务配置'"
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
        <ScanLine :size="17" />
      </div>
      <div v-show="!collapsed" class="sidebar-content">
        <div class="config-stack">
          <div class="config-block source-block">
            <div class="config-label">
              <span>输入合约</span>
              <button
                v-if="mode === 'sample'"
                type="button"
                class="sb-link"
                :disabled="busy"
                @click="selectSample('SCA-001')"
              >
                试用 SimpleDAO <ChevronRight :size="13" />
              </button>
            </div>
            <NTabs
              :value="mode"
              type="segment"
              size="small"
              :disabled="busy"
              @update:value="
                (v) => {
                  if (!busy) {
                    mode = v
                    inputVersion++
                    reset()
                    input = null
                    sample = null
                    loading = false
                  }
                }
              "
            >
              <NTabPane name="sample" tab="内置样本">
                <NSelect
                  :value="sample"
                  :options="options"
                  filterable
                  size="small"
                  placeholder="选择公开合约样本"
                  :disabled="busy"
                  @update:value="selectSample"
                />
              </NTabPane>
              <NTabPane name="upload" tab="上传 .sol">
                <label
                  class="upload-compact"
                  :class="{ dragging, disabled: busy }"
                  @dragover.prevent="!busy && (dragging = true)"
                  @dragleave.prevent="dragging = false"
                  @drop.prevent="drop"
                >
                  <UploadCloud :size="16" />
                  <span
                    >拖入或选择 .sol（≤
                    {{ (settings.max_input_bytes / 1000).toFixed(0) }}
                    KB）</span
                  >
                  <input
                    type="file"
                    accept=".sol"
                    :disabled="busy"
                    aria-label="上传 Solidity 合约"
                    @change="fileChange"
                  />
                </label>
              </NTabPane>
            </NTabs>
            <div v-if="loading" class="config-status">
              <NSpin size="small" /> 正在读取源码…
            </div>
            <div v-else-if="source" class="config-file mono-num">
              <FileCode2 :size="13" />
              <span :title="source.file_name">{{ source.file_name }}</span>
              <CheckCircle2 :size="13" />
            </div>
          </div>

          <!-- 编译器 -->
          <div class="config-block compiler-block">
            <div class="config-label">
              <span>编译器</span>
              <span class="sb-micro mono-num">{{
                sample ? 'FIXED' : 'SELECT'
              }}</span>
            </div>
            <NSelect
              id="compiler"
              v-model:value="compiler"
              size="small"
              :options="
                settings.compiler_versions.map((v) => ({
                  label: `solc ${v}`,
                  value: v,
                }))
              "
              :disabled="busy || !!sample"
              placeholder="选择版本"
              @update:value="pending = null"
            />
            <p class="config-hint">
              {{
                selected.includes('llm') || selected.includes('collaborative')
                  ? '已选 LLM 引擎：将发送源码至 DeepSeek API'
                  : settings.llm_configured
                    ? '默认仅执行本地静态引擎'
                    : '服务端未配置 LLM API Key'
              }}
            </p>
          </div>

          <div class="config-block">
            <div class="config-label">
              检测引擎 <small class="mono-num">{{ selected.length }} / 4</small>
            </div>
            <div class="engine-list">
              <button
                v-for="m in methods"
                :key="m"
                class="engine-row"
                :class="{ active: selected.includes(m) }"
                :aria-pressed="selected.includes(m)"
                :disabled="
                  busy ||
                  ((m === 'llm' || m === 'collaborative') &&
                    !settings.llm_configured)
                "
                :title="descriptions[m]"
                @click="toggleMethod(m)"
              >
                <span class="engine-checkbox">{{
                  selected.includes(m) ? '✓' : ''
                }}</span>
                <span>{{ methodName[m] }}</span>
                <small
                  v-if="job?.methods[m]"
                  class="engine-state mono-num"
                  :class="job.methods[m]?.status"
                  :title="stateLabel[job.methods[m]!.status]"
                  >{{
                    job.methods[m]?.status === 'success'
                      ? '✓'
                      : job.methods[m]?.status === 'error'
                        ? '!'
                        : job.methods[m]?.status === 'running'
                          ? '◌'
                          : '·'
                  }}
                  {{ elapsed(m) }}</small
                >
                <small
                  v-else-if="m === 'llm' || m === 'collaborative'"
                  class="engine-state mono-num"
                  >API</small
                >
              </button>
            </div>
          </div>
          <NButton
            type="primary"
            block
            :loading="busy"
            :disabled="!source || !compiler || !selected.length || loading"
            @click="start"
          >
            <template #icon><Play :size="14" /></template
            >{{ busy ? '检测进行中' : job ? '重新运行检测' : '运行检测' }}
          </NButton>
          <RouterLink
            v-if="
              job?.methods.collaborative?.result?.status === 'success' &&
              job.methods.collaborative.result.findings.length
            "
            :to="{ path: '/repair', query: { audit: job.id } }"
            class="repair-link"
            >前往 AI 修复工坊 <ChevronRight :size="13"
          /></RouterLink>
          <NAlert
            v-if="error"
            type="error"
            :bordered="false"
            class="task-error"
          >
            <p>{{ error }}</p>
            <button class="text-button" v-if="job" @click="refresh(job.id)">
              重新连接任务
            </button>
            <button class="text-button" v-else @click="error = ''">
              关闭提示
            </button>
          </NAlert>
        </div>
        <div class="core-telemetry" :class="{ running: busy }">
          <div class="core-image" aria-hidden="true" />
          <div class="core-copy">
            <div class="telemetry-label mono-num">
              <span :class="{ running: busy }" />{{
                busy ? 'ANALYSIS ACTIVE' : 'SECURITY CORE'
              }}
            </div>
            <p>重入 · 访问控制 · 未检查调用</p>
            <RouterLink to="/manual-repair"
              >标准修复案例库 <ChevronRight :size="12"
            /></RouterLink>
          </div>
        </div>
      </div>
    </aside>

    <section class="source-pane" aria-label="源码工作区">
      <CodeViewer
        :source="source?.source || ''"
        :file-name="source?.file_name || '等待选择合约.sol'"
        :start="line"
        :end="end"
        :locate-tick="locateTick"
        :highlights="codeHighlights"
        :scanning="busy"
        :hover-range="hoveredFinding"
        @hover-line="hoveredCodeLine = $event"
        :finding-count="total"
        :execution-summary="executionSummary"
        ide
      />
    </section>

    <section class="diagnostic-pane" aria-label="审计诊断">
      <div class="diagnostic-tabs" role="tablist" aria-label="诊断视图">
        <button
          id="findings-tab"
          role="tab"
          :aria-selected="diagnosticTab === 'findings'"
          aria-controls="findings-panel"
          :tabindex="diagnosticTab === 'findings' ? 0 : -1"
          :class="{ active: diagnosticTab === 'findings' }"
          @click="diagnosticTab = 'findings'"
          @keydown.right.prevent="
            diagnosticTab = 'matrix'
            ;(
              ($event.currentTarget as HTMLElement)
                .nextElementSibling as HTMLElement
            )?.focus()
          "
        >
          漏洞告警 <span class="mono-num">({{ total }})</span>
        </button>
        <button
          id="matrix-tab"
          role="tab"
          :aria-selected="diagnosticTab === 'matrix'"
          aria-controls="matrix-panel"
          :tabindex="diagnosticTab === 'matrix' ? 0 : -1"
          :class="{ active: diagnosticTab === 'matrix' }"
          @click="diagnosticTab = 'matrix'"
          @keydown.left.prevent="
            diagnosticTab = 'findings'
            ;(
              ($event.currentTarget as HTMLElement)
                .previousElementSibling as HTMLElement
            )?.focus()
          "
        >
          引擎命中矩阵
        </button>
      </div>
      <div
        v-show="diagnosticTab === 'findings'"
        id="findings-panel"
        class="findings-panel"
        role="tabpanel"
        aria-labelledby="findings-tab"
      >
        <div class="findings-toolbar">
          <div class="category-filters">
            <button
              :class="{ active: category === 'all' }"
              @click="category = 'all'"
            >
              全部
            </button>
            <button
              v-for="(label, key) in categories"
              :key="key"
              :class="{ active: category === key }"
              @click="category = key"
            >
              {{ label.replace('外部', '') }}
            </button>
          </div>
          <div class="filter-selects">
            <NSelect
              v-model:value="filter"
              size="small"
              aria-label="筛选检测引擎"
              :options="[
                { label: '全部引擎', value: 'all' },
                ...methods
                  .filter((m) => job?.methods[m])
                  .map((m) => ({ label: methodName[m], value: m })),
              ]"
            />
            <NSelect
              v-model:value="risk"
              size="small"
              aria-label="筛选风险等级"
              :options="[
                { label: '全部风险', value: 'all' },
                ...Object.entries(severity).map(([value, label]) => ({
                  value,
                  label,
                })),
              ]"
            />
          </div>
        </div>
        <div class="findings-scroll" aria-live="polite">
          <NAlert
            v-for="m in methods.filter(
              (m) => job?.methods[m]?.status === 'error',
            )"
            :key="m"
            type="error"
            :bordered="false"
            ><strong>{{ methodName[m] }} 执行失败</strong>
            <p>{{ job?.methods[m]?.error }}</p></NAlert
          >
          <article
            @click="locate(f)"
            v-for="f in findings"
            :key="f.key"
            class="semgrep-card"
            @mouseenter="
              hoveredFinding = {
                start: f.start_line,
                end: f.end_line || f.start_line,
              }
            "
            @mouseleave="hoveredFinding = null"
            :class="[
              `sev-${f.severity}`,
              {
                'code-linked': isLinkedFinding(f),
                chosen:
                  line === f.start_line && end === (f.end_line || f.start_line),
              },
            ]"
          >
            <div class="semgrep-top">
              <div class="semgrep-tags">
                <span class="risk-pill" :class="f.severity">{{
                  severity[f.severity] || f.severity
                }}</span>
                <span
                  class="method-badge mono-num"
                  :class="`method-${f.method}`"
                  >{{ methodName[f.method] }}</span
                >
                <span
                  v-if="originBadge(f.origins)"
                  class="origin-pill mono-num"
                  :class="originBadge(f.origins)!.kind"
                >
                  {{ originBadge(f.origins)!.text }}
                </span>
              </div>
              <button
                type="button"
                class="locate-btn mono-num"
                @click.stop="locate(f)"
              >
                <span
                  >L{{ f.start_line }}–{{ f.end_line || f.start_line }}</span
                >
              </button>
            </div>

            <button type="button" class="semgrep-title" @click.stop="locate(f)">
              <span>{{
                categories[f.vulnerability_type] || f.vulnerability_type
              }}</span>
              <small class="mono-num"
                >{{ f.contract || f.file
                }}{{ f.function ? `.${f.function}()` : '' }}</small
              >
            </button>

            <p class="semgrep-desc">{{ f.description }}</p>

            <details class="semgrep-details" @click.stop>
              <summary>代码证据与修复建议</summary>
              <p>{{ f.description }}</p>
              <p v-if="f.origins?.length" class="mono-num">
                来源：{{ f.origins.join(', ') }}
              </p>
              <pre v-for="(e, i) in f.evidence" :key="i" class="mono-num">{{
                e.snippet
              }}</pre>
              <p
                v-for="review in f.method === 'collaborative'
                  ? reviewReasons(f.origins)
                  : []"
                :key="review.id"
                class="review-reason"
              >
                <strong>Confirmed · {{ review.id }}</strong
                ><br />{{ review.reason }}
              </p>
              <p v-if="f.recommendation">{{ f.recommendation }}</p>
              <p v-else class="sb-micro">本方法未提供修复建议。</p>
              <RouterLink
                v-if="job"
                class="repair-context-link"
                :to="{ path: '/repair', query: { audit: job.id } }"
                title="带入当前审计合约；候选生成需有目标发现的成功协同审计结果"
                >带入 AI 修复 <span>→</span></RouterLink
              >
            </details>
          </article>

          <div
            v-if="!findings.length"
            class="findings-empty"
            :class="{ running: busy }"
          >
            <img src="/audit-core-visual.png" alt="" />
            <span class="mono-num empty-label">{{
              busy
                ? 'ANALYZING CONTRACT'
                : !job
                  ? 'READY TO ANALYZE'
                  : total
                    ? 'NO MATCHING FINDINGS'
                    : Object.values(job.methods).some(
                          (m) => m?.status === 'error',
                        )
                      ? 'ANALYSIS INCOMPLETE'
                      : 'NO TARGET FINDINGS'
            }}</span>
            <h3>
              {{
                busy
                  ? '引擎正在分析合约'
                  : !job
                    ? '等待运行审计'
                    : total
                      ? '当前筛选无匹配告警'
                      : '本轮未报告目标漏洞'
              }}
            </h3>
            <p>
              {{
                !job
                  ? '选择样本或上传 .sol，配置引擎后运行检测。'
                  : busy
                    ? '已完成引擎的发现将在此实时显示。'
                    : '仅覆盖三类目标漏洞；请结合引擎状态和复核证据判断。'
              }}
            </p>
          </div>
          <details
            v-if="job?.methods.collaborative?.result"
            class="review-drawer"
          >
            <summary>
              协同复核依据
              <span class="mono-num">Confirmed / Filtered / Supplemented</span>
            </summary>
            <ReviewDetails
              :result="job.methods.collaborative.result"
              @locate="locateLines"
            />
          </details>
        </div>
        <div class="diagnostic-foot mono-num">
          {{ findings.length }} / {{ total }} 条告警
          <span>{{ busy ? '● LIVE' : job ? '审计结果' : '等待任务' }}</span>
        </div>
      </div>
      <div
        v-show="diagnosticTab === 'matrix'"
        id="matrix-panel"
        class="matrix-panel"
        role="tabpanel"
        aria-labelledby="matrix-tab"
      >
        <div class="matrix-heading">
          <span class="mono-num">DETECTION COVERAGE</span>
          <h3>跨引擎命中对照</h3>
          <p>按漏洞类别对照本轮检测结果。</p>
        </div>
        <table class="hit-matrix">
          <thead>
            <tr>
              <th>类别</th>
              <th v-for="m in methods" :key="m" class="mono-num">
                {{ m === 'collaborative' ? '协同' : methodName[m] }}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(label, c) in categories" :key="c">
              <th>{{ label.replace('外部', '') }}</th>
              <td
                v-for="m in methods"
                :key="m"
                :title="`${methodName[m]} · ${label}：${comparison(m, c)}`"
              >
                <span
                  class="matrix-symbol"
                  :class="{
                    hit: comparison(m, c) === '检出',
                    miss: comparison(m, c) === '未检出',
                    failed: comparison(m, c) === '执行失败',
                  }"
                  :aria-label="comparison(m, c)"
                  >{{
                    comparison(m, c) === '检出'
                      ? '●'
                      : comparison(m, c) === '未检出'
                        ? '○'
                        : comparison(m, c) === '执行失败'
                          ? '!'
                          : comparison(m, c) === '尚未完成'
                            ? '◌'
                            : '—'
                  }}</span
                >
              </td>
            </tr>
          </tbody>
        </table>
        <div class="matrix-legend">
          <span><i class="hit">●</i> 检出</span><span>○ 未检出</span
          ><span>— 未选择</span><span>◌ 执行中</span><span>! 失败</span>
        </div>
        <p class="matrix-note">
          未检出表示该引擎未报告此类漏洞，不等同于合约安全。
        </p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.audit-workbench {
  display: grid;
  grid-template-columns: 260px minmax(0, 1fr) 390px;
  height: calc(100dvh - 52px);
  min-height: 0;
  overflow: hidden;
}
.audit-workbench.collapsed {
  grid-template-columns: 48px minmax(0, 1fr) 390px;
}
.task-sidebar,
.diagnostic-pane {
  background: var(--bg-panel-solid);
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.sidebar-head {
  height: 40px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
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
  background: transparent;
  border: 0;
  border-radius: 6px;
  color: var(--text-muted);
}
.icon-button:hover {
  background: var(--bg-hover);
  color: var(--text-primary);
}
.sidebar-content {
  display: flex;
  flex: 1;
  min-height: 0;
  flex-direction: column;
  overflow: auto;
}
.config-stack {
  padding: 20px 16px 12px;
  display: flex;
  flex-direction: column;
  gap: 22px;
}
.config-block {
  display: flex;
  flex-direction: column;
  gap: 9px;
  min-width: 0;
}
.config-label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 5px;
  font-size: 12px;
  color: var(--text-secondary);
}
.config-label small {
  font-size: 10px;
  color: var(--text-muted);
}
.config-label .sb-link {
  font-size: 10px;
  color: var(--text-muted);
  gap: 0;
}
.config-status,
.config-file {
  display: flex;
  gap: 6px;
  align-items: center;
  color: var(--text-muted);
  font-size: 10px;
}
.config-file span {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.config-file svg {
  flex-shrink: 0;
}
.compiler-block :deep(.n-base-selection-label) {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
}
.config-hint {
  color: var(--text-muted);
  font-size: 10px;
  line-height: 1.7;
}
.upload-compact {
  position: relative;
  display: flex;
  gap: 8px;
  padding: 12px 8px;
  font-size: 11px;
  line-height: 1.7;
  background: var(--bg-code);
  border: 1px dashed var(--border-strong);
  border-radius: 6px;
  cursor: pointer;
}
.upload-compact input {
  position: absolute;
  inset: 0;
  opacity: 0;
  width: 100%;
  cursor: pointer;
}
.upload-compact.dragging {
  background: var(--bg-hover);
}
.engine-list {
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.engine-row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 36px;
  padding: 0 8px;
  border: 0;
  border-left: 2px solid transparent;
  border-radius: 0 6px 6px 0;
  background: transparent;
  font-size: 12px;
  color: var(--text-secondary);
  text-align: left;
}
.engine-row.active {
  background: var(--bg-selected);
  border-left-color: var(--brand);
  color: var(--text-primary);
}
.engine-row:disabled {
  opacity: 0.45;
}
.engine-row:disabled.active {
  opacity: 0.8;
}
.engine-checkbox {
  font-size: 9px;
  width: 12px;
  height: 12px;
  display: grid;
  place-items: center;
  border: 1px solid var(--border-strong);
  border-radius: 3px;
}
.engine-state {
  margin-left: auto;
  color: var(--text-muted);
  font-size: 9px;
  white-space: nowrap;
}
.engine-state.success {
  color: var(--sem-emerald);
}
.engine-state.error {
  color: var(--sem-rose);
}
.repair-link {
  display: flex;
  justify-content: center;
  align-items: center;
  color: var(--text-secondary);
  font-size: 11px;
  margin-top: -10px;
}
.task-error {
  overflow-wrap: anywhere;
  font-size: 11px;
}
.text-button {
  background: transparent;
  border: 0;
  padding: 8px 0 0;
  text-decoration: underline;
}
.core-telemetry {
  position: relative;
  min-height: 218px;
  margin-top: auto;
  flex-shrink: 0;
  overflow: hidden;
}
.core-image {
  position: absolute;
  inset: 0;
  background: url('/audit-core-visual.png') center 20% / 230px auto no-repeat;
  opacity: 0.45;
  mask-image: radial-gradient(
    ellipse 60% 60% at 50% 32%,
    #000 10%,
    transparent 80%
  );
}
.core-copy {
  position: relative;
  padding: 142px 16px 20px;
  background: linear-gradient(transparent 40%, var(--bg-panel-solid) 82%);
}
.telemetry-label {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 9px;
  letter-spacing: 0.1em;
  color: var(--text-muted);
}
.telemetry-label span {
  width: 4px;
  height: 4px;
  background: var(--sem-emerald);
  border-radius: 50%;
}
.core-copy p {
  font-size: 10px;
  color: var(--text-secondary);
  margin: 9px 0;
}
.core-copy a {
  display: inline-flex;
  align-items: center;
  font-size: 10px;
  color: var(--text-muted);
}
.running .core-image,
.findings-empty.running img {
  animation: core-breathe 350ms var(--motion-ease) infinite;
}
.source-pane {
  min-width: 0;
  min-height: 0;
  display: flex;
  border-left: 1px solid var(--border-subtle);
  border-right: 1px solid var(--border-subtle);
}
.diagnostic-tabs {
  height: 40px;
  flex-shrink: 0;
  display: flex;
  border-bottom: 1px solid var(--border-subtle);
  padding: 0 8px;
  gap: 4px;
  align-items: center;
}
.diagnostic-tabs button {
  border: 0;
  background: transparent;
  color: var(--text-muted);
  border-radius: 6px;
  font-size: 12px;
  padding: 6px 10px;
}
.diagnostic-tabs button.active {
  background: var(--bg-selected);
  color: var(--text-primary);
}
.diagnostic-tabs span {
  font-size: 10px;
  margin-left: 4px;
}
.findings-panel {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
}
.findings-toolbar {
  padding: 12px 14px;
  border-bottom: 1px solid var(--border-subtle);
}
.category-filters {
  display: flex;
  gap: 2px;
  margin-bottom: 12px;
}
.category-filters button {
  padding: 5px 7px;
  border-radius: 6px;
  border: 0;
  background: transparent;
  color: var(--text-muted);
  font-size: 11px;
  white-space: nowrap;
}
.category-filters button.active {
  background: var(--bg-selected);
  color: var(--text-primary);
}
.filter-selects {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}
.findings-scroll {
  flex: 1;
  min-height: 0;
  overflow: auto;
  display: flex;
  flex-direction: column;
}
.semgrep-card {
  padding: 16px;
  border-bottom: 1px solid var(--border-subtle);
  cursor: pointer;
}
.semgrep-card:hover,
.semgrep-card.chosen {
  background: var(--bg-elevated);
}
.semgrep-top,
.semgrep-tags {
  display: flex;
  align-items: center;
  gap: 6px;
}
.semgrep-top {
  justify-content: space-between;
}
.semgrep-tags {
  flex-wrap: wrap;
  min-width: 0;
}
.method-badge {
  font-size: 10px;
  color: var(--text-muted);
}
.origin-pill {
  font-size: 9px;
  padding: 2px 5px;
  border-radius: 4px;
  background: var(--sem-emerald-soft);
  color: var(--sem-emerald);
}
.origin-pill.supplemented {
  background: var(--sem-sky-soft);
  color: var(--sem-sky);
}
.locate-btn {
  border: 0;
  border-radius: 4px;
  background: var(--bg-elevated);
  color: var(--text-secondary);
  font-size: 10px;
  padding: 4px 6px;
  white-space: nowrap;
}
.semgrep-title {
  background: transparent;
  border: 0;
  padding: 12px 0 7px;
  display: flex;
  flex-direction: column;
  gap: 5px;
  color: var(--text-primary);
  text-align: left;
  font-size: 13px;
}
.semgrep-title small {
  font-size: 10px;
  font-weight: 400;
  color: var(--text-muted);
  overflow-wrap: anywhere;
}
.semgrep-desc {
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
  font-size: 12px;
  line-height: 1.75;
  color: var(--text-secondary);
  overflow-wrap: anywhere;
}
.semgrep-details {
  margin-top: 10px;
  font-size: 11px;
  color: var(--text-secondary);
  line-height: 1.7;
}
.semgrep-details summary {
  cursor: pointer;
  color: var(--text-muted);
  font-size: 10px;
}
.semgrep-details pre {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  background: var(--bg-code);
  padding: 10px;
  font-size: 10px;
  border-radius: 6px;
}
.review-reason {
  padding: 8px 0;
}
.findings-empty {
  flex: 1;
  min-height: 320px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  text-align: center;
  padding: 24px;
  gap: 12px;
}
.findings-empty img {
  width: 140px;
  height: 140px;
  object-fit: cover;
  opacity: 0.55;
  mask-image: radial-gradient(circle, #000 15%, transparent 72%);
  margin-bottom: -12px;
}
.empty-label {
  font-size: 9px;
  letter-spacing: 0.12em;
  color: var(--text-muted);
}
.findings-empty h3 {
  font-size: 13px;
  font-weight: 500;
}
.findings-empty p {
  font-size: 11px;
  line-height: 1.8;
  color: var(--text-muted);
  max-width: 270px;
}
.diagnostic-foot {
  min-height: 28px;
  padding: 0 14px;
  border-top: 1px solid var(--border-subtle);
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 9px;
  color: var(--text-muted);
}
.review-drawer {
  border-top: 1px solid var(--border-subtle);
  padding: 14px;
}
.review-drawer > summary {
  cursor: pointer;
  font-size: 12px;
  color: var(--text-secondary);
}
.review-drawer > summary span {
  display: block;
  margin-top: 7px;
  font-size: 8px;
  color: var(--text-muted);
}
.review-drawer :deep(.rv-panel) {
  border: 0;
  background: transparent;
  box-shadow: none;
  border-radius: 0;
}
.review-drawer :deep(.sb-panel-head),
.review-drawer :deep(.sb-panel-body) {
  padding: 12px 0;
  background: transparent;
}
.review-drawer :deep(.sb-panel-head) {
  flex-wrap: wrap;
}
.review-drawer :deep(.rv-stats-strip) {
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
}
.review-drawer :deep(.rv-stat-pill),
.review-drawer :deep(.rv-card),
.review-drawer :deep(.rv-details) {
  border: 0;
  border-radius: 0;
  background: transparent;
  padding: 8px 0;
  border-bottom: 1px solid var(--border-subtle);
}
.review-drawer :deep(.rv-badge) {
  font-size: 10px;
}
.matrix-panel {
  flex: 1;
  overflow: auto;
  padding: 24px 16px;
}
.matrix-heading > span {
  color: var(--text-muted);
  font-size: 9px;
  letter-spacing: 0.12em;
}
.matrix-heading h3 {
  font-size: 15px;
  margin-top: 10px;
  font-weight: 500;
}
.matrix-heading p {
  font-size: 11px;
  color: var(--text-muted);
  margin-top: 8px;
}
.hit-matrix {
  width: 100%;
  border-collapse: collapse;
  margin-top: 24px;
  font-size: 11px;
}
.hit-matrix th {
  font-weight: 400;
  color: var(--text-muted);
  text-align: left;
  font-size: 10px;
}
.hit-matrix td,
.hit-matrix th {
  height: 44px;
  border-bottom: 1px solid var(--border-subtle);
}
.hit-matrix td,
.hit-matrix thead th:not(:first-child) {
  text-align: center;
}
.matrix-symbol {
  font-family: var(--font-mono);
  font-size: 17px;
  color: var(--text-muted);
}
.matrix-symbol.miss {
  color: var(--border-strong);
}
.matrix-symbol.hit,
.hit {
  color: var(--sem-rose);
}
.matrix-symbol.failed {
  color: var(--sem-amber);
}
.matrix-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  margin-top: 22px;
  font-size: 10px;
  color: var(--text-muted);
}
.matrix-legend i {
  font-style: normal;
}
.matrix-note {
  margin-top: 24px;
  color: var(--text-muted);
  font-size: 11px;
  line-height: 1.8;
}
@keyframes core-breathe {
  50% {
    filter: drop-shadow(0 0 18px rgba(232, 90, 42, 0.4));
    opacity: 0.65;
  }
}
@media (min-width: 901px) and (max-width: 1150px) {
  .audit-workbench {
    grid-template-columns: 230px minmax(0, 1fr) 340px;
  }
  .audit-workbench.collapsed {
    grid-template-columns: 48px minmax(0, 1fr) 340px;
  }
}
@media (max-width: 900px) {
  .audit-workbench,
  .audit-workbench.collapsed {
    height: auto;
    min-height: calc(100dvh - 52px);
    overflow: visible;
    grid-template-columns: 1fr;
  }
  .task-sidebar {
    border-bottom: 1px solid var(--border-subtle);
  }
  .sidebar-content {
    overflow: visible;
  }
  .config-stack {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 16px;
  }
  .core-telemetry {
    display: none;
  }
  .source-pane {
    height: 60dvh;
    min-height: 350px;
    border: 0;
  }
  .diagnostic-pane {
    min-height: 500px;
  }
  .findings-scroll {
    max-height: 70dvh;
    min-height: 350px;
  }
  .matrix-panel {
    min-height: 400px;
  }
}
@media (max-width: 480px) {
  .config-stack {
    grid-template-columns: 1fr;
  }
}

.semgrep-card {
  position: relative;
}
.semgrep-card::before {
  content: '';
  position: absolute;
  top: 12px;
  bottom: 12px;
  left: 0;
  width: 2px;
  background: var(--brand);
  opacity: 0;
  transition: opacity 200ms var(--motion-ease);
}
.semgrep-card.code-linked::before {
  opacity: 1;
}
.repair-context-link {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  margin-top: 12px;
  color: var(--text-secondary);
  font-size: 11px;
}
.repair-context-link span {
  transition: transform 200ms var(--motion-ease);
}
.repair-context-link:hover span {
  transform: translateX(3px);
}
.core-telemetry.running::before {
  content: '';
  position: absolute;
  inset: 12px;
  background: radial-gradient(ellipse, rgba(232, 90, 42, 0.1), transparent 70%);
  animation: core-halo 350ms var(--motion-ease) infinite alternate;
  pointer-events: none;
}
@keyframes core-halo {
  from {
    opacity: 0.3;
  }
  to {
    opacity: 0.7;
  }
}
</style>
