<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NSelect, NButton, NAlert, NSpin, NDrawer, NDrawerContent, NEmpty } from 'naive-ui'
import {
  Download,
  ChartNoAxesCombined,
  FlaskConical,
  Database,
  Clock3,
  Info,
  ExternalLink,
  CheckCircle2,
  ImageDown,
  Grid2x2,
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
const methodFilter = ref<'all' | Method>('all')
const caseType = ref<'all' | 'FP' | 'FN' | 'unknown' | 'predictions'>('all')
const selected = ref<ErrorCase | null>(null)
const drawer = ref(false)
const caseSource = ref('')
const caseSourceError = ref('')

const overallChartRef = ref<InstanceType<typeof ResultChart>>()
const categoryChartRef = ref<InstanceType<typeof ResultChart>>()
const heatmapRef = ref<InstanceType<typeof ConfusionHeatmap>>()

const methods = computed(() => run.value?.evaluation.resources.map((r) => r.method) || [])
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

const metrics = computed(() => run.value?.evaluation.metrics.filter((r) => r.view === view.value) || [])
const current = computed(() => metrics.value.filter((r) => r.category === category.value))

const cases = computed(
  () =>
    run.value?.evaluation.error_cases.filter(
      (c) =>
        (category.value === 'all' || c.category === category.value) &&
        (methodFilter.value === 'all' || c.method === methodFilter.value) &&
        (caseType.value === 'all' ||
          (caseType.value === 'unknown' ? !c.outcome : c.outcome === caseType.value)),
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
  router.replace({ path: '/experiments', query: { run: runId.value, category: cat } })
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
    view.value = data.evaluation.metrics.some((r) => r.view === 'common' && r.evaluated > 0)
      ? 'common'
      : 'available'
    router.replace({ path: '/experiments', query: { run: id, category: category.value } })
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
  () => selected.value?.findings[0]?.start_line || selected.value?.label_locations[0]?.start_line || 0,
)
const incomplete = computed(() => run.value?.evaluation.resources.some((r) => r.error || r.missing))
const countKnown = computed(() => {
  const counts = current.value.map((row) => row.evaluated)
  if (new Set(counts).size <= 1) return String(counts[0] ?? 0)
  return current.value.map((row) => `${methodName[row.method]} ${row.evaluated}`).join(' / ')
})

onMounted(async () => {
  category.value = Object.keys(categories).includes(String(route.query.category))
    ? String(route.query.category)
    : 'all'
  try {
    runs.value = await api('/api/results')
    if (runs.value.length) {
      runId.value = runs.value.some((r) => r.id === route.query.run)
        ? String(route.query.run)
        : runs.value[0]!.id
      await load(runId.value)
    }
  } catch (e) {
    error.value = (e as Error).message
  }
})
</script>

<template>
  <div class="ws-page results-page">
    <div class="ws-header">
      <div>
        <div class="ws-eyebrow"><span class="ws-eyebrow-dot" /> ENGINE BENCHMARKS &amp; METRICS</div>
        <h1 class="ws-title">引擎评测中心<span class="ws-title-accent">.</span></h1>
        <p class="ws-subtitle">基于冻结公开数据集的真实运行记录，对比四类检测引擎的精度、覆盖率、耗时与 Token 成本。</p>
      </div>
      <div v-if="run" class="ws-header-actions">
        <a :href="`/api/results/${run.id}/download/metrics.csv`" class="sb-btn sm">
          <Download :size="14" />
          <span>导出 CSV</span>
        </a>
        <a :href="`/api/results/${run.id}/download/evaluation.json`" class="sb-btn primary sm">
          <Download :size="14" />
          <span>完整 JSON 报告</span>
        </a>
      </div>
    </div>

    <NAlert v-if="error" type="error" class="sb-alert" :bordered="false">
      <div class="err-row">
        <span>{{ error }}</span>
        <NButton size="small" @click="runId ? load(runId) : null">重试查询</NButton>
      </div>
    </NAlert>

    <!-- 顶部 Segmented 切换控制条 -->
    <section class="sb-panel toolbar-panel">
      <div class="toolbar-item">
        <span class="toolbar-label">实验版本</span>
        <div v-if="runs.length <= 4 && runs.length > 0" class="sb-segmented">
          <button
            v-for="r in runs"
            :key="r.id"
            type="button"
            :class="{ active: runId === r.id }"
            @click="load(r.id)"
          >
            {{ runShortLabel(r.id) }}
          </button>
        </div>
        <NSelect
          v-else
          v-model:value="runId"
          size="small"
          class="run-select"
          :options="runs.map((r) => ({ label: r.id, value: r.id }))"
          placeholder="暂无实验"
          @update:value="load"
        />
      </div>

      <div class="toolbar-item">
        <span class="toolbar-label">漏洞类别</span>
        <div class="sb-segmented">
          <button type="button" :class="{ active: category === 'all' }" @click="selectCategory('all')">
            全部
          </button>
          <button
            v-for="(lbl, key) in categories"
            :key="key"
            type="button"
            :class="{ active: category === key }"
            @click="selectCategory(key)"
          >
            {{ lbl }}
          </button>
        </div>
      </div>

      <div class="toolbar-item toolbar-right">
        <span class="toolbar-label">统计口径</span>
        <div class="sb-segmented">
          <button type="button" :class="{ active: view === 'common' }" @click="view = 'common'">
            共同成功
          </button>
          <button type="button" :class="{ active: view === 'available' }" @click="view = 'available'">
            各方法可用
          </button>
        </div>
      </div>
    </section>

    <div v-if="loading" class="sb-loading">
      <NSpin />
      <span>正在读取冻结实验评估数据…</span>
    </div>

    <template v-if="run && !loading">
      <NAlert v-if="incomplete" type="warning" class="sb-alert" :bordered="false">
        本轮存在检测失败或缺失：{{
          run.evaluation.resources
            .map(
              (r) =>
                `${methodName[r.method]} ${r.success}/${r.expected} 成功，${r.error} 失败，${r.missing} 缺失`,
            )
            .join('；')
        }}。失败不计作阴性；可切换“各方法可用”口径查看完整指标。
        <a :href="`/api/results/${run.id}/download/detections.json`" class="sb-link">下载逐条检测记录</a>
      </NAlert>

      <!-- 数据集元信息带 -->
      <div class="dataset-strip mono-num">
        <span><Database :size="14" /> {{ run.manifest.split === 'test' ? '测试集' : '开发集' }} <strong>{{ run.evaluation.sample_count }}</strong> 份合约</span>
        <span>当前评价 <strong>{{ countKnown }}</strong> 个已知组合 / 方法</span>
        <span>未知标签不计分</span>
        <span class="strip-date">{{ date(run.manifest.frozen_at) }}</span>
      </div>

      <!-- KPI 指标带 -->
      <div class="kpi-grid" :class="{ four: methods.length === 4 }">
        <article v-for="m in methods" :key="m" class="sb-panel kpi-card" :class="`accent-${m}`">
          <div class="kpi-top">
            <span class="kpi-method" :class="`method-${m}`">{{ methodName[m] }}</span>
            <span class="sb-micro">{{ categories[category] || 'OVERALL' }} · F1</span>
          </div>
          <div class="kpi-main mono-num">{{ percent(metric(m)?.f1) }}</div>
          <div class="kpi-sub mono-num">
            <div>
              <span>Precision</span>
              <strong>{{ percent(metric(m)?.precision) }}</strong>
            </div>
            <div>
              <span>Recall</span>
              <strong>{{ percent(metric(m)?.recall) }}</strong>
            </div>
            <div>
              <span>Coverage</span>
              <strong>
                {{ run.evaluation.resources.find((r) => r.method === m)?.success }}/{{
                  run.evaluation.resources.find((r) => r.method === m)?.expected
                }}
              </strong>
            </div>
          </div>
          <div class="kpi-foot mono-num">
            <span><CheckCircle2 :size="12" /> TP {{ metric(m)?.TP ?? '—' }}</span>
            <span>FP {{ metric(m)?.FP ?? '—' }} · FN {{ metric(m)?.FN ?? '—' }}</span>
          </div>
        </article>
      </div>

      <!-- 图表与混淆矩阵热力图网格 -->
      <div class="charts-grid">
        <section class="sb-panel">
          <div class="sb-panel-head">
            <div>
              <div class="sb-panel-title">
                <ChartNoAxesCombined :size="16" />
                <span>四方法 Precision / Recall / F1 对比</span>
              </div>
              <p class="sb-panel-sub">{{ category === 'all' ? '总体指标' : categories[category] }} · 0–100%</p>
            </div>
            <button
              type="button"
              class="sb-btn sm"
              @click="overallChartRef?.exportPng(`${run.id}-overall-${category}.png`)"
            >
              <ImageDown :size="13" />
              <span>导出 PNG</span>
            </button>
          </div>
          <ResultChart
            ref="overallChartRef"
            :metrics="metrics.filter((r) => r.category === category).map((r) => ({ ...r, category: 'all' }))"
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
              @click="heatmapRef?.exportPng(`${run.id}-heatmap-${category}.png`)"
            >
              <ImageDown :size="13" />
              <span>导出 PNG</span>
            </button>
          </div>
          <ConfusionHeatmap ref="heatmapRef" :metrics="current" :methods="methods" />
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
                  <td class="mono-num">{{ percent(metric(m)?.false_positive_rate) }}</td>
                  <td class="mono-num">{{ percent(metric(m)?.false_negative_rate) }}</td>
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
              @click="categoryChartRef?.exportPng(`${run.id}-category-f1.png`)"
            >
              <ImageDown :size="13" />
              <span>导出 PNG</span>
            </button>
          </div>
          <ResultChart ref="categoryChartRef" :metrics="metrics" kind="category" />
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
                    {{ percent(metrics.find((r) => r.method === m && r.category === c)?.f1) }}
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
            <div v-for="r in run.evaluation.resources" :key="r.method" class="res-row">
              <div class="res-top">
                <span class="kpi-method" :class="`method-${r.method}`">{{ methodName[r.method] }}</span>
                <strong class="mono-num">{{ r.total_seconds.toFixed(2) }} s</strong>
              </div>
              <div class="res-track">
                <i
                  :style="{
                    width: `${(r.total_seconds / Math.max(0.01, ...run.evaluation.resources.map((v) => v.total_seconds))) * 100}%`,
                    background: colors[r.method],
                  }"
                />
              </div>
              <div class="res-meta mono-num">
                <span>均耗时 {{ r.mean_seconds?.toFixed(2) ?? '—' }}s · 成功率 {{ percent(r.expected ? r.success / r.expected : null) }}</span>
                <span v-if="r.api_attempts">{{ r.api_attempts }} 次 API</span>
                <span v-else>API $0</span>
              </div>
              <div v-if="r.api_attempts" class="res-cost mono-num">
                <span>估算 ${{ r.known_cost_lower_usd.toFixed(6) }}–${{ r.known_cost_upper_usd.toFixed(6) }}</span>
                <small>{{ r.prompt_tokens.toLocaleString() }} in / {{ r.completion_tokens.toLocaleString() }} out tokens</small>
              </div>
            </div>
          </div>
        </section>
      </div>

      <!-- 逐样本协同复核 -->
      <section v-if="methods.includes('collaborative')" class="sb-panel review-section">
        <div class="sb-panel-head">
          <div class="sb-panel-title">
            <FlaskConical :size="16" />
            <span>逐样本协同复核抽样检查</span>
          </div>
          <a :href="`/api/results/${run.id}/download/analysis.md`" class="sb-link">下载实验分析 analysis.md</a>
        </div>
        <div class="sb-panel-body">
          <NSelect
            :value="reviewId"
            :options="run.manifest.samples.map((s) => ({ value: s.id, label: `${s.id} · ${s.name}` }))"
            filterable
            placeholder="选择测试合约，查看已保存的 Slither + LLM 复核明细"
            @update:value="loadReview"
          />
          <NSpin v-if="reviewLoading" size="small" class="review-spin" />
          <NAlert v-if="reviewError" type="error" class="review-spin">{{ reviewError }}</NAlert>
          <ReviewDetails v-if="sampleReview" :result="sampleReview" show-final />
        </div>
      </section>

      <!-- 逐项预测与误差明细表 -->
      <section class="sb-panel">
        <div class="sb-panel-head errors-head">
          <div>
            <div class="sb-panel-title">
              <Database :size="16" />
              <span>逐项预测与误差明细</span>
            </div>
            <p class="sb-panel-sub">按方法与结果过滤误报 FP、漏报 FN、未知标签或全量预测</p>
          </div>

          <div class="errors-filters">
            <div class="sb-segmented">
              <button
                v-for="m in ['all', ...methods]"
                :key="m"
                type="button"
                :class="{ active: methodFilter === m }"
                @click="methodFilter = m as any"
              >
                {{ m === 'all' ? '全部方法' : methodName[m as Method] }}
              </button>
            </div>
            <div class="sb-segmented">
              <button
                v-for="[val, lbl] in [
                  ['all', '全部误差'],
                  ['FP', '误报 FP'],
                  ['FN', '漏报 FN'],
                  ['unknown', '未知标签'],
                  ['predictions', '全部预测'],
                ] as const"
                :key="val"
                type="button"
                :class="{ active: caseType === val }"
                @click="caseType = val"
              >
                {{ lbl }}
              </button>
            </div>
          </div>
        </div>

        <template v-if="caseType === 'predictions'">
          <div v-if="filteredPredictions.length" class="sb-table-wrap">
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
                  <td :class="`method-${p.method}`">{{ methodName[p.method] }}</td>
                  <td class="mono-num">{{ p.label || 'unknown' }}</td>
                  <td class="mono-num">{{ p.predicted ? 'positive' : 'negative' }}</td>
                  <td>
                    <span
                      class="risk-pill mono-num"
                      :class="p.outcome === 'FN' || p.outcome === 'FP' ? 'medium' : p.outcome === 'TP' ? 'low' : 'informational'"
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
          <div v-if="cases.length" class="sb-table-wrap">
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
                  <td :class="`method-${c.method}`">{{ methodName[c.method] }}</td>
                  <td>
                    <span class="risk-pill" :class="c.outcome === 'FN' ? 'medium' : 'informational'">
                      {{ c.outcome === 'FN' ? '漏报 FN' : c.outcome === 'FP' ? '误报 FP' : '未知 · 不计分' }}
                    </span>
                  </td>
                  <td class="truncate-cell" :title="c.label_rationale">{{ c.label_rationale }}</td>
                  <td>
                    <button type="button" class="sb-link" @click="inspect(c)">
                      查看证据 <ExternalLink :size="12" />
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <NEmpty v-else description="当前筛选没有案例记录" class="sb-empty" />
        </template>
      </section>

      <div class="limitations-box">
        <Info :size="15" />
        <div>
          <p v-for="text in run.limitations" :key="text">{{ text }}</p>
          <details>
            <summary>查看运行配置与统计口径</summary>
            <pre class="mono-num">{{
              JSON.stringify(
                { model: run.manifest.llm_configuration, protocol: run.manifest.protocol },
                null,
                2,
              )
            }}</pre>
          </details>
        </div>
      </div>
    </template>

    <NEmpty v-if="!run && !loading && !error" description="尚无实验报告，请先完成实验运行" class="sb-empty" />

    <NDrawer v-model:show="drawer" :width="580" placement="right" :auto-focus="true">
      <NDrawerContent :title="`${selected?.sample_id || ''} · 检测证据`" closable>
        <template v-if="selected">
          <div class="drawer-meta mono-num">
            {{ methodName[selected.method] }} / {{ categories[selected.category] }}
          </div>
          <h3 class="drawer-h3">真实标签依据</h3>
          <p class="drawer-p">{{ selected.label_rationale }}</p>
          <div class="drawer-links">
            <a
              v-for="(link, i) in selected.label_evidence.filter((x) => /^https?:\/\//.test(x))"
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
          <p v-for="f in selected.findings" :key="f.rule_id" class="drawer-p">{{ f.description }}</p>
          <NAlert v-if="caseSourceError" type="error" class="sb-alert">{{ caseSourceError }}</NAlert>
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
.err-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.toolbar-panel {
  display: flex;
  align-items: center;
  gap: 18px;
  flex-wrap: wrap;
  padding: 12px 16px;
  margin-bottom: 14px;
}

