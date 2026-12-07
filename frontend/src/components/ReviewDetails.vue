<script setup lang="ts">
import { computed } from 'vue'
import { CheckCircle2, XCircle, Sparkles, ShieldAlert, Terminal, LocateFixed } from 'lucide-vue-next'
import { categories, type Result } from '../api/audit'

interface AlertCard {
  id: string
  check: string
  category: string
  severity?: string
  contract?: string
  function?: string
  start_line: number
  end_line: number
}

interface Decision {
  id: string
  verdict: 'confirmed' | 'dismissed'
  reason: string
}

interface RawAlert {
  id?: string
  check: string
  description: string
}

const props = defineProps<{ result: Result; showFinal?: boolean }>()
const emit = defineEmits<{ locate: [start: number, end: number] }>()

const metadata = computed(() => props.result.metadata || {})
const cards = computed<AlertCard[]>(() => metadata.value.alerts || [])
const decisions = computed(() => new Map<string, Decision>((metadata.value.reviews || []).map((r: Decision) => [r.id, r])))
const rawAlerts = computed<RawAlert[]>(() => metadata.value.slither?.metadata?.raw_report?.results?.detectors || [])
const attempts = computed(() => metadata.value.attempts || [])

const confirmedCards = computed(() =>
  cards.value.filter((c) => decisions.value.get(c.id)?.verdict === 'confirmed'),
)
const dismissedCards = computed(() =>
  cards.value.filter((c) => decisions.value.get(c.id)?.verdict === 'dismissed'),
)
const pendingCards = computed(() =>
  cards.value.filter((c) => !decisions.value.get(c.id)),
)

const supplementedFindings = computed(() => {
  const origins: string[][] = metadata.value.finding_origins || []
  return props.result.findings
    .map((f, idx) => ({ finding: f, origins: origins[idx] || [] }))
    .filter((item) => item.origins.some((o) => o.startsWith('L')))
})
</script>

