<script setup lang="ts">
import {computed} from 'vue'
import {categories,type Result} from '../api/audit'

interface AlertCard {id:string;check:string;category:string;start_line:number;end_line:number}
interface Decision {id:string;verdict:'confirmed'|'dismissed';reason:string}
interface RawAlert {id?:string;check:string;description:string}
const props=defineProps<{result:Result;showFinal?:boolean}>()
const emit=defineEmits<{locate:[start:number,end:number]}>()
const metadata=computed(()=>props.result.metadata)
const cards=computed<AlertCard[]>(()=>metadata.value.alerts||[])
const decisions=computed(()=>new Map<string,Decision>((metadata.value.reviews||[]).map((r:Decision)=>[r.id,r])))
const rawAlerts=computed<RawAlert[]>(()=>metadata.value.slither?.metadata?.raw_report?.results?.detectors||[])
const attempts=computed(()=>metadata.value.attempts||[])
</script>

<template>
<section class="panel review-details">
  <div class="panel-heading"><h2>Slither + LLM 复核记录</h2><span class="scope-tag">{{result.sample_id}}</span></div>
  <div class="panel-content">
    <p class="review-status">{{result.status==='success'?'复核成功':'复核失败'}} · 端到端 {{result.elapsed_seconds.toFixed(2)}} s · {{attempts.length}} 次 API 尝试</p>
    <p v-if="result.error" class="review-error">{{result.error}}</p>
    <details><summary>Slither 原始告警（{{rawAlerts.length}}）</summary>
      <p v-if="metadata.slither?.status==='error'">{{metadata.slither.error}}</p>
      <ol v-else-if="rawAlerts.length"><li v-for="(a,i) in rawAlerts" :key="a.id||i"><strong>{{a.check}}</strong><pre>{{a.description}}</pre></li></ol>
      <p v-else>本次静态分析没有产生告警。</p>
    </details>
    <h3>目标类别告警与模型复核</h3>
    <p v-if="!cards.length">{{metadata.slither?.status==='success'?'三类目标漏洞均无静态告警。':'没有可供复核的静态结果。'}}</p>
    <ul v-else class="review-list"><li v-for="a in cards" :key="a.id">
      <strong>{{a.id}} · {{categories[a.category]}} · {{a.check}}</strong>
      <span v-if="showFinal" class="subtle">L{{a.start_line}}–{{a.end_line}}</span>
      <button v-else class="text-link" @click="emit('locate',a.start_line,a.end_line)">L{{a.start_line}}–{{a.end_line}}</button>
      <p><b>{{decisions.get(a.id)?.verdict==='confirmed'?'确认':decisions.get(a.id)?.verdict==='dismissed'?'排除':'未完成复核'}}</b> {{decisions.get(a.id)?.reason}}</p>
    </li></ul>
    <p v-if="result.status==='success'">模型补充 {{metadata.addition_count}} 条 · 合并重复 {{metadata.duplicates_merged}} 条 · 最终发现 {{result.findings.length}} 条</p>
    <div v-if="showFinal && result.findings.length"><h3>最终发现与依据</h3>
      <ol><li v-for="(f,i) in result.findings" :key="i"><strong>{{categories[f.vulnerability_type]}} · L{{f.start_line}}–{{f.end_line}}</strong>
      <span class="subtle"> 来源 {{metadata.finding_origins?.[i]?.join('、')}}</span><p>{{f.description}}</p><pre>{{f.evidence[0]?.snippet}}</pre></li></ol>
    </div>
    <details v-if="attempts.length"><summary>模型返回与 Token 用量</summary>
      <div v-for="a in attempts" :key="a.number"><strong>第 {{a.number}} 次 · {{a.status==='success'?'成功':'失败'}}</strong>
        <p>{{a.usage ? a.usage.prompt_tokens+' 输入 / '+a.usage.completion_tokens+' 输出 Token' : '未收到用量'}} <span v-if="a.error">· {{a.error}}</span></p>
        <pre v-if="a.raw_response?.choices?.[0]?.message?.content">{{a.raw_response.choices[0].message.content}}</pre>
      </div>
    </details>
  </div>
</section>
</template>

<style scoped>
.review-details{min-width:0;margin:18px 0}.review-details .panel-content{overflow-wrap:anywhere}
.review-details h3{font-size:15px;margin:18px 0 7px}.review-details p{line-height:1.6;margin:6px 0}
.review-details summary{cursor:pointer;color:#165f59;font-weight:600;padding:6px 0}
.review-details pre{white-space:pre-wrap;max-height:22rem;overflow:auto;font-size:12px}
.review-details li{margin:8px 0}.review-list{padding-left:1.25rem}.review-list .text-link,.review-list .subtle{margin-left:8px}
.review-error{color:#9e2831}.review-status{font-variant-numeric:tabular-nums}
</style>