.toolbar-item {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.toolbar-right {
  margin-left: auto;
}

.toolbar-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
}

.run-select {
  width: 210px;
}

.dataset-strip {
  display: flex;
  align-items: center;
  gap: 18px;
  flex-wrap: wrap;
  margin-bottom: 14px;
  font-size: 12px;
  color: var(--text-secondary);
}

.dataset-strip > span {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.dataset-strip strong {
  color: var(--text-primary);
}

.strip-date {
  margin-left: auto;
  font-size: 11px;
  color: var(--text-muted);
}

.kpi-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
  margin-bottom: 16px;
}

.kpi-grid.four {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.kpi-card {
  padding: 18px;
  border-top: 3px solid var(--border-strong);
}

.kpi-card.accent-rules { border-top-color: var(--sem-cobalt); }
.kpi-card.accent-slither { border-top-color: var(--sem-emerald); }
.kpi-card.accent-llm { border-top-color: var(--sem-sky); }
.kpi-card.accent-collaborative { border-top-color: var(--brand-light); }

.kpi-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.kpi-method {
  font-size: 13px;
  font-weight: 700;
}

.kpi-main {
  margin: 10px 0 12px;
  font-size: 30px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--text-primary);
}

.kpi-sub {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  padding-bottom: 12px;
}

