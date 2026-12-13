<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import {
  usePersistentSidebar,
  useReducedMotion,
  precisionEase,
} from '../composables/useMicroInteractions'
import { useRoute, useRouter } from 'vue-router'
import {
  NSelect,
  NAlert,
  NSpin,
  NDrawer,
  NDrawerContent,
  NEmpty,
} from 'naive-ui'
import {
  Download,
  ChartNoAxesCombined,
  FlaskConical,
  Database,
  Clock3,
  ExternalLink,
  CheckCircle2,
  ImageDown,
  Grid2x2,
  PanelLeftClose,
  PanelLeftOpen,
} from 'lucide-vue-next'
import ResultChart from '../components/ResultChart.vue'
import ConfusionHeatmap from '../components/ConfusionHeatmap.vue'
import ReviewDetails from '../components/ReviewDetails.vue'
import CodeViewer from '../components/CodeViewer.vue'
import {
  api,
  colors,
  methodName,
  type Method,
  type Result,
  categories,
  percent,
  date,
  type Run,
  type ErrorCase,
} from '../api/audit'

defineOptions({ name: 'Results' })

const route = useRoute()
const router = useRouter()

const runs = ref<{ id: string }[]>([])
const runId = ref('')
const run = ref<Run | null>(null)
const category = ref('all')
const view = ref<'common' | 'available'>('common')
const loading = ref(false)
const error = ref('')
const collapsed = usePersistentSidebar('experiments')
const focusedMethod = ref<Method | null>(null)
const reduced = useReducedMotion()
const animatedMetrics = ref<Record<string, number | null>>({})
const resourceProgress = ref(1)
let metricFrame = 0
const activeTab = ref<'metrics' | 'errors' | 'review'>('metrics')
const viewTabs = [
  { id: 'metrics', label: '核心指标与图表' },
  { id: 'errors', label: '逐项误差明细' },
  { id: 'review', label: '协同复核抽样' },
] as const
const errorTypeOptions = [
  { value: 'all', label: '全部误差' },
  { value: 'FP', label: '误报 FP' },
  { value: 'FN', label: '漏报 FN' },
  { value: 'unknown', label: '未知标签' },
  { value: 'predictions', label: '全部预测' },
]
const failureCount = computed(
  () => run.value?.evaluation.resources.reduce((n, r) => n + r.error, 0) || 0,
)
const missingCount = computed(
  () => run.value?.evaluation.resources.reduce((n, r) => n + r.missing, 0) || 0,
)
const errorCount = computed(() =>
  caseType.value === 'predictions'
    ? filteredPredictions.value.length
    : cases.value.length,
)
function viewTabKey(event: KeyboardEvent) {
  if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
  event.preventDefault()
  const i = viewTabs.findIndex((t) => t.id === activeTab.value)
  const next =
    event.key === 'Home'
      ? 0
      : event.key === 'End'
        ? viewTabs.length - 1
        : (i + (event.key === 'ArrowRight' ? 1 : -1) + viewTabs.length) %
          viewTabs.length
  activeTab.value = viewTabs[next]!.id
  ;(event.currentTarget as HTMLElement)
    .querySelectorAll<HTMLButtonElement>('[role="tab"]')
    [next]?.focus()
}

const methodFilter = ref<'all' | Method>('all')
const caseType = ref<'all' | 'FP' | 'FN' | 'unknown' | 'predictions'>('all')
const selected = ref<ErrorCase | null>(null)
const drawer = ref(false)
const caseSource = ref('')
const caseSourceError = ref('')

const overallChartRef = ref<InstanceType<typeof ResultChart>>()
const categoryChartRef = ref<InstanceType<typeof ResultChart>>()
const heatmapRef = ref<InstanceType<typeof ConfusionHeatmap>>()

const methods = computed(
  () => run.value?.evaluation.resources.map((r) => r.method) || [],
)
const sampleReview = ref<Result | null>(null)
const reviewId = ref<string | null>(null)
const reviewError = ref('')
const reviewLoading = ref(false)

let generation = 0
let sourceGeneration = 0
let reviewGeneration = 0

function runShortLabel(id: string) {
  if (id === 'extension-test-v1') return 'Extension'
  if (id === 'baseline-test-v2') return 'Baseline v2'
  if (id === 'baseline-test-v1') return 'Baseline v1'
  return id
}

async function loadReview(id: string) {
  const current = ++reviewGeneration
  reviewId.value = id
  sampleReview.value = null
  reviewError.value = ''
  reviewLoading.value = true
  try {
    const result = await api<Result>(
      `/api/results/${encodeURIComponent(runId.value)}/reviews/${encodeURIComponent(id)}`,
    )
    if (current === reviewGeneration) sampleReview.value = result
  } catch (e) {
    if (current === reviewGeneration) reviewError.value = (e as Error).message
  } finally {
    if (current === reviewGeneration) reviewLoading.value = false
  }
}

const metrics = computed(
  () =>
    run.value?.evaluation.metrics.filter((r) => r.view === view.value) || [],
)
const current = computed(() =>
  metrics.value.filter((r) => r.category === category.value),
)

watch(
  [current, reduced],
  ([rows]) => {
    cancelAnimationFrame(metricFrame)
    const targets: Record<string, number | null> = {}
    for (const row of rows)
      for (const field of ['f1', 'precision', 'recall'] as const)
        targets[`${row.method}:${field}`] = row[field]
    const previous = { ...animatedMetrics.value }
    if (reduced.value || !rows.length) {
      animatedMetrics.value = targets
      resourceProgress.value = 1
      return
    }
    resourceProgress.value = 0
    const started = performance.now()
    const animate = (time: number) => {
      const progress = Math.min(1, (time - started) / 350)
      const eased = precisionEase(progress)
      const next: Record<string, number | null> = {}
      for (const [key, target] of Object.entries(targets)) {
        const from = previous[key] ?? 0
        next[key] = target == null ? null : from + (target - from) * eased
      }
      animatedMetrics.value = next
      resourceProgress.value = eased
      if (progress < 1) metricFrame = requestAnimationFrame(animate)
      else animatedMetrics.value = targets
    }
    metricFrame = requestAnimationFrame(animate)
  },
  { immediate: true },
)
onUnmounted(() => cancelAnimationFrame(metricFrame))
function animatedPercent(method: Method, field: 'f1' | 'precision' | 'recall') {
  const value = animatedMetrics.value[`${method}:${field}`]
  return percent(value === undefined ? metric(method)?.[field] : value)
}

