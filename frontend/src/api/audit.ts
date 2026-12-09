export const methods = ['rules', 'slither', 'llm', 'collaborative'] as const
export type Method = (typeof methods)[number]

export const methodName: Record<Method, string> = {
  rules: 'Rules',
  slither: 'Slither',
  llm: 'LLM',
  collaborative: 'Slither + LLM',
}

export const colors: Record<Method, string> = {
  rules: '#78716C',
  slither: '#5B8A72',
  llm: '#D49A5A',
  collaborative: '#E85A2A',
}

export const categories: Record<string, string> = {
  reentrancy: '重入漏洞',
  access_control: '访问控制',
  unchecked_external_call: '未检查外部调用',
}

export const severity: Record<string, string> = {
  high: '高风险',
  medium: '中风险',
  low: '低风险',
  informational: '信息',
  optimization: '优化',
}

export interface Finding {
  rule_id: string
  vulnerability_type: string
  severity: string
  confidence: string
  file: string
  start_line: number
  end_line: number
  description: string
  contract: string
  function: string
  recommendation: string
  evidence: { snippet: string; start_line: number; end_line: number }[]
}

export interface Result {
  sample_id: string
  method: Method
  status: string
  elapsed_seconds: number
  findings: Finding[]
  error: string | null
  metadata: Record<string, any>
}

export interface MethodState {
  status: string
  started_at: string | null
  finished_at: string | null
  result: Result | null
  error: string | null
}

export interface AuditInput {
  id?: string
  sample_id?: string
  file_name: string
  source: string
  compiler_version?: string
  sha256: string
}

export interface Job {
  id: string
  status: string
  created_at: string
  finished_at: string | null
  input: AuditInput
  methods: Partial<Record<Method, MethodState>>
}

export interface Sample {
  id: string
  name: string
  compiler_version: string
  project_id: string
}

export interface Metric {
  view: string
  method: Method
  category: string
  TP: number
  FP: number
  TN: number
  FN: number
  evaluated: number
  precision: number | null
  recall: number | null
  f1: number | null
  false_positive_rate: number | null
  false_negative_rate: number | null
}

export interface Resource {
  method: Method
  success: number
  expected: number
  error: number
  missing: number
  total_seconds: number
  mean_seconds: number
  api_attempts: number
  prompt_tokens: number
  completion_tokens: number
  known_cost_lower_usd: number
  known_cost_upper_usd: number
  unknown_cost_attempts: number
}

export interface Prediction {
  sample_id: string
  method: Method
  category: string
  label: string | null
  predicted: boolean
  outcome: string | null
  exclusion: string | null
  common_included: boolean
  finding_count: number
}

export interface ErrorCase {
  sample_id: string
  method: Method
  category: string
  outcome: string | null
  exclusion: string | null
  label_rationale: string
  label_locations: any[]
  label_evidence: string[]
  findings: Finding[]
}

export interface Run {
  id: string
  evaluation: {
    metrics: Metric[]
    resources: Resource[]
    sample_count: number
    predictions: Prediction[]
    error_cases: ErrorCase[]
  }
  manifest: {
    frozen_at: string
    split: string
    samples: any[]
    llm_configuration: any
    protocol: string
  }
  limitations: string[]
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const c = new AbortController()
  const timer = setTimeout(() => c.abort(), 20000)
  try {
    const r = await fetch(path, { ...init, signal: c.signal })
    if (!r.ok) {
      const d = await r.json().catch(() => ({ detail: '服务暂不可用' }))
      throw new Error(
        typeof d.detail === 'string' ? d.detail : '请求参数无效，请检查输入',
      )
    }
    return await r.json()
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') {
      throw new Error('连接超时，请重新连接；不会自动重新提交检测。')
    }
    throw e
  } finally {
    clearTimeout(timer)
  }
}

export const percent = (n: number | null | undefined) =>
  n == null ? '—' : `${(n * 100).toFixed(2)}%`
export const date = (s: string) =>
  new Date(s).toLocaleString('zh-CN', { hour12: false })
