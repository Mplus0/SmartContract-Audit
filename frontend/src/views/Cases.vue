<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NButton, NAlert, NSpin, NEmpty, useMessage } from 'naive-ui'
import {
  ShieldCheck,
  Code2,
  CheckCircle2,
  FlaskConical,
  FileCode2,
  Download,
  Copy,
  Check,
  Clock3,
  Hash,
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
  validation: { status: string; checks: { test: string; status: string; reason: string | null }[] } | null
  report_id: string
  report_matches_source: boolean
  generated_at: string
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
const copiedKey = ref<'orig' | 'fixed' | null>(null)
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
    if (g !== generation) return
    data.value = c
    router.replace({ path: '/manual-repair', query: { case: id } })
    const [oh, fh] = await Promise.all([sha256Hex(c.original), sha256Hex(c.fixed)])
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
  () => data.value?.validation?.checks.filter((t) => t.status === 'Success').length || 0,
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
    copiedKey.value = key
    setTimeout(() => {
      copiedKey.value = null
    }, 1500)
  } catch {
    message.error('复制失败，请手动复制哈希')
  }
}

watch(
  () => route.query.case,
  (val) => {
    const target = String(val || '')
    if (target && target !== selected.value && list.value.some((c) => c.id === target)) {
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
  <div class="ws-page cases-page">
    <div class="ws-header">
      <div>
        <div class="ws-eyebrow"><span class="ws-eyebrow-dot" /> REFERENCE REPAIR LAB</div>
        <h1 class="ws-title">标准修复案例库<span class="ws-title-accent">.</span></h1>
        <p class="ws-subtitle">对照三类典型 Solidity 漏洞的人工标准修复、SHA-256 摘要与 Foundry 实测断言。</p>
      </div>
      <div class="ws-header-actions">
        <span class="sb-tag mono-num">SOLC 0.8.31 · PARIS EVM</span>
        <a
          v-if="data?.validation"
          href="/api/cases/report/download"
          class="sb-btn sm"
        >
          <Download :size="14" />
          <span>下载 Foundry 原始报告</span>
        </a>
      </div>
    </div>

    <NAlert v-if="error" type="error" class="sb-alert" :bordered="false">
      <div class="case-err-row">
        <span>{{ error }}</span>
        <NButton size="small" @click="load(selected)">重新查询</NButton>
      </div>
    </NAlert>

    <!-- 顶部 3 案例切换器 -->
    <div class="case-switcher" role="tablist" aria-label="内置标准案例切换">
      <button
        v-for="(c, i) in list"
        :key="c.id"
        type="button"
        role="tab"
        :aria-selected="selected === c.id"
        class="case-tab"
        :class="{ active: selected === c.id }"
        @click="load(c.id)"
      >
        <span class="case-tab-icon">
          <ShieldCheck v-if="i === 0" :size="18" />
          <Code2 v-else-if="i === 1" :size="18" />
          <FileCode2 v-else :size="18" />
        </span>
        <span class="case-tab-copy">
          <strong>{{ c.id === 'reentrancy' ? 'ReentrancyVault' : c.id === 'access_control' ? 'InitializableWallet' : 'UncheckedPayout' }}</strong>
          <small>{{ categories[c.id] }} · <span class="mono-num">{{ c.sample_id }}</span></small>
        </span>
      </button>
    </div>

    <div v-if="loading" class="sb-loading">
      <NSpin />
      <span>正在读取标准修复案例与 Foundry 验证报告…</span>
    </div>

    <template v-else-if="data">
      <!-- SHA-256 哈希核验条 -->
      <section class="sb-panel hash-strip">
        <div class="hash-item">
          <span class="hash-label"><Hash :size="13" /> 原始合约 SHA-256</span>
          <code class="mono-num">{{ origHash || '计算中…' }}</code>
          <button
            v-if="origHash"
            type="button"
            class="sb-btn sm"
            @click="copyHash('orig', origHash)"
          >
            <Check v-if="copiedKey === 'orig'" :size="12" />
            <Copy v-else :size="12" />
            <span>{{ copiedKey === 'orig' ? '已复制' : '复制' }}</span>
          </button>
        </div>

        <div class="hash-item">
          <span class="hash-label"><Hash :size="13" /> 标准修复 SHA-256</span>
          <code class="mono-num">{{ fixedHash || '计算中…' }}</code>
          <button
            v-if="fixedHash"
            type="button"
            class="sb-btn sm"
            @click="copyHash('fixed', fixedHash)"
          >
            <Check v-if="copiedKey === 'fixed'" :size="12" />
            <Copy v-else :size="12" />
            <span>{{ copiedKey === 'fixed' ? '已复制' : '复制' }}</span>
          </button>
        </div>

        <div class="hash-badge">
          <span class="sb-tag" :class="data.report_matches_source ? 'match-ok' : 'match-warn'">
            <CheckCircle2 v-if="data.report_matches_source" :size="13" />
            <span>{{ data.report_matches_source ? '源码与报告快照一致' : '快照存在差异' }}</span>
          </span>
        </div>
      </section>

      <!-- 漏洞原理与三步攻防说明 -->
      <section class="sb-panel case-intro">
        <div class="sb-panel-head">
          <div>
            <div class="sb-panel-title">
              <ShieldCheck :size="16" />
              <span>{{ data.title }}</span>
            </div>
            <p class="sb-panel-sub">{{ data.intro }}</p>
          </div>
          <span class="sb-tag mono-num">{{ data.contract }}.sol · {{ data.sample_id }}</span>
        </div>

        <div class="sb-panel-body">
          <div class="steps-grid">
            <div v-for="(step, i) in data.steps" :key="i" class="step-card">
              <span class="step-idx mono-num">0{{ i + 1 }}</span>
              <p>{{ step }}</p>
            </div>
          </div>

          <div class="fix-strategy">
            <ShieldCheck :size="16" />
            <div>
              <strong>标准修复策略</strong>
              <p>{{ data.fix }}</p>
            </div>
          </div>
        </div>
      </section>

      <!-- 复用高质感 Diff 对比组件 -->
      <CodeDiffViewer
        :original="data.original"
        :modified="data.fixed"
        :diff="data.diff"
        :original-name="`${data.contract}.sol`"
        :modified-name="`${data.contract}Fixed.sol`"
      />

      <!-- Foundry 断言证据卡片 -->
      <section class="sb-panel foundry-panel">
        <div class="sb-panel-head">
          <div>
            <div class="sb-panel-title">
              <FlaskConical :size="16" />
              <span>Foundry 回归测试断言</span>
            </div>
            <p class="sb-panel-sub">
              读取已保存报告（{{ data.report_id }} · {{ date(data.generated_at) }}），未在网页侧重新执行
            </p>
          </div>
          <span v-if="data.validation" class="sb-tag mono-num pass-tag">
            {{ passed }} / {{ data.validation.checks.length }} PASSED
          </span>
        </div>

        <div v-if="data.validation" class="sb-panel-body">
          <div class="assert-grid">
            <article
              v-for="t in data.validation.checks"
              :key="t.test"
              class="assert-card"
              :class="{ failed: t.status !== 'Success' }"
            >
              <div class="assert-top">
                <span class="assert-state" :class="{ failed: t.status !== 'Success' }">
                  <CheckCircle2 v-if="t.status === 'Success'" :size="14" />
                  <Clock3 v-else :size="14" />
                  <span>{{ checkLabel(t.test) }}</span>
                </span>
                <span class="sb-tag mono-num">{{ t.status }}</span>
              </div>
              <code class="assert-fn mono-num">{{ t.test }}</code>
              <p class="assert-reason">
                {{ t.reason || '真实 Foundry 断言已执行并通过。' }}
                <template v-if="t.test.includes('OriginalAttack')">
                  （此项通过表示原始漏洞成功复现，用于对照验证修复必要性）
                </template>
              </p>
            </article>
          </div>

          <NAlert v-if="!data.report_matches_source" type="warning" class="snapshot-alert">
            当前源文件与报告快照存在差异；以上结果对应保存时版本。
          </NAlert>
        </div>
        <NEmpty v-else description="尚无此案例的验证报告" class="sb-empty" />
      </section>

      <p class="scope-footnote">
        <ShieldCheck :size="14" />
        <span>{{ data.scope }}</span>
      </p>
    </template>
  </div>
</template>

<style scoped>
.case-err-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.case-switcher {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.case-tab {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 13px 15px;
  border-radius: 12px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-panel);
  backdrop-filter: blur(16px);
  text-align: left;
  transition: border-color 0.16s ease, background-color 0.16s ease;
}

.case-tab:hover {
  border-color: var(--border-strong);
  background: var(--bg-elevated);
}

.case-tab.active {
  border-color: var(--brand);
  background: var(--brand-soft);
}

.case-tab-icon {
  width: 36px;
  height: 36px;
  border-radius: 6px;
  display: grid;
  place-items: center;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
  color: var(--text-secondary);
  flex-shrink: 0;
}

.case-tab.active .case-tab-icon {
  background: var(--brand);
  border-color: var(--brand);
  color: #F7F7F2;
}

.case-tab-copy {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.case-tab-copy strong {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
}

.case-tab-copy small {
  font-size: 11px;
  color: var(--text-muted);
}

.hash-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  flex-wrap: wrap;
  padding: 12px 16px;
  margin-bottom: 16px;
}

.hash-item {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  flex-wrap: wrap;
}

.hash-label {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11px;
  color: var(--text-muted);
}

.hash-item code {
  font-size: 11px;
  padding: 3px 8px;
  border-radius: 4px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
  color: var(--text-primary);
  max-width: 320px;
  overflow: hidden;
  text-overflow: ellipsis;
}

.match-ok {
  color: var(--sem-emerald);
  border-color: rgba(16, 185, 129, 0.35);
}

.match-warn {
  color: var(--sem-amber);
  border-color: rgba(245, 158, 11, 0.35);
}

.case-intro {
  margin-bottom: 16px;
}

.steps-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 14px;
}

.step-card {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 13px;
  border-radius: 10px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
}

.step-idx {
  font-size: 11px;
  font-weight: 700;
  color: var(--brand);
  background: var(--brand-soft);
  padding: 2px 6px;
  border-radius: 4px;
  flex-shrink: 0;
}

.step-card p {
  font-size: 12px;
  line-height: 1.6;
  color: var(--text-secondary);
}

.fix-strategy {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px 14px;
  border-radius: 6px;
  background: var(--sem-emerald-soft);
  border: 1px solid rgba(16, 185, 129, 0.25);
  color: var(--sem-emerald);
}

.fix-strategy strong {
  display: block;
  font-size: 12px;
  margin-bottom: 3px;
}

.fix-strategy p {
  font-size: 12px;
  line-height: 1.6;
  color: var(--text-primary);
}

.foundry-panel {
  margin-top: 16px;
}

.pass-tag {
  color: var(--sem-emerald);
  border-color: rgba(16, 185, 129, 0.35);
}

.assert-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.assert-card {
  padding: 13px 15px;
  border-radius: 11px;
  border: 1px solid var(--border-subtle);
  border-left: 3px solid var(--sem-emerald);
  background: var(--bg-elevated);
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.assert-card.failed {
  border-left-color: var(--sem-rose);
}

.assert-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.assert-state {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 600;
  color: var(--sem-emerald);
}

.assert-state.failed {
  color: var(--sem-rose);
}

.assert-fn {
  font-size: 11px;
  color: var(--text-primary);
}

.assert-reason {
  font-size: 11px;
  line-height: 1.55;
  color: var(--text-secondary);
}

.snapshot-alert {
  margin-top: 12px;
}

.scope-footnote {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-top: 14px;
  font-size: 11px;
  color: var(--text-muted);
}

@media (max-width: 900px) {
  .case-switcher,
  .steps-grid,
  .assert-grid {
    grid-template-columns: 1fr;
  }
}
</style>