const cases = computed(
  () =>
    run.value?.evaluation.error_cases.filter(
      (c) =>
        (category.value === 'all' || c.category === category.value) &&
        (methodFilter.value === 'all' || c.method === methodFilter.value) &&
        (caseType.value === 'all' ||
          (caseType.value === 'unknown'
            ? !c.outcome
            : c.outcome === caseType.value)),
    ) || [],
)

const filteredPredictions = computed(
  () =>
    run.value?.evaluation.predictions.filter(
      (p) =>
        (category.value === 'all' || p.category === category.value) &&
        (methodFilter.value === 'all' || p.method === methodFilter.value),
    ) || [],
)

function metric(m: string) {
  return current.value.find((r) => r.method === m)
}

function selectCategory(cat: string) {
  category.value = cat
  router.replace({
    path: '/experiments',
    query: { run: runId.value, category: cat },
  })
}

async function load(id: string) {
  const g = ++generation
  reviewGeneration++
  reviewId.value = null
  sampleReview.value = null
  reviewError.value = ''
  reviewLoading.value = false
  loading.value = true
  error.value = ''
  try {
    const data = await api<Run>(`/api/results/${encodeURIComponent(id)}`)
    if (g !== generation) return
    run.value = data
    runId.value = id
    if (
      methodFilter.value !== 'all' &&
      !data.evaluation.resources.some((r) => r.method === methodFilter.value)
    )
      methodFilter.value = 'all'
    drawer.value = false
    view.value = data.evaluation.metrics.some(
      (r) => r.view === 'common' && r.evaluated > 0,
    )
      ? 'common'
      : 'available'
    router.replace({
      path: '/experiments',
      query: { run: id, category: category.value },
    })
  } catch (e) {
    if (g === generation) {
      run.value = null
      error.value = (e as Error).message
    }
  } finally {
    if (g === generation) loading.value = false
  }
}

async function inspect(c: ErrorCase) {
  selected.value = c
  drawer.value = true
  caseSource.value = ''
  caseSourceError.value = ''
  const g = ++sourceGeneration
  try {
    const s = await api<{ source: string }>(`/api/samples/${c.sample_id}`)
    if (g === sourceGeneration) caseSource.value = s.source
  } catch (e) {
    caseSourceError.value = (e as Error).message
  }
}

const position = computed(
  () =>
    selected.value?.findings[0]?.start_line ||
    selected.value?.label_locations[0]?.start_line ||
    0,
)
const incomplete = computed(() =>
  run.value?.evaluation.resources.some((r) => r.error || r.missing),
)
const countKnown = computed(() => {
  const counts = current.value.map((row) => row.evaluated)
  if (new Set(counts).size <= 1) return String(counts[0] ?? 0)
  return current.value
    .map((row) => `${methodName[row.method]} ${row.evaluated}`)
    .join(' / ')
})

onMounted(async () => {
  category.value = Object.keys(categories).includes(
    String(route.query.category),
  )
    ? String(route.query.category)
    : 'all'
  try {
    runs.value = await api('/api/results')
    if (runs.value.length) {
      const requested = route.query.run === 'extension-v2' ? 'Extension v2' : route.query.run
      runId.value = runs.value.some((r) => r.id === requested)
        ? String(requested)
        : runs.value[0]!.id
      await load(runId.value)
    }
  } catch (e) {
    error.value = (e as Error).message
  }
})
</script>