<template>
  <section class="sb-panel rv-panel">
    <div class="sb-panel-head">
      <div>
        <div class="sb-panel-title">
          <Sparkles :size="16" />
          <span>Slither + LLM 协同复核流水线</span>
        </div>
        <p class="sb-panel-sub mono-num">
          {{ result.status === 'success' ? 'TRIAGE COMPLETE' : 'TRIAGE FAILED' }} · 端到端
          {{ result.elapsed_seconds.toFixed(2) }} s · {{ attempts.length }} 次 API 尝试 · 最终确认
          {{ result.findings.length }} 条
        </p>
      </div>
      <span class="sb-tag mono-num">{{ result.sample_id }}</span>
    </div>

    <div class="sb-panel-body rv-body">
      <p v-if="result.error" class="rv-error">{{ result.error }}</p>

      <!-- 概览统计带 -->
      <div class="rv-stats-strip mono-num">
        <div class="rv-stat-pill">
          <span>Slither 静态告警</span>
          <strong>{{ cards.length }}</strong>
        </div>
        <div class="rv-stat-pill confirmed">
          <span>LLM 确认 Confirmed</span>
          <strong>{{ confirmedCards.length }}</strong>
        </div>
        <div class="rv-stat-pill dismissed">
          <span>LLM 排除误报 Filtered</span>
          <strong>{{ dismissedCards.length }}</strong>
        </div>
        <div class="rv-stat-pill supplemented">
          <span>LLM 补充发现 Supplemented</span>
          <strong>{{ metadata.addition_count ?? supplementedFindings.length }}</strong>
        </div>
        <div class="rv-stat-pill">
          <span>去重合并 Merged</span>
          <strong>{{ metadata.duplicates_merged ?? 0 }}</strong>
        </div>
      </div>

      <!-- 1. LLM 确认 Confirmed -->
      <div class="rv-section">
        <div class="rv-section-head">
          <span class="rv-badge confirmed"><CheckCircle2 :size="13" /> LLM 确认 · Confirmed</span>
          <span class="sb-micro">{{ confirmedCards.length }} 条</span>
        </div>
        <p v-if="!confirmedCards.length" class="rv-empty">本轮没有由 LLM 确认的 Slither 目标告警。</p>
        <div v-else class="rv-cards">
          <article v-for="a in confirmedCards" :key="a.id" class="rv-card confirmed">
            <div class="rv-card-top">
              <strong class="mono-num">{{ a.id }} · {{ categories[a.category] || a.category }} · {{ a.check }}</strong>
              <span v-if="showFinal" class="sb-tag mono-num">L{{ a.start_line }}–{{ a.end_line }}</span>
              <button
                v-else
                type="button"
                class="sb-btn sm"
                @click="emit('locate', a.start_line, a.end_line)"
              >
                <LocateFixed :size="12" />
                <span class="mono-num">L{{ a.start_line }}–{{ a.end_line }}</span>
              </button>
            </div>
            <p class="rv-reason">{{ decisions.get(a.id)?.reason }}</p>
          </article>
        </div>
      </div>

      <!-- 2. LLM 排除误报 Filtered -->
      <div class="rv-section">
        <div class="rv-section-head">
          <span class="rv-badge dismissed"><XCircle :size="13" /> LLM 排除误报 · Filtered</span>
          <span class="sb-micro">{{ dismissedCards.length }} 条</span>
        </div>
        <p v-if="!dismissedCards.length" class="rv-empty">本轮没有被排除的 Slither 误报告警。</p>
        <div v-else class="rv-cards">
          <article v-for="a in dismissedCards" :key="a.id" class="rv-card dismissed">
            <div class="rv-card-top">
              <strong class="mono-num">{{ a.id }} · {{ categories[a.category] || a.category }} · {{ a.check }}</strong>
              <span v-if="showFinal" class="sb-tag mono-num">L{{ a.start_line }}–{{ a.end_line }}</span>
              <button
                v-else
                type="button"
                class="sb-btn sm"
                @click="emit('locate', a.start_line, a.end_line)"
              >
                <LocateFixed :size="12" />
                <span class="mono-num">L{{ a.start_line }}–{{ a.end_line }}</span>
              </button>
            </div>
            <p class="rv-reason">{{ decisions.get(a.id)?.reason }}</p>
          </article>
        </div>
      </div>

      <!-- 未完成复核的告警（若任务失败或中断） -->
      <div v-if="pendingCards.length" class="rv-section">
        <div class="rv-section-head">
          <span class="rv-badge neutral"><ShieldAlert :size="13" /> 未完成复核的 Slither 告警</span>
          <span class="sb-micro">{{ pendingCards.length }} 条</span>
        </div>
        <div class="rv-cards">
          <article v-for="a in pendingCards" :key="a.id" class="rv-card">
            <div class="rv-card-top">
              <strong class="mono-num">{{ a.id }} · {{ categories[a.category] || a.category }} · {{ a.check }}</strong>
              <button
                v-if="!showFinal"
                type="button"
                class="sb-btn sm"
                @click="emit('locate', a.start_line, a.end_line)"
              >
                <LocateFixed :size="12" />
                <span class="mono-num">L{{ a.start_line }}–{{ a.end_line }}</span>
              </button>
            </div>
          </article>
        </div>
      </div>

      <!-- 3. LLM 补充发现 Supplemented -->
      <div class="rv-section">
        <div class="rv-section-head">
          <span class="rv-badge supplemented"><Sparkles :size="13" /> LLM 补充发现 · Supplemented</span>
          <span class="sb-micro">{{ supplementedFindings.length }} 条</span>
        </div>
        <p v-if="!supplementedFindings.length" class="rv-empty">LLM 未在静态告警之外新增独立漏洞补充。</p>
        <div v-else class="rv-cards">
          <article v-for="(item, idx) in supplementedFindings" :key="idx" class="rv-card supplemented">
            <div class="rv-card-top">
              <strong class="mono-num">
                {{ item.origins.join(' / ') }} · {{ categories[item.finding.vulnerability_type] }}
              </strong>
              <span v-if="showFinal" class="sb-tag mono-num">
                L{{ item.finding.start_line }}–{{ item.finding.end_line }}
              </span>
              <button
                v-else
                type="button"
                class="sb-btn sm"
                @click="emit('locate', item.finding.start_line, item.finding.end_line)"
              >
                <LocateFixed :size="12" />
                <span class="mono-num">L{{ item.finding.start_line }}–{{ item.finding.end_line }}</span>
              </button>
            </div>
            <p class="rv-reason">{{ item.finding.description }}</p>
            <pre v-if="item.finding.evidence[0]?.snippet" class="rv-code mono-num">{{
              item.finding.evidence[0].snippet
            }}</pre>
          </article>
        </div>
      </div>

      <!-- 4. 最终合并结果（showFinal 时展示） -->
      <div v-if="showFinal && result.findings.length" class="rv-section">
        <div class="rv-section-head">
          <span class="rv-badge neutral">最终发现与代码证据</span>
          <span class="sb-micro">{{ result.findings.length }} 条</span>
        </div>
        <div class="rv-cards">
          <article v-for="(f, i) in result.findings" :key="i" class="rv-card">
            <div class="rv-card-top">
              <strong class="mono-num">
                {{ categories[f.vulnerability_type] }} · L{{ f.start_line }}–{{ f.end_line }}
              </strong>
              <span class="sb-tag mono-num">来源 {{ metadata.finding_origins?.[i]?.join(' / ') || '—' }}</span>
            </div>
            <p class="rv-reason">{{ f.description }}</p>
            <pre v-if="f.evidence[0]?.snippet" class="rv-code mono-num">{{ f.evidence[0].snippet }}</pre>
          </article>
        </div>
      </div>

      <!-- 5. 原始 Slither 告警与模型调用日志 -->
      <div class="rv-collapsibles">
        <details class="rv-details">
          <summary>
            <Terminal :size="14" />
            <span>Slither 原始检测器输出（{{ rawAlerts.length }}）</span>
          </summary>
          <p v-if="metadata.slither?.status === 'error'" class="rv-error">{{ metadata.slither.error }}</p>
          <ol v-else-if="rawAlerts.length" class="rv-raw-list">
            <li v-for="(a, i) in rawAlerts" :key="a.id || i">
              <strong class="mono-num">{{ a.check }}</strong>
              <pre class="rv-code mono-num">{{ a.description }}</pre>
            </li>
          </ol>
          <p v-else class="rv-empty">本次静态分析没有产生告警。</p>
        </details>

        <details v-if="attempts.length" class="rv-details">
          <summary>
            <Sparkles :size="14" />
            <span>LLM API 尝试记录与 Token 用量（{{ attempts.length }}）</span>
          </summary>
          <div v-for="a in attempts" :key="a.number" class="rv-attempt">
            <strong class="mono-num">
              第 {{ a.number }} 次 · {{ a.status === 'success' ? '成功' : '失败' }}
            </strong>
            <p class="rv-reason mono-num">
              {{
                a.usage
                  ? `${a.usage.prompt_tokens} 输入 / ${a.usage.completion_tokens} 输出 Token`
                  : '未收到用量'
              }}
              <span v-if="a.error"> · {{ a.error }}</span>
            </p>
            <pre v-if="a.raw_response?.choices?.[0]?.message?.content" class="rv-code mono-num">{{
              a.raw_response.choices[0].message.content
            }}</pre>
          </div>
        </details>
      </div>
    </div>
  </section>
