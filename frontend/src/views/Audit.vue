<script setup lang="ts">
import { computed, ref, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NButton, NSelect, NTabs, NTabPane, NAlert, NSpin, useMessage } from 'naive-ui'
import {
  UploadCloud,
  FileCode2,
  Play,
  ShieldCheck,
  ScanLine,
  Layers,
  ChevronRight,
  CheckCircle2,
  AlertCircle,
  LocateFixed,
  FlaskConical,
  Wrench,
  Sparkles,
} from 'lucide-vue-next'
import ReviewDetails from '../components/ReviewDetails.vue'
import CodeViewer, { type CodeHighlightRange } from '../components/CodeViewer.vue'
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

let poll: ReturnType<typeof setTimeout> | undefined
let clock: ReturnType<typeof setInterval> | undefined
let inputVersion = 0

const busy = computed(() => submitting.value || (!!job.value && job.value.status !== 'finished'))
const source = computed(() => job.value?.input || input.value)
const options = computed(() => samples.value.map((s) => ({ label: `${s.id} · ${s.name}`, value: s.id })))

const findings = computed(() =>
  methods
    .flatMap((m) =>
      (job.value?.methods[m]?.result?.findings || []).map((f, i) => ({
        ...f,
        method: m,
        origins: job.value?.methods[m]?.result?.metadata.finding_origins?.[i] as string[] | undefined,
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
        ['high', 'medium', 'low', 'informational', 'optimization'].indexOf(a.severity) -
          ['high', 'medium', 'low', 'informational', 'optimization'].indexOf(b.severity) ||
        a.start_line - b.start_line,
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
  methods.reduce((n, m) => n + (job.value?.methods[m]?.result?.findings.length || 0), 0),
)
const finished = computed(
  () => Object.values(job.value?.methods || {}).filter((s) => ['success', 'error'].includes(s!.status)).length,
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
  if (hasAlert && hasLlm) return { kind: 'confirmed', text: `协同确认 + 补充 (${origins.join(', ')})` }
  if (hasLlm) return { kind: 'supplemented', text: `LLM 补充 (${origins.join(', ')})` }
  return { kind: 'confirmed', text: `LLM 确认 (${origins.join(', ')})` }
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
  if ((m === 'llm' || m === 'collaborative') && !settings.value.llm_configured) return
  const exists = selected.value.includes(m)
  selected.value = exists ? selected.value.filter((x) => x !== m) : [...selected.value, m]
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
  if (!input.value || !compiler.value || !selected.value.length || busy.value) return
  submitting.value = true
  error.value = ''
  pending.value ||= crypto.randomUUID()
  sessionStorage.setItem('audit-task', pending.value)
  try {
    const body = {
      request_id: pending.value,
      sample_id: sample.value || undefined,
      upload_id: sample.value ? undefined : input.value.id || input.value.sample_id,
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

onMounted(async () => {
  clock = setInterval(() => {
    now.value = Date.now()
  }, 1000)
  try {
    ;[samples.value, settings.value] = await Promise.all([
      api<Sample[]>('/api/samples'),
      api<typeof settings.value>('/api/settings'),
    ])
    const id = String(route.query.task || sessionStorage.getItem('audit-task') || '')
    if (id) {
      await refresh(id)
      if (job.value) {
        sample.value = samples.value.some((s) => s.id === job.value!.input.sample_id)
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
  <div class="ws-page audit-page">
    <div class="ws-header">
      <div>
        <div class="ws-eyebrow"><span class="ws-eyebrow-dot" /> CONTRACT ANALYSIS WORKSPACE</div>
        <h1 class="ws-title">合约审计工作台<span class="ws-title-accent">.</span></h1>
        <p class="ws-subtitle">配置检测引擎，在源码级视图中定位漏洞、对比方法差异并核查协同复核证据。</p>
      </div>
      <div class="ws-header-actions">
        <RouterLink to="/manual-repair" class="sb-btn sm">
          <FlaskConical :size="14" />
          <span>标准修复案例库</span>
        </RouterLink>
        <span class="sb-tag"><ShieldCheck :size="13" /> 重入 · 访问控制 · 未检查外部调用</span>
      </div>
    </div>

    <NAlert v-if="error" type="error" class="sb-alert" :bordered="false">
      <div class="audit-error-row">
        <span>{{ error }}</span>
        <NButton v-if="job" size="small" @click="refresh(job.id)">重新连接任务</NButton>
        <NButton v-else size="small" @click="error = ''">关闭提示</NButton>
      </div>
    </NAlert>

    <!-- 顶部紧凑任务配置条 -->
    <section class="sb-panel audit-config-bar" aria-label="审计任务配置">
      <div class="config-grid">
        <!-- 输入源 -->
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
                placeholder="选择公开样本 (SCA-001 ~ SCA-040)"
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
                <span>点击或拖入自包含 .sol（≤ {{ (settings.max_input_bytes / 1000).toFixed(0) }} KB）</span>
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
          <div v-if="loading" class="config-status"><NSpin size="small" /> 正在读取源码…</div>
          <div v-else-if="source" class="config-file mono-num">
            <FileCode2 :size="13" />
            <span :title="source.file_name">{{ source.file_name }}</span>
            <CheckCircle2 :size="13" />
          </div>
        </div>

        <!-- 编译器 -->
        <div class="config-block compiler-block">
          <div class="config-label">
            <span>Solidity 编译器</span>
            <span class="sb-micro">{{ sample ? 'FIXED' : 'SELECT' }}</span>
          </div>
          <NSelect
            id="compiler"
            v-model:value="compiler"
            size="small"
            :options="settings.compiler_versions.map((v) => ({ label: `solc ${v}`, value: v }))"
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

        <!-- 四引擎开关 -->
        <div class="config-block engines-block">
          <div class="config-label">
            <span>检测引擎（可多选）</span>
            <span class="sb-micro">{{ selected.length }} / 4 SELECTED</span>
          </div>
          <div class="engine-pills">
            <button
              v-for="m in methods"
              :key="m"
              type="button"
              class="engine-pill"
              :class="{
                active: selected.includes(m),
                disabled: busy || ((m === 'llm' || m === 'collaborative') && !settings.llm_configured),
              }"
              :disabled="busy || ((m === 'llm' || m === 'collaborative') && !settings.llm_configured)"
              :title="descriptions[m]"
              @click="toggleMethod(m)"
            >
              <span class="engine-dot" :class="`dot-${m}`" />
              <span class="engine-name">{{ methodName[m] }}</span>
              <span v-if="m === 'llm' || m === 'collaborative'" class="api-pill mono-num">API</span>
            </button>
          </div>
        </div>

        <!-- 运行按钮 -->
        <div class="config-block action-block">
          <NButton
            type="primary"
            size="large"
            block
            :loading="busy"
            :disabled="!source || !compiler || !selected.length || loading"
            @click="start"
          >
            <template #icon><Play :size="16" /></template>
            {{ busy ? '检测进行中' : job ? '重新运行检测' : '开始审计' }}
          </NButton>
          <span class="action-footnote">仅检测三类目标漏洞 · 绝不自动重试</span>
        </div>
      </div>

      <!-- 实时进度与协同直通修复按钮 -->
      <div v-if="job" class="job-strip" aria-live="polite">
        <div class="job-strip-left">
          <span class="sb-tag mono-num">
            {{ job.status === 'finished' ? 'FINISHED' : 'RUNNING' }} · {{ finished }}/{{
              Object.keys(job.methods).length
            }}
          </span>
          <div class="job-methods">
            <div v-for="m in methods.filter((x) => job?.methods[x])" :key="m" class="job-method-chip">
              <span class="method-label" :class="`method-${m}`">{{ methodName[m] }}</span>
              <span class="chip-state" :class="job.methods[m]?.status">
                <NSpin v-if="job.methods[m]?.status === 'running'" :size="10" />
                <CheckCircle2 v-else-if="job.methods[m]?.status === 'success'" :size="12" />
                <AlertCircle v-else-if="job.methods[m]?.status === 'error'" :size="12" />
                {{ stateLabel[job.methods[m]!.status] }}
              </span>
              <span class="mono-num chip-time">{{ elapsed(m) }}</span>
            </div>
          </div>
        </div>

        <RouterLink
          v-if="
            job?.methods.collaborative?.result?.status === 'success' &&
            job.methods.collaborative.result.findings.length
          "
          class="sb-btn primary sm"
          :to="{ path: '/repair', query: { audit: job.id } }"
        >
          <Wrench :size="13" />
          <span>前往 AI 修复工坊</span>
        </RouterLink>
      </div>
    </section>

    <!-- 核心 IDE 左右分栏 -->
    <div class="audit-ide-split">
      <!-- 左侧 Shiki 源码视图 -->
      <div class="ide-code-col">
        <CodeViewer
          :source="source?.source || ''"
          :file-name="source?.file_name || '等待选择合约'"
          :start="line"
          :end="end"
          :locate-tick="locateTick"
          :highlights="codeHighlights"
        />
      </div>

      <!-- 右侧告警与协同复核面板 -->
      <section class="sb-panel ide-findings-col" aria-label="检测发现">
        <div class="sb-panel-head">
          <div class="sb-panel-title">
            <ScanLine :size="16" />
            <span>检测告警面板</span>
          </div>
          <span class="sb-tag mono-num">{{ findings.length }} / {{ total }}</span>
        </div>

        <!-- 筛选栏 -->
        <div v-if="job" class="findings-toolbar">
          <div class="cat-pills">
            <button
              type="button"
              class="cat-pill"
              :class="{ active: category === 'all' }"
              @click="category = 'all'"
            >
              全部类别
            </button>
            <button
              v-for="(label, key) in categories"
              :key="key"
              type="button"
              class="cat-pill"
              :class="{ active: category === key }"
              @click="category = key"
            >
              {{ label }}
            </button>
          </div>

          <div class="filter-controls">
            <div class="sb-segmented method-seg">
              <button
                v-for="m in ['all', ...methods.filter((x) => job?.methods[x])]"
                :key="m"
                type="button"
                :class="{ active: filter === m }"
                @click="filter = m"
              >
                {{ m === 'all' ? '全部引擎' : methodName[m as Method] }}
              </button>
            </div>
            <NSelect
              v-model:value="risk"
              size="small"
              class="risk-select"
              :options="[
                { label: '全部风险', value: 'all' },
                ...Object.entries(severity).map(([value, label]) => ({ value, label })),
              ]"
            />
          </div>
        </div>

        <!-- 告警列表 -->
        <div class="findings-scroll">
          <div v-if="!job" class="findings-empty">
            <div class="empty-badge">
              <ScanLine :size="28" />
            </div>
            <h3>准备就绪 · 等待运行审计</h3>
            <p>选择上方样本或上传合约，并启用 Rules、Slither、LLM 或协同引擎后开始分析。</p>
          </div>

          <template v-else>
            <NAlert
              v-for="m in methods.filter((x) => job?.methods[x]?.status === 'error')"
              :key="m"
              type="error"
              :bordered="false"
              class="method-err-alert"
            >
              <strong>{{ methodName[m] }} 执行失败</strong>
              <p>{{ job.methods[m]?.error }}</p>
            </NAlert>

            <article
              v-for="f in findings"
              :key="f.key"
              class="semgrep-card"
              :class="[`sev-${f.severity}`, { chosen: line === f.start_line && end === (f.end_line || f.start_line) }]"
            >
              <div class="semgrep-top">
                <div class="semgrep-tags">
                  <span class="risk-pill" :class="f.severity">{{ severity[f.severity] || f.severity }}</span>
                  <span class="method-badge mono-num" :class="`method-${f.method}`">{{ methodName[f.method] }}</span>
                  <span
                    v-if="originBadge(f.origins)"
                    class="origin-pill mono-num"
                    :class="originBadge(f.origins)!.kind"
                  >
                    <Sparkles :size="10" />
                    {{ originBadge(f.origins)!.text }}
                  </span>
                </div>
                <button type="button" class="locate-btn mono-num" @click="locate(f)">
                  <LocateFixed :size="12" />
                  <span>L{{ f.start_line }}–{{ f.end_line || f.start_line }}</span>
                </button>
              </div>

              <button type="button" class="semgrep-title" @click="locate(f)">
                <span>{{ categories[f.vulnerability_type] || f.vulnerability_type }}</span>
                <small class="mono-num">{{ f.contract || f.file }}{{ f.function ? `.${f.function}()` : '' }}</small>
              </button>

              <p class="semgrep-desc">{{ f.description }}</p>

              <details class="semgrep-details">
                <summary>代码证据与修复建议</summary>
                <pre v-for="(e, i) in f.evidence" :key="i" class="mono-num">{{ e.snippet }}</pre>
                <p v-if="f.recommendation">{{ f.recommendation }}</p>
                <p v-else class="sb-micro">本方法未提供修复建议。</p>
              </details>
            </article>

            <div v-if="!findings.length" class="findings-empty">
              <NSpin v-if="busy" size="small" />
              <CheckCircle2 v-else :size="28" class="ok-icon" />
              <h3>{{ busy ? '等待方法返回结果' : '当前筛选无匹配告警' }}</h3>
              <p>{{ busy ? '已完成引擎的发现会实时显示在此处。' : '所选引擎未在当前筛选条件下报告目标漏洞。' }}</p>
            </div>
          </template>
        </div>
      </section>
    </div>

    <!-- 协同复核详情 -->
    <ReviewDetails
      v-if="job?.methods.collaborative?.result"
      :result="job.methods.collaborative.result"
      @locate="locateLines"
    />

    <!-- 四方法类别命中对比 -->
    <section v-if="job" class="sb-panel comparison-panel">
      <div class="sb-panel-head">
        <div class="sb-panel-title">
          <Layers :size="16" />
          <span>四引擎类别命中矩阵</span>
        </div>
        <span class="sb-micro">CATEGORY DETECTION MATRIX</span>
      </div>
      <div class="sb-table-wrap">
        <table class="sb-table">
          <thead>
            <tr>
              <th>漏洞类别</th>
              <th v-for="m in methods" :key="m" :class="`method-${m}`">{{ methodName[m] }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(label, c) in categories" :key="c">
              <td>{{ label }}</td>
              <td v-for="m in methods" :key="m" class="mono-num">{{ comparison(m, c) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<style scoped>
.audit-error-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.audit-config-bar {
  margin-bottom: 16px;
}

.config-grid {
  display: grid;
  grid-template-columns: 1.35fr 0.75fr 1.65fr 0.72fr;
  gap: 16px;
  padding: 14px 16px;
  align-items: start;
}

.config-block {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.config-label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-primary);
}

.upload-compact {
  position: relative;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
  border: 1px dashed var(--border-strong);
  border-radius: 6px;
  background: var(--bg-elevated);
  font-size: 11px;
  color: var(--text-secondary);
  cursor: pointer;
}

.upload-compact.dragging {
  border-color: var(--brand);
  background: var(--brand-soft);
  color: var(--text-primary);
}

.upload-compact input {
  position: absolute;
  inset: 0;
  opacity: 0;
  cursor: pointer;
}

.config-status,
.config-file {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  color: var(--sem-emerald);
}

.config-file span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.config-hint {
  font-size: 11px;
  color: var(--text-muted);
  line-height: 1.4;
}

.engine-pills {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
}

.engine-pill {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 7px 11px;
  border-radius: 10px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 500;
  text-align: left;
  transition: border-color 0.14s ease, background-color 0.14s ease, color 0.14s ease;
}

.engine-pill:hover:not(:disabled) {
  border-color: var(--border-strong);
  color: var(--text-primary);
}

.engine-pill.active {
  border-color: var(--brand);
  background: var(--brand-soft);
  color: var(--text-primary);
  font-weight: 600;
}

.engine-pill.disabled {
  opacity: 0.45;
}

.engine-dot {
  width: 7px;
  height: 7px;
  border-radius: 2px;
  flex-shrink: 0;
}

.dot-rules { background: var(--sem-cobalt); }
.dot-slither { background: var(--sem-emerald); }
.dot-llm { background: var(--sem-sky); }
.dot-collaborative { background: var(--brand); }

.engine-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.api-pill {
  margin-left: auto;
  font-size: 9px;
  padding: 1px 4px;
  border-radius: 3px;
  background: var(--sem-sky-soft);
  color: var(--sem-sky);
}

.action-block {
  justify-content: center;
  padding-top: 20px;
}

.action-footnote {
  font-size: 10px;
  color: var(--text-muted);
  text-align: center;
}

.job-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 10px 16px;
  border-top: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
}

.job-strip-left,
.job-methods {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.job-method-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 8px;
  border-radius: 4px;
  background: var(--bg-panel);
  border: 1px solid var(--border-subtle);
  font-size: 11px;
}

.method-label {
  font-weight: 600;
}

.chip-state {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--text-muted);
}

.chip-state.success { color: var(--sem-emerald); }
.chip-state.error { color: var(--sem-rose); }
.chip-state.running { color: var(--sem-sky); }

.chip-time {
  color: var(--text-muted);
  font-size: 10px;
}

/* IDE 分栏 */
.audit-ide-split {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(340px, 0.95fr);
  gap: 16px;
  align-items: stretch;
}

.ide-code-col {
  display: flex;
  min-width: 0;
}

.ide-findings-col {
  display: flex;
  flex-direction: column;
  max-height: 752px;
}

.findings-toolbar {
  padding: 12px 14px;
  border-bottom: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.cat-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.cat-pill {
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  color: var(--text-secondary);
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 500;
  transition: border-color 0.12s ease, background-color 0.12s ease, color 0.12s ease;
}

.cat-pill.active {
  border-color: var(--brand);
  background: var(--brand-soft);
  color: var(--brand);
  font-weight: 600;
}

.filter-controls {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.method-seg {
  flex: 1;
  min-width: 0;
  overflow-x: auto;
}

.risk-select {
  width: 116px;
  flex-shrink: 0;
}

.findings-scroll {
  padding: 14px;
  flex: 1;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 10px;
  scrollbar-color: var(--scrollbar-thumb) var(--scrollbar-track);
}

.findings-empty {
  flex: 1;
  min-height: 300px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  gap: 10px;
  padding: 20px;
  color: var(--text-muted);
}

.empty-badge {
  width: 56px;
  height: 56px;
  border-radius: 12px;
  display: grid;
  place-items: center;
  background: var(--brand-soft);
  color: var(--brand);
  border: 1px solid var(--brand-border);
}

.ok-icon {
  color: var(--sem-emerald);
}

.findings-empty h3 {
  font-size: 14px;
  color: var(--text-primary);
}

.findings-empty p {
  font-size: 12px;
  line-height: 1.6;
  max-width: 280px;
}

.method-err-alert {
  font-size: 12px;
}

/* Semgrep 风格告警卡片 */
.semgrep-card {
  padding: 13px 15px;
  border-radius: 11px;
  border: 1px solid var(--border-subtle);
  border-left: 3px solid var(--border-strong);
  background: var(--bg-elevated);
  transition: border-color 0.14s ease, background-color 0.14s ease;
}

.semgrep-card.sev-high { border-left-color: var(--sem-rose); }
.semgrep-card.sev-medium { border-left-color: var(--sem-amber); }
.semgrep-card.sev-low { border-left-color: var(--sem-sky); }

.semgrep-card.chosen {
  border-color: var(--brand);
  box-shadow: 0 0 0 1px var(--brand-border);
}

.semgrep-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.semgrep-tags {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.method-badge {
  font-size: 11px;
  font-weight: 600;
}

.origin-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 10px;
  padding: 2px 6px;
  border-radius: 4px;
}

.origin-pill.confirmed {
  background: var(--sem-emerald-soft);
  color: var(--sem-emerald);
}

.origin-pill.supplemented {
  background: var(--sem-sky-soft);
  color: var(--sem-sky);
}

.locate-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1px solid var(--brand-border);
  background: var(--brand-soft);
  color: var(--brand-light);
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
}

.semgrep-title {
  width: 100%;
  background: transparent;
  border: 0;
  padding: 8px 0 4px;
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  text-align: left;
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
}

.semgrep-title small {
  font-size: 11px;
  color: var(--text-muted);
  font-weight: 400;
}

.semgrep-desc {
  font-size: 12px;
  line-height: 1.65;
  color: var(--text-secondary);
  overflow-wrap: anywhere;
}

.semgrep-details {
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid var(--border-subtle);
  font-size: 12px;
  color: var(--text-secondary);
}

.semgrep-details summary {
  cursor: pointer;
  color: var(--brand);
  font-size: 11px;
  font-weight: 600;
}

.semgrep-details pre {
  margin: 8px 0;
  padding: 8px 10px;
  border-radius: 5px;
  background: var(--bg-code);
  border: 1px solid var(--border-subtle);
  font-size: 11px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.semgrep-details p {
  line-height: 1.6;
  margin-top: 6px;
}

.comparison-panel {
  margin-top: 18px;
}

@media (max-width: 1180px) {
  .config-grid {
    grid-template-columns: 1fr 1fr;
  }
  .action-block {
    padding-top: 0;
  }
  .audit-ide-split {
    grid-template-columns: 1fr;
  }
  .ide-findings-col {
    max-height: none;
  }
}

@media (max-width: 680px) {
  .config-grid {
    grid-template-columns: 1fr;
  }
}
</style>