<template>
  <div class="results-workbench" :class="{ collapsed }">
    <aside class="results-sidebar" aria-label="全局实验控制台">
      <div class="sidebar-head">
        <span v-if="!collapsed"
          >实验控制台 <small class="mono-num">/ BENCHMARK</small></span
        ><button
          type="button"
          class="icon-button"
          :aria-label="collapsed ? '展开实验控制台' : '收起实验控制台'"
          :title="collapsed ? '展开实验控制台' : '收起实验控制台'"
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
        <ChartNoAxesCombined :size="17" />
      </div>
      <div v-show="!collapsed" class="sidebar-scroll">
        <section class="control-section">
          <div class="section-label">
            实验版本 <span class="mono-num">FROZEN RUNS</span>
          </div>
          <div class="run-list">
            <button
              v-for="r in runs"
              :key="r.id"
              type="button"
              class="run-row"
              :class="{ active: runId === r.id }"
              :aria-pressed="runId === r.id"
              :title="r.id"
              @click="load(r.id)"
            >
              <span>{{ runShortLabel(r.id) }}</span>
            </button>
          </div>
          <p v-if="run?.id === 'Extension v2'" class="scope-hint">
            复用 15 份历史样本，补测 1 份。耗时与费用包含两批记录。
          </p>
        </section>
        <section class="control-section">
          <div class="section-label">漏洞类别</div>
          <div class="category-grid">
            <button
              type="button"
              :class="{ active: category === 'all' }"
              :aria-pressed="category === 'all'"
              @click="selectCategory('all')"
            >
              全部</button
            ><button
              v-for="(label, key) in categories"
              :key="key"
              type="button"
              :class="{ active: category === key }"
              :aria-pressed="category === key"
              @click="selectCategory(key)"
            >
              {{ label }}
            </button>
          </div>
        </section>
        <section class="control-section">
          <div class="section-label">统计口径</div>
          <div class="sb-segmented scope-switch">
            <button
              type="button"
              :class="{ active: view === 'common' }"
              :aria-pressed="view === 'common'"
              @click="view = 'common'"
            >
              共同成功</button
            ><button
              type="button"
              :class="{ active: view === 'available' }"
              :aria-pressed="view === 'available'"
              @click="view = 'available'"
            >
              各方法可用
            </button>
          </div>
          <p class="scope-hint">
            {{
              view === 'common'
                ? '仅对所有方法共同成功的已知标签组合计分。'
                : '按各方法独立成功的已知标签组合计分。'
            }}未知标签不计分。
          </p>
        </section>
        <details v-if="run && incomplete && !loading" class="failure-notice">
          <summary>
            <span class="notice-dot" /><span
              >本轮 {{ failureCount }} 次失败 · {{ missingCount }} 份缺失</span
            >
          </summary>
          <p>失败不计作阴性，可切换各方法可用口径。</p>
          <dl>
            <div v-for="r in run.evaluation.resources" :key="r.method">
              <dt>{{ methodName[r.method] }}</dt>
              <dd class="mono-num">
                {{ r.success }}/{{ r.expected }} 成功 · {{ r.error }} 失败 ·
                {{ r.missing }} 缺失
              </dd>
            </div>
          </dl>
          <a :href="`/api/results/${encodeURIComponent(run.id)}/download/detections.json`"
            >下载逐条检测记录 ↗</a
          >
        </details>
        <NAlert
          v-if="error"
          type="error"
          :bordered="false"
          class="sidebar-alert"
          ><p>{{ error }}</p>
          <button
            class="text-button"
            type="button"
            @click="runId ? load(runId) : null"
          >
            重试查询
          </button></NAlert
        >
        <div v-if="run" class="sidebar-bottom">
          <div class="download-actions">
            <a
              :href="`/api/results/${encodeURIComponent(run.id)}/download/metrics.csv`"
              class="sb-btn"
              ><Download :size="12" />导出 CSV</a
            ><a
              :href="`/api/results/${encodeURIComponent(run.id)}/download/evaluation.json`"
              class="sb-btn primary"
              ><Download :size="12" />完整 JSON 报告</a
            >
          </div>
          <details class="methodology">
            <summary>查看运行配置与统计口径</summary>
            <p>
              当前评价：<span class="mono-num">{{ countKnown }}</span>
              个已知组合 / 方法。
            </p>
            <p v-for="text in run.limitations" :key="text">{{ text }}</p>
            <pre class="mono-num">{{
              JSON.stringify(
                {
                  model: run.manifest.llm_configuration,
                  protocol: run.manifest.protocol,
                },
                null,
                2,
              )
            }}</pre>
          </details>
        </div>
      </div>
    </aside>

    <section class="analysis-stage" aria-label="引擎评测分析视图">
      <div class="view-bar">
        <div
          class="view-tabs"
          role="tablist"
          aria-label="评测视图"
          @keydown="viewTabKey"
        >
          <button
            v-for="tab in viewTabs"
            :id="`results-${tab.id}-tab`"
            :key="tab.id"
            role="tab"
            type="button"
            :aria-selected="activeTab === tab.id"
            :aria-controls="`results-${tab.id}-panel`"
            :tabindex="activeTab === tab.id ? 0 : -1"
            :class="{ active: activeTab === tab.id }"
            @click="activeTab = tab.id"
          >
            {{ tab.label
            }}<span v-if="tab.id === 'errors'" class="mono-num"
              >({{ errorCount }})</span
            >
          </button>
        </div>
        <div
          v-if="run"
          class="dataset-meta mono-num"
          :title="`${run.manifest.split === 'test' ? '测试集' : '开发集'} ${run.evaluation.sample_count} 份合约 · 当前评价 ${countKnown} 组/方法 · ${date(run.manifest.frozen_at)}`"
        >
          {{ run.manifest.split === 'test' ? '测试集' : '开发集' }}
          {{ run.evaluation.sample_count }} 份 · {{ countKnown }} 组/方法 ·
          {{ new Date(run.manifest.frozen_at).toLocaleDateString('zh-CN') }}
        </div>
      </div>
      <div v-if="loading" class="analysis-waiting">
        <NSpin :size="22" /><span class="mono-num">LOADING FROZEN RUN</span>
        <p>正在读取冻结实验评估数据…</p>
      </div>
      <template v-else-if="run">
        <div
          v-if="activeTab === 'metrics'"
          id="results-metrics-panel"
          class="metrics-pane"
          role="tabpanel"
          aria-labelledby="results-metrics-tab"
        >
          <div
            class="kpi-grid"
            :style="{
              gridTemplateColumns: `repeat(${methods.length || 1}, minmax(0, 1fr))`,
            }"
          >
            <article
              v-for="m in methods"
              :key="m"
              class="kpi-card"
              :class="{
                dimmed: focusedMethod && focusedMethod !== m,
                focused: focusedMethod === m,
              }"
              tabindex="0"
              :aria-label="`${methodName[m]} 指标`"
              @mouseenter="focusedMethod = m"
              @mouseleave="focusedMethod = null"
              @focus="focusedMethod = m"
              @blur="focusedMethod = null"
            >
              <div class="kpi-top">
                <i class="method-dot" :style="{ background: colors[m] }" /><span
                  class="kpi-method"
                  :class="`method-${m}`"
                  >{{ methodName[m] }}</span
                >
                <span class="sb-micro">F1</span>
              </div>
              <div class="kpi-main mono-num">
                {{ animatedPercent(m, 'f1') }}
              </div>
              <div class="kpi-sub mono-num">
                <div>
                  <span>Precision</span>
                  <strong>{{ animatedPercent(m, 'precision') }}</strong>
                </div>
                <div>
                  <span>Recall</span>
                  <strong>{{ animatedPercent(m, 'recall') }}</strong>
                </div>
                <div>
                  <span>Coverage</span>
                  <strong>
                    {{
                      run.evaluation.resources.find((r) => r.method === m)
                        ?.success
                    }}/{{
                      run.evaluation.resources.find((r) => r.method === m)
                        ?.expected
                    }}
                  </strong>
                </div>
              </div>
              <div class="kpi-foot mono-num">
                <span
                  ><CheckCircle2 :size="12" /> TP
                  {{ metric(m)?.TP ?? '—' }}</span
                >
                <span
                  >FP {{ metric(m)?.FP ?? '—' }} · FN
                  {{ metric(m)?.FN ?? '—' }}</span
                >
              </div>
            </article>
          </div>

          <div class="charts-grid">
            <section class="sb-panel">
              <div class="sb-panel-head">
                <div>
                  <div class="sb-panel-title">
                    <ChartNoAxesCombined :size="16" />
                    <span>四方法 Precision / Recall / F1 对比</span>
                  </div>
                  <p class="sb-panel-sub">
                    {{ category === 'all' ? '总体指标' : categories[category] }}
                    · 0–100%
                  </p>
                </div>
                <button
                  type="button"
                  class="sb-btn sm"
                  @click="
                    overallChartRef?.exportPng(
                      `${run.id}-overall-${category}.png`,
                    )
                  "
                >
                  <ImageDown :size="13" />
                  <span>导出 PNG</span>
                </button>
              </div>
              <ResultChart
                ref="overallChartRef"
                :metrics="
                  metrics
                    .filter((r) => r.category === category)
                    .map((r) => ({ ...r, category: 'all' }))
                "
                kind="overall"
              />
            </section>

            <section class="sb-panel">
              <div class="sb-panel-head">
                <div>
                  <div class="sb-panel-title">
                    <Grid2x2 :size="16" />
                    <span>混淆矩阵热力图与误差率</span>
                  </div>
                  <p class="sb-panel-sub">TP / FP / TN / FN 分布</p>
                </div>
                <button
                  type="button"
                  class="sb-btn sm"
                  @click="
                    heatmapRef?.exportPng(`${run.id}-heatmap-${category}.png`)
                  "
                >
                  <ImageDown :size="13" />
                  <span>导出 PNG</span>
                </button>
              </div>
              <ConfusionHeatmap
                ref="heatmapRef"
                :metrics="current"
                :methods="methods"
                :focused-method="focusedMethod"
              />
              <div class="sb-table-wrap rate-wrap">
                <table class="sb-table compact-table">
                  <thead>
                    <tr>
                      <th>方法</th>
                      <th>误报率 FPR</th>
                      <th>漏报率 FNR</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="m in methods" :key="m">
                      <td :class="`method-${m}`">{{ methodName[m] }}</td>
                      <td class="mono-num">
                        {{ percent(metric(m)?.false_positive_rate) }}
                      </td>
                      <td class="mono-num">
                        {{ percent(metric(m)?.false_negative_rate) }}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>

            <section class="sb-panel">
              <div class="sb-panel-head">
                <div>
                  <div class="sb-panel-title">
                    <FlaskConical :size="16" />
                    <span>按漏洞类别 F1-score 对比</span>
                  </div>
                  <p class="sb-panel-sub">重入 / 访问控制 / 未检查外部调用</p>
                </div>
                <button
                  type="button"
                  class="sb-btn sm"
                  @click="
                    categoryChartRef?.exportPng(`${run.id}-category-f1.png`)
                  "
                >
                  <ImageDown :size="13" />
                  <span>导出 PNG</span>
                </button>
              </div>
              <ResultChart
                ref="categoryChartRef"
                :metrics="metrics"
                kind="category"
              />
              <div class="sb-table-wrap">
                <table class="sb-table compact-table">
                  <thead>
                    <tr>
                      <th>类别</th>
                      <th v-for="m in methods" :key="m">{{ methodName[m] }}</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="(label, c) in categories" :key="c">
                      <td>{{ label }}</td>
                      <td v-for="m in methods" :key="m" class="mono-num">
                        {{
                          percent(
                            metrics.find(
                              (r) => r.method === m && r.category === c,
                            )?.f1,
                          )
                        }}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>

            <section class="sb-panel">
              <div class="sb-panel-head">
                <div>
                  <div class="sb-panel-title">
                    <Clock3 :size="16" />
                    <span>耗时、Token 与估算费用</span>
                  </div>
                  <p class="sb-panel-sub">整轮真实运行资源统计</p>
                </div>
                <span class="sb-tag mono-num">REAL TELEMETRY</span>
              </div>
              <div class="sb-panel-body resource-list">
                <div
                  v-for="r in run.evaluation.resources"
                  :key="r.method"
                  class="res-row"
                  :class="{ focused: focusedMethod === r.method }"
                >
                  <div class="res-top">
                    <span class="kpi-method" :class="`method-${r.method}`">{{
                      methodName[r.method]
                    }}</span>
                    <strong class="mono-num"
                      >{{ r.total_seconds.toFixed(2) }} s</strong
                    >
                  </div>
                  <div class="res-track">
                    <i
                      :style="{
                        width: `${(r.total_seconds / Math.max(0.01, ...run.evaluation.resources.map((v) => v.total_seconds))) * 100 * resourceProgress}%`,
                        background: colors[r.method],
                      }"
                    />
                  </div>
                  <div class="res-meta mono-num">
                    <span
                      >均耗时 {{ r.mean_seconds?.toFixed(2) ?? '—' }}s · 成功率
                      {{
                        percent(r.expected ? r.success / r.expected : null)
                      }}</span
                    >
                    <span v-if="r.api_attempts"
                      >{{ r.api_attempts }} 次 API</span
                    >
                    <span v-else>API $0</span>
                  </div>
                  <div v-if="r.api_attempts" class="res-cost mono-num">
                    <span
                      >估算 ${{ r.known_cost_lower_usd.toFixed(6) }}–${{
                        r.known_cost_upper_usd.toFixed(6)
                      }}</span
                    >
                    <small
                      >{{ r.prompt_tokens.toLocaleString() }} in /
                      {{ r.completion_tokens.toLocaleString() }} out
                      tokens</small
                    >
                  </div>
                  <p
                    v-if="r.unknown_cost_attempts"
                    class="res-unknown mono-num"
                  >
                    {{ r.unknown_cost_attempts }} 次调用费用未知
                  </p>
                </div>
              </div>
            </section>
          </div>
        </div>
        <div
          v-else-if="activeTab === 'errors'"
          id="results-errors-panel"
          class="errors-pane"
          role="tabpanel"
          aria-labelledby="results-errors-tab"
        >
          <div class="errors-filters">
            <NSelect
              v-model:value="methodFilter"
              size="small"
              aria-label="筛选检测方法"
              :options="[
                { label: '全部方法', value: 'all' },
                ...methods.map((m) => ({ label: methodName[m], value: m })),
              ]"
            /><NSelect
              v-model:value="caseType"
              size="small"
              aria-label="筛选评价结果"
              :options="errorTypeOptions"
            /><span class="mono-num"
              >{{ errorCount }} 条{{
                caseType === 'predictions' ? '预测' : '误差记录'
              }}</span
            >
          </div>
          <template v-if="caseType === 'predictions'">
            <div
              v-if="filteredPredictions.length"
              class="sb-table-wrap error-table-scroll"
            >
              <table class="sb-table">
                <thead>
                  <tr>
                    <th>样本</th>
                    <th>漏洞类别</th>
                    <th>方法</th>
                    <th>真实标签</th>
                    <th>模型预测</th>
                    <th>结果</th>
                    <th>告警数</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(p, idx) in filteredPredictions" :key="idx">
                    <td class="mono-num">{{ p.sample_id }}</td>
                    <td>{{ categories[p.category] || p.category }}</td>
                    <td :class="`method-${p.method}`">
                      {{ methodName[p.method] }}
                    </td>
                    <td class="mono-num">{{ p.label || 'unknown' }}</td>
                    <td class="mono-num">
                      {{ p.predicted ? 'positive' : 'negative' }}
                    </td>
                    <td>
                      <span
                        class="risk-pill mono-num"
                        :class="
                          p.outcome === 'FN' || p.outcome === 'FP'
                            ? 'medium'
                            : p.outcome === 'TP'
                              ? 'low'
                              : 'informational'
                        "
                      >
                        {{ p.outcome || p.exclusion || '—' }}
                      </span>
                    </td>
                    <td class="mono-num">{{ p.finding_count }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <NEmpty v-else description="当前筛选无预测记录" class="sb-empty" />
          </template>

          <template v-else>
            <div v-if="cases.length" class="sb-table-wrap error-table-scroll">
              <table class="sb-table">
                <thead>
                  <tr>
                    <th>样本</th>
                    <th>漏洞类别</th>
                    <th>检测方法</th>
                    <th>评价结果</th>
                    <th>标签依据</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(c, i) in cases" :key="i">
                    <td class="mono-num">{{ c.sample_id }}</td>
                    <td>{{ categories[c.category] }}</td>
                    <td :class="`method-${c.method}`">
                      {{ methodName[c.method] }}
                    </td>
                    <td>
                      <span
                        class="risk-pill"
                        :class="
                          c.outcome === 'FN' || c.outcome === 'FP'
                            ? 'medium'
                            : 'informational'
                        "
                      >
                        {{
                          c.outcome === 'FN'
                            ? '漏报 FN'
                            : c.outcome === 'FP'
                              ? '误报 FP'
                              : '未知 · 不计分'
                        }}
                      </span>
                    </td>
                    <td class="truncate-cell" :title="c.label_rationale">
                      {{ c.label_rationale }}
                    </td>
                    <td>
                      <button
                        type="button"
                        class="sb-link evidence-link"
                        @click="inspect(c)"
                      >
                        查看证据 <ExternalLink :size="12" />
                      </button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <NEmpty
              v-else
              description="当前筛选没有案例记录"
              class="sb-empty"
            />
          </template>
        </div>
        <div
          v-else
          id="results-review-panel"
          class="review-pane"
          role="tabpanel"
          aria-labelledby="results-review-tab"
        >
          <div class="review-toolbar">
            <NSelect
              :value="reviewId"
              :options="
                run.manifest.samples.map((s) => ({
                  value: s.id,
                  label: `${s.id} · ${s.name}`,
                }))
              "
              :disabled="!methods.includes('collaborative')"
              filterable
              aria-label="选择协同复核测试合约"
              placeholder="选择测试合约查看保存的复核明细"
              @update:value="loadReview"
            /><a
              :href="`/api/results/${encodeURIComponent(run.id)}/download/analysis.md`"
              class="analysis-link"
              >下载实验分析 analysis.md ↗</a
            >
          </div>
          <div class="review-content">
            <NSpin v-if="reviewLoading" :size="20" /><NAlert
              v-if="reviewError"
              type="error"
              :bordered="false"
              >{{ reviewError }}</NAlert
            ><ReviewDetails
              v-if="sampleReview"
              :result="sampleReview"
              show-final
            />
            <div
              v-else-if="!reviewLoading && !reviewError"
              class="review-empty"
            >
              <span class="mono-num">SAVED REVIEW EVIDENCE</span>
              <p>
                {{
                  methods.includes('collaborative')
                    ? '选择测试合约，查看 Slither + LLM 已保存的复核明细与证据链。'
                    : '本实验版本未包含协同引擎，请切换 Extension 查看保存的协同复核。'
                }}
              </p>
            </div>
          </div>
        </div>
      </template>
      <div v-else class="analysis-waiting">
        <span class="mono-num">{{
          error ? 'REPORT UNAVAILABLE' : 'NO EXPERIMENT REPORT'
        }}</span>
        <p>
          {{
            error ? '请在左侧重试查询。' : '尚无实验报告，请先完成实验运行。'
          }}
        </p>
      </div>
    </section>
    <NDrawer
      v-model:show="drawer"
      width="min(580px, 100vw)"
      placement="right"
      :auto-focus="true"
    >
      <NDrawerContent
        :title="`${selected?.sample_id || ''} · 检测证据`"
        closable
      >
        <template v-if="selected">
          <div class="drawer-meta mono-num">
            {{ methodName[selected.method] }} /
            {{ categories[selected.category] }}
          </div>
          <h3 class="drawer-h3">真实标签依据</h3>
          <p class="drawer-p">{{ selected.label_rationale }}</p>
          <div class="drawer-links">
            <a
              v-for="(link, i) in selected.label_evidence.filter((x) =>
                /^https?:\/\//.test(x),
              )"
              :key="link"
              :href="link"
              target="_blank"
              rel="noopener noreferrer"
              class="sb-link"
            >
              来源 {{ i + 1 }} <ExternalLink :size="12" />
            </a>
          </div>
          <NAlert v-if="!selected.outcome" type="info" class="sb-alert">
            此类别标签未知，不作为误报或真阳性计分。
          </NAlert>
          <h3 class="drawer-h3">方法发现</h3>
          <p v-if="!selected.findings.length" class="drawer-p">
            该方法未报告此类问题，按当前已知阳性标签计为漏报。
          </p>
          <p v-for="f in selected.findings" :key="f.rule_id" class="drawer-p">
            {{ f.description }}
          </p>
          <NAlert v-if="caseSourceError" type="error" class="sb-alert">{{
            caseSourceError
          }}</NAlert>
          <CodeViewer
            v-if="caseSource"
            :source="caseSource"
            :file-name="`${selected.sample_id}.sol`"
            :start="position"
            :end="position"
            compact
          />
        </template>
      </NDrawerContent>
    </NDrawer>
  </div>