</template>

<style scoped>
.rv-panel {
  margin-top: 18px;
}

.rv-body {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.rv-error {
  color: var(--sem-rose);
  font-size: 12px;
  padding: 10px 12px;
  border-radius: 6px;
  background: var(--sem-rose-soft);
}

.rv-stats-strip {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 10px;
}

.rv-stat-pill {
  padding: 12px 14px;
  border-radius: 10px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.rv-stat-pill span {
  font-size: 11px;
  color: var(--text-muted);
}

.rv-stat-pill strong {
  font-size: 20px;
  font-weight: 700;
  color: var(--text-primary);
}

.rv-stat-pill.confirmed strong { color: var(--sem-emerald); }
.rv-stat-pill.dismissed strong { color: var(--sem-amber); }
.rv-stat-pill.supplemented strong { color: var(--sem-sky); }

.rv-section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.rv-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 9px;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 600;
}

.rv-badge.confirmed {
  background: var(--sem-emerald-soft);
  color: var(--sem-emerald);
}

.rv-badge.dismissed {
  background: var(--sem-amber-soft);
  color: var(--sem-amber);
}

.rv-badge.supplemented {
  background: var(--sem-sky-soft);
  color: var(--sem-sky);
}

.rv-badge.neutral {
  background: var(--bg-elevated);
  color: var(--text-primary);
  border: 1px solid var(--border-subtle);
}

.rv-empty {
  font-size: 12px;
  color: var(--text-muted);
  padding: 8px 0;
}

.rv-cards {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.rv-card {
  padding: 13px 15px;
  border-radius: 10px;
  border: 1px solid var(--border-subtle);
  border-left: 3px solid var(--border-strong);
  background: var(--bg-elevated);
}

.rv-card.confirmed { border-left-color: var(--sem-emerald); }
.rv-card.dismissed { border-left-color: var(--sem-amber); }
.rv-card.supplemented { border-left-color: var(--sem-sky); }

.rv-card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.rv-card-top strong {
  font-size: 12px;
  color: var(--text-primary);
}

.rv-reason {
  margin-top: 8px;
  font-size: 12px;
  line-height: 1.65;
  color: var(--text-secondary);
  overflow-wrap: anywhere;
}

.rv-code {
  margin: 10px 0 0;
  padding: 10px 12px;
  border-radius: 6px;
  background: var(--bg-code);
  border: 1px solid var(--border-subtle);
  color: var(--text-primary);
  font-size: 11px;
  line-height: 1.55;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  max-height: 260px;
  overflow: auto;
}

.rv-collapsibles {
  display: flex;
  flex-direction: column;
  gap: 10px;
  border-top: 1px solid var(--border-subtle);
  padding-top: 14px;
}

.rv-details {
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  padding: 11px 15px;
  background: var(--bg-elevated);
}

.rv-details summary {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-primary);
}

.rv-details summary svg {
  color: var(--brand);
}

.rv-raw-list {
  margin: 12px 0 0;
  padding-left: 18px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.rv-attempt {
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid var(--border-subtle);
}

@media (max-width: 960px) {
  .rv-stats-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