.kpi-sub span {
  display: block;
  font-size: 10px;
  color: var(--text-muted);
}

.kpi-sub strong {
  font-size: 13px;
  color: var(--text-primary);
}

.kpi-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 10px;
  border-top: 1px solid var(--border-subtle);
  font-size: 11px;
  color: var(--text-muted);
}

.kpi-foot > span:first-child {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--sem-emerald);
}

.charts-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
  margin-bottom: 16px;
}

.rate-wrap {
  border-top: 1px solid var(--border-subtle);
}

.compact-table th,
.compact-table td {
  padding: 8px 14px;
  font-size: 11px;
}

.resource-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.res-row {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.res-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.res-top strong {
  font-size: 15px;
  color: var(--text-primary);
}

.res-track {
  height: 6px;
  border-radius: 3px;
  background: var(--bg-elevated);
  overflow: hidden;
}

.res-track i {
  display: block;
  height: 100%;
  min-width: 3px;
  border-radius: 3px;
}

.res-meta {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  font-size: 11px;
  color: var(--text-muted);
}

.res-cost {
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  padding: 8px 12px;
  border-radius: 10px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
  font-size: 11px;
  color: var(--sem-sky);
}

.review-section {
  margin-bottom: 16px;
}

.review-spin {
  margin-top: 12px;
}

.errors-head {
  flex-wrap: wrap;
}

.errors-filters {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}

.truncate-cell {
  max-width: 280px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.limitations-box {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin-top: 16px;
  font-size: 11px;
  line-height: 1.7;
  color: var(--text-muted);
}

.limitations-box svg {
  flex-shrink: 0;
  margin-top: 3px;
}

.limitations-box summary {
  cursor: pointer;
  color: var(--brand);
  margin-top: 6px;
}

.limitations-box pre {
  margin-top: 8px;
  padding: 10px;
  border-radius: 6px;
  background: var(--bg-panel);
  border: 1px solid var(--border-subtle);
  white-space: pre-wrap;
}

.drawer-meta {
  font-size: 11px;
  color: var(--brand);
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
  margin-bottom: 14px;
}

@media (max-width: 1180px) {
  .kpi-grid,
  .kpi-grid.four {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .charts-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 680px) {
  .kpi-grid,
  .kpi-grid.four {
    grid-template-columns: 1fr;
  }
  .toolbar-right {
    margin-left: 0;
  }
}
</style>