</template>

<style scoped>
.results-workbench {
  display: grid;
  grid-template-columns: 260px minmax(0, 1fr);
  height: calc(100dvh - 52px);
  overflow: hidden;
  min-height: 0;
  --analysis-selected: rgba(255, 255, 255, 0.06);
  --sem-emerald: #87b6a0;
  --sem-emerald-soft: rgba(135, 182, 160, 0.12);
  --sem-sky: #d49a5a;
  --sem-sky-soft: rgba(212, 154, 90, 0.12);
  --sem-amber: #d49a5a;
  --sem-amber-soft: rgba(212, 154, 90, 0.12);
}
.results-workbench.collapsed {
  grid-template-columns: 48px minmax(0, 1fr);
}
:global([data-theme='light']) .results-workbench {
  --analysis-selected: rgba(28, 14, 12, 0.06);
  --sem-emerald: #41785b;
  --sem-sky: #a46e36;
  --sem-amber: #a46e36;
}
.results-sidebar {
  background: var(--bg-panel-solid);
  border-right: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
}
.sidebar-head {
  height: 40px;
  flex: 0 0 40px;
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
  font-size: 8px;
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
.control-section {
  padding: 20px 16px 0;
}
.section-label {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  font-size: 11px;
  color: var(--text-secondary);
  margin-bottom: 12px;
}
.section-label > span {
  font-size: 8px;
  color: var(--text-muted);
}
.run-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.run-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  min-height: 36px;
  padding: 8px 10px;
  border: 0;
  border-left: 2px solid transparent;
  border-radius: 0 6px 6px 0;
  background: transparent;
  color: var(--text-secondary);
  text-align: left;
  font-size: 12px;
}
.run-row.active {
  border-left-color: var(--brand);
  background: var(--analysis-selected);
  color: var(--text-primary);
}
.run-row:hover {
  background: var(--bg-hover);
}
.category-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px;
}
.category-grid button {
  padding: 8px 4px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text-muted);
  font-size: 10px;
}
.category-grid button.active {
  color: var(--text-primary);
  background: var(--bg-selected);
}
.scope-switch {
  display: flex;
  width: 100%;
  background: var(--bg-code);
  padding: 3px;
}
.scope-switch button {
  flex: 1;
  padding: 6px 4px;
  font-size: 11px;
}
.scope-hint {
  margin-top: 10px;
  color: var(--text-muted);
  font-size: 10px;
  line-height: 1.8;
}
.failure-notice {
  margin: 22px 16px 0;
  padding: 10px;
  border-radius: 6px;
  background: rgba(180, 137, 84, 0.055);
  color: #bfa17a;
  font-size: 10px;
  line-height: 1.8;
}
.failure-notice summary {
  display: flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
}
.notice-dot {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: currentColor;
}
.failure-notice p {
  margin-top: 10px;
}
.failure-notice dl {
  margin: 12px 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.failure-notice dt {
  color: var(--text-secondary);
}
.failure-notice dd {
  margin: 0;
  color: var(--text-muted);
  font-size: 9px;
}
.failure-notice a {
  text-decoration: underline;
  text-underline-offset: 3px;
}
.sidebar-alert {
  margin: 16px;
  font-size: 11px;
  overflow-wrap: anywhere;
}
.text-button {
  border: 0;
  background: transparent;
  font-size: 11px;
  padding: 8px 0 0;
  text-decoration: underline;
}
.sidebar-bottom {
  margin-top: auto;
  padding: 24px 16px 20px;
}
.download-actions {
  display: grid;
  grid-template-columns: 1fr;
  gap: 8px;
}
.download-actions a {
  width: 100%;
  font-size: 11px;
  height: 34px;
  border-color: var(--border-subtle);
}
.download-actions a.primary {
  background: #e85a2a;
  color: #fff;
  border: 0;
}
.methodology {
  margin-top: 16px;
  font-size: 10px;
  color: var(--text-muted);
  line-height: 1.8;
}
.methodology summary {
  cursor: pointer;
}
.methodology p {
  margin-top: 10px;
}
.methodology pre {
  margin: 12px 0 0;
  padding: 8px;
  border-radius: 6px;
  background: var(--bg-code);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-size: 9px;
}
.analysis-stage {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  background: var(--bg-canvas);
}
.view-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  height: 44px;
  flex: 0 0 44px;
  background: var(--bg-panel-solid);
  border-bottom: 1px solid var(--border-subtle);
  padding: 0 16px;
}
.view-tabs {
  display: flex;
  align-items: stretch;
  gap: 22px;
  height: 100%;
  flex-shrink: 0;
}
.view-tabs button {
  border: 0;
  position: relative;
  border-radius: 0;
  background: transparent;
  color: var(--text-muted);
  padding: 0 1px;
  font-size: 11px;
  white-space: nowrap;
}
.view-tabs button.active {
  color: var(--text-primary);
}
.view-tabs button.active::after {
  content: '';
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  height: 2px;
  background: var(--brand);
}
.view-tabs span {
  margin-left: 4px;
  font-size: 9px;
}
.dataset-meta {
  font-size: 9px;
  color: var(--text-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
}
.analysis-waiting {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 16px;
  justify-content: center;
  align-items: center;
  padding: 24px;
  color: var(--text-muted);
  text-align: center;
}
.analysis-waiting span {
  font-size: 10px;
  letter-spacing: 0.1em;
}
.analysis-waiting p {
  font-size: 11px;
}
.metrics-pane {
  flex: 1;
  min-height: 0;
  overflow: auto;
}
.kpi-grid {
  display: grid;
  border-bottom: 1px solid var(--border-subtle);
}
.kpi-card {
  min-width: 0;
  padding: 20px;
}
.kpi-card + .kpi-card {
  border-left: 1px solid var(--border-subtle);
}
.kpi-top {
  display: flex;
  align-items: center;
  gap: 7px;
}
.method-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  flex-shrink: 0;
}
.kpi-method {
  font-size: 11px;
  font-weight: 500;
}
.kpi-top .sb-micro {
  margin-left: auto;
  font-size: 9px;
}
.kpi-main {
  margin: 12px 0;
  font-size: 28px;
  letter-spacing: -0.03em;
  color: var(--text-primary);
}
.kpi-sub {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
}
.kpi-sub span {
  display: block;
  font-size: 8px;
  color: var(--text-muted);
  margin-bottom: 5px;
}
.kpi-sub strong {
  font-size: 10px;
  font-weight: 400;
}
.kpi-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 12px;
  color: var(--text-muted);
  font-size: 9px;
}
.kpi-foot > span:first-child {
  display: flex;
  align-items: center;
  gap: 4px;
}
.kpi-foot svg {
  display: none;
}
.charts-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.charts-grid > .sb-panel {
  border: 0;
  border-radius: 0;
  background: transparent;
  backdrop-filter: none;
  box-shadow: none;
}
.charts-grid > section:nth-child(odd) {
  border-right: 1px solid var(--border-subtle);
}
.charts-grid > section:nth-child(n + 3) {
  border-top: 1px solid var(--border-subtle);
}
.charts-grid .sb-panel-head {
  background: transparent;
  padding: 12px 16px;
  min-height: 52px;
  border: 0;
  gap: 8px;
}
.charts-grid .sb-panel-title {
  font-size: 11px;
  font-weight: 500;
  gap: 6px;
}
.charts-grid .sb-panel-title svg {
  display: none;
}
.charts-grid .sb-panel-sub {
  font-size: 9px;
  margin-top: 5px;
}
.charts-grid .sb-btn {
  border: 0;
  border-radius: 6px;
  background: transparent;
  font-size: 9px;
  height: 26px;
  padding: 0 4px;
  flex-shrink: 0;
}
.charts-grid .sb-btn svg {
  width: 11px;
}
.charts-grid .sb-tag {
  font-size: 8px;
  background: transparent;
  padding: 0;
}
.compact-table th,
.compact-table td {
  padding: 6px 14px;
  font-size: 10px;
}
.compact-table th {
  background: transparent;
  font-weight: 400;
}
.compact-table tr:last-child td {
  border-bottom: 0;
}
.rate-wrap {
  border-top: 1px solid var(--border-subtle);
}
.resource-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 8px 16px 16px;
}
.res-row {
  display: flex;
  flex-direction: column;
  gap: 7px;
}
.res-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.res-top strong {
  font-size: 12px;
  font-weight: 400;
}
.res-track {
  height: 4px;
  border-radius: 3px;
  background: var(--bg-elevated);
  overflow: hidden;
}
.res-track i {
  display: block;
  height: 100%;
  min-width: 0;
  border-radius: 3px;
}
.res-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  color: var(--text-muted);
  font-size: 9px;
}
.res-cost {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 5px;
  padding: 7px 8px;
  background: var(--bg-elevated);
  border-radius: 4px;
  font-size: 9px;
  color: var(--text-secondary);
}
.res-cost small {
  color: var(--text-muted);
  font-size: 9px;
}
.res-unknown {
  color: var(--text-muted);
  font-size: 9px;
}
.method-rules {
  color: #78716c;
}
.method-slither {
  color: #5b8a72;
}
.method-llm {
  color: #d49a5a;
}
.method-collaborative {
  color: #e85a2a;
}
.errors-pane {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.errors-filters {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border-subtle);
  background: var(--bg-panel-solid);
  flex-shrink: 0;
}
.errors-filters > :deep(.n-select) {
  width: 180px;
}
.errors-filters > span {
  margin-left: auto;
  font-size: 9px;
  color: var(--text-muted);
}
.error-table-scroll {
  flex: 1;
  min-height: 0;
  overflow: auto;
}
.error-table-scroll table {
  min-width: 640px;
}
.error-table-scroll thead th {
  position: sticky;
  top: 0;
  z-index: 2;
  background: var(--bg-panel-solid);
}
.error-table-scroll td {
  font-size: 11px;
  padding: 12px 16px;
}
.error-table-scroll th {
  font-size: 10px;
  font-weight: 400;
}
.error-table-scroll .risk-pill {
  border: 0;
  border-radius: 4px;
  font-family: var(--font-mono);
  font-size: 9px;
}
.truncate-cell {
  max-width: 300px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.evidence-link {
  color: var(--text-secondary);
  font-size: 10px;
  white-space: nowrap;
}
.review-pane {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.review-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border-subtle);
  background: var(--bg-panel-solid);
  flex-shrink: 0;
}
.review-toolbar :deep(.n-select) {
  flex: 1;
  max-width: 560px;
  min-width: 0;
}
.analysis-link {
  font-size: 10px;
  color: var(--text-muted);
  white-space: nowrap;
}
.review-content {
  flex: 1;
  overflow: auto;
  min-height: 0;
  padding: 20px;
}
.review-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-height: 300px;
  padding: 24px;
  text-align: center;
  color: var(--text-muted);
  gap: 16px;
}
.review-empty span {
  font-size: 10px;
  letter-spacing: 0.1em;
}
.review-empty p {
  font-size: 11px;
  line-height: 1.8;
  max-width: 420px;
}
.review-content :deep(.rv-panel) {
  margin: 0;
  border: 0;
  border-radius: 0;
  background: transparent;
  box-shadow: none;
  backdrop-filter: none;
}
.review-content :deep(.sb-panel-head) {
  padding: 0 0 16px;
  background: transparent;
}
.review-content :deep(.sb-panel-body) {
  padding: 16px 0;
}
.review-content :deep(.rv-stat-pill) {
  border: 0;
  border-radius: 0;
  border-right: 1px solid var(--border-subtle);
  background: transparent;
  padding: 8px 12px;
}
.review-content :deep(.rv-card),
.review-content :deep(.rv-details) {
  background: transparent;
  border: 0;
  border-bottom: 1px solid var(--border-subtle);
  border-radius: 0;
  padding: 12px 0;
}
.review-content :deep(.rv-badge) {
  border: 0;
}
.drawer-meta {
  font-size: 11px;
  color: var(--text-muted);
  margin-bottom: 10px;
}
.drawer-h3 {
  font-size: 14px;
  margin: 14px 0 6px;
}
.drawer-p {
  font-size: 12px;
  line-height: 1.7;
  color: var(--text-secondary);
  margin-bottom: 8px;
}
.drawer-links {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}
@media (min-width: 901px) and (max-width: 1200px) {
  .view-bar {
    gap: 10px;
    padding: 0 12px;
  }
  .view-tabs {
    gap: 14px;
  }
  .view-tabs button {
    font-size: 10px;
  }
  .dataset-meta {
    font-size: 8px;
  }
  .kpi-card {
    padding: 16px 12px;
  }
  .kpi-main {
    font-size: 24px;
  }
  .kpi-sub {
    gap: 4px;
  }
  .kpi-sub span {
    font-size: 7px;
  }
  .kpi-sub strong {
    font-size: 9px;
  }
  .charts-grid .sb-panel-title {
    font-size: 10px;
  }
  .charts-grid .sb-panel-head {
    padding: 12px;
  }
  .res-meta {
    flex-wrap: wrap;
  }
  .review-toolbar {
    gap: 12px;
  }
}
@media (max-width: 900px) {
  .results-workbench,
  .results-workbench.collapsed {
    grid-template-columns: 1fr;
    height: auto;
    min-height: calc(100dvh - 52px);
    overflow: visible;
  }
  .sidebar-scroll {
    display: grid;
    grid-template-columns: 1fr 1fr;
    overflow: visible;
  }
  .sidebar-bottom {
    padding: 20px 16px;
    grid-column: 1 / -1;
  }
  .download-actions {
    grid-template-columns: 1fr 1fr;
  }
  .failure-notice {
    margin: 20px 16px;
  }
  .control-section {
    padding-bottom: 16px;
  }
  .view-bar {
    height: auto;
    min-height: 44px;
    flex-wrap: wrap;
    padding: 0 12px;
    gap: 0;
    position: sticky;
    top: 52px;
    z-index: 5;
  }
  .view-tabs {
    height: 44px;
    max-width: 100%;
    gap: 18px;
    overflow-x: auto;
  }
  .dataset-meta {
    padding-bottom: 10px;
    width: 100%;
  }
  .metrics-pane {
    overflow: visible;
  }
  .kpi-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
  }
  .kpi-card:nth-child(3) {
    border-left: 0;
  }
  .kpi-card:nth-child(n + 3) {
    border-top: 1px solid var(--border-subtle);
  }
  .charts-grid {
    grid-template-columns: 1fr;
  }
  .charts-grid > section:nth-child(odd) {
    border-right: 0;
  }
  .charts-grid > section + section {
    border-top: 1px solid var(--border-subtle);
  }
  .errors-pane,
  .review-pane {
    min-height: 65dvh;
  }
  .error-table-scroll {
    max-height: 65dvh;
    flex: none;
  }
  .errors-filters {
    flex-wrap: wrap;
  }
  .errors-filters > :deep(.n-select) {
    flex: 1;
    min-width: 120px;
  }
  .review-toolbar {
    flex-wrap: wrap;
    gap: 12px;
  }
  .review-toolbar :deep(.n-select) {
    flex-basis: 100%;
    max-width: none;
  }
  .review-content {
    max-height: 75dvh;
  }
  .review-content :deep(.rv-stats-strip) {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 480px) {
  .sidebar-scroll {
    display: flex;
  }
  .download-actions {
    grid-template-columns: 1fr;
  }
  .view-tabs {
    gap: 14px;
  }
  .view-tabs button {
    font-size: 10px;
  }
  .kpi-card {
    padding: 16px;
  }
  .kpi-main {
    font-size: 25px;
  }
  .errors-filters > span {
    flex-basis: 100%;
    margin-left: 0;
  }
}

.kpi-card {
  transition:
    opacity 200ms var(--motion-ease),
    background-color 200ms var(--motion-ease);
}
.kpi-card.dimmed {
  opacity: 0.55;
}
.kpi-card.focused {
  background: var(--bg-elevated);
}
.res-row {
  position: relative;
}
.res-row::before {
  content: '';
  position: absolute;
  left: -16px;
  top: 0;
  bottom: 0;
  width: 2px;
  background: var(--brand);
  opacity: 0;
  transition: opacity 200ms var(--motion-ease);
}
.res-row.focused::before {
  opacity: 1;
}
</style>
