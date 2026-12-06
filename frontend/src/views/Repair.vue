<script setup lang="ts">
import {computed,ref,onActivated,onDeactivated,watch} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import {NAlert,NButton,NSpin} from 'naive-ui'
import {Wrench,History,FileDiff,CheckCheck} from 'lucide-vue-next'
import CodeViewer from '../components/CodeViewer.vue'
import {api,categories,type Job} from '../api/audit'

interface Usage {api_calls:number;input_tokens:number;output_tokens:number;lower_usd:number;upper_usd:number;unknown_cost_calls:number}
interface Stage {status:string;error?:string;reason?:string;elapsed_seconds?:number;explanation?:string;findings?:{vulnerability_type:string;start_line:number;description:string}[];checks?:{name:string;group:string;status:string;reason:string|null}[];diagnostics?:{formattedMessage:string}[];diagnostic?:string;stderr?:string}
interface Repair {status:string;error?:string;case:string|null;requirements:string;file_name:string;compiler_version:string;original:string;candidate:string|null;diff:string|null;usage?:Usage;stages:Record<'before'|'after'|'generation'|'compile'|'foundry',Stage>;reference?:{run:string;inputs_match:boolean;case:{status:string}}}
interface Row {category:string;contract:string;before_count:number|null;after_count:number|null;generation:string;compile:string;security_pass:number;security_expected:number;functional_pass:number;functional_expected:number;generation_seconds:number|null}
const route=useRoute(),router=useRouter()
const rows=ref<Row[]>([]),record=ref<Repair|null>(null),audit=ref<Job|null>(null),requirements=ref('')
const busy=ref(false),posting=ref(false),error=ref(''),view=ref('diff'),request=ref('')
const caseId=computed(()=>String(route.query.case||rows.value[0]?.category||'reentrancy'))
const auditId=computed(()=>String(route.query.audit||'')),jobId=computed(()=>String(route.query.job||''))
const labels:Record<string,string>={queued:'排队中',running:'执行中',finished:'已完成',error:'失败',failed:'失败',passed:'通过',success:'成功',Success:'通过',Failure:'失败',Skipped:'跳过',interrupted:'已中断',not_run:'未执行',not_applicable:'无匹配套件'}
const label=(s:string)=>labels[s]||s
let ticket=0,timer:ReturnType<typeof setTimeout>,active=false
async function refresh(){
  if(!active||route.path!=='/repair')return
  const n=++ticket;clearTimeout(timer);busy.value=true;error.value=''
  try{
    if(!rows.value.length)rows.value=(await api<{cases:Row[]}>('/api/repairs/history')).cases
    if(n!==ticket)return
    if(jobId.value||!auditId.value){
      const url=jobId.value?'/api/repairs/jobs/'+encodeURIComponent(jobId.value):'/api/repairs/history/'+encodeURIComponent(caseId.value)
      const data=await api<Repair>(url)
      if(n!==ticket)return
      record.value=data
      if(['queued','running'].includes(data.status))timer=setTimeout(refresh,2000)
    }else{
      const data=await api<Job>('/api/audits/'+encodeURIComponent(auditId.value))
      if(n===ticket)audit.value=data
    }
  }catch(e){if(n===ticket)error.value=(e as Error).message}
  finally{if(n===ticket)busy.value=false}
}
function enter(){
  clearTimeout(timer);ticket++;record.value=null;audit.value=null;requirements.value='';request.value='';view.value='diff'
  refresh()
}
watch(()=>route.fullPath,()=>{if(active&&route.path==='/repair')enter()})
onActivated(()=>{active=true;enter()})
onDeactivated(()=>{active=false;ticket++;clearTimeout(timer)})
async function generate(){
  if(posting.value)return
  posting.value=true;error.value='';request.value ||= crypto.randomUUID()
  const query=route.fullPath
  try{
    const result=await api<{id:string}>('/api/repairs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
      request_id:request.value,case_id:auditId.value?undefined:caseId.value,audit_id:auditId.value||undefined,requirements:requirements.value
    })})
    if(query===route.fullPath)await router.push({path:'/repair',query:{job:result.id}})
  }catch(e){error.value=(e as Error).message}finally{posting.value=false}
}
const liveFindingCount=computed(()=>audit.value?.methods.collaborative?.result?.findings.length||0)
</script>
<template>
<div class="page repair-page"><div class="page-heading"><div><h1>AI 辅助修复<span class="title-dot">.</span></h1>
<p>比较原始合约与模型候选，核对编译、协同复查和 Foundry 回归结果。</p></div>
<RouterLink class="button-link" to="/audit">返回合约审计</RouterLink></div>
<NAlert v-if="error" type="error" class="page-alert">{{error}} <button class="text-link" @click="refresh">重新读取</button></NAlert>
<section class="panel"><div class="panel-heading"><h2><History :size="17"/>教学修复实验</h2></div>
<div class="table-scroll"><table><thead><tr><th>教学合约</th><th>目标类别</th><th>协同发现 · 前 → 后</th><th>编译</th><th>安全测试</th><th>功能回归</th><th>生成耗时</th></tr></thead>
<tbody><tr v-for="r in rows" :key="r.category"><td><RouterLink class="text-link" :to="{path:'/repair',query:{case:r.category}}">{{r.contract}}</RouterLink></td><td>{{categories[r.category]}}</td><td>{{r.before_count??'—'}} → {{r.after_count??'—'}}</td><td>{{label(r.compile)}}</td><td>{{r.security_pass}} / {{r.security_expected}}</td><td>{{r.functional_pass}} / {{r.functional_expected}}</td><td>{{r.generation_seconds?.toFixed(2)??'—'}} s</td></tr></tbody></table></div></section>
<section v-if="!jobId" class="panel"><div class="panel-heading"><h2><Wrench :size="17"/>{{auditId?'从协同审计生成候选':'生成新的教学候选'}}</h2></div><div class="panel-content">
<p v-if="auditId">{{audit?.input.file_name}} · 协同发现 {{liveFindingCount}} 条</p><p v-else>{{record?.file_name}} · {{record?.requirements}}</p>
<label for="repair-requirements">{{auditId?'需要保留的功能':'补充功能要求（可选）'}}</label>
<textarea id="repair-requirements" v-model="requirements" maxlength="6000" rows="2" @input="request=''"/>
<p class="subtle">将源码与检测结果发送至 DeepSeek。生成与复查会产生 API 费用。</p>
<NButton type="primary" :loading="posting" :disabled="busy||(!auditId&&!record)||!!auditId&&(!liveFindingCount||!requirements.trim())" @click="generate">生成修复候选</NButton>
</div></section>
<div v-if="busy&&!record&&!audit" class="loading-block"><NSpin/> 正在读取记录</div>
<template v-if="record">
<section class="panel"><div class="panel-heading"><h2><FileDiff :size="17"/>{{record.file_name}}</h2><span class="scope-tag">{{jobId?'本次任务':'历史实验'}} · {{label(record.status)}}</span></div><div class="panel-content">
<p>solc {{record.compiler_version}} · 生成 {{label(record.stages.generation.status)}} <template v-if="record.stages.generation.elapsed_seconds">· {{record.stages.generation.elapsed_seconds.toFixed(2)}} s</template></p>
<NAlert v-if="record.error" type="warning">{{record.error}}</NAlert><p v-if="record.stages.generation.error">{{record.stages.generation.error}}</p>
<p v-if="record.stages.generation.explanation">{{record.stages.generation.explanation}}</p>
<div class="segmented repair-tabs"><button v-for="[id,title] in [['diff','代码差异'],['original','原始源码'],['candidate','AI 候选源码']]" :key="id" :class="{active:view===id}" @click="view=id!">{{title}}</button></div>
<pre v-if="view==='diff'&&record.diff" class="repair-diff"><span v-for="(l,i) in record.diff.split('\n')" :key="i" :class="{added:l.startsWith('+'),removed:l.startsWith('-')}">{{l}}{{'\n'}}</span></pre>
<CodeViewer v-else-if="view==='original'||view==='candidate'&&record.candidate" compact :file-name="view==='original'?'original.sol':'candidate.sol'" :source="view==='original'?record.original:record.candidate||''"/>
<p v-else>当前阶段尚无候选代码差异。</p>
</div></section>
<section class="panel"><div class="panel-heading"><h2><CheckCheck :size="17"/>验证证据</h2></div><div class="panel-content">
<p><strong>Solidity 编译</strong> · {{label(record.stages.compile.status)}} <span v-if="record.stages.compile.reason">{{record.stages.compile.reason}}</span></p>
<pre v-for="(d,i) in record.stages.compile.diagnostics?.filter(d=>d.formattedMessage)" :key="i">{{d.formattedMessage}}</pre>
<div v-for="stage in (['before','after'] as const)" :key="stage"><strong>{{stage==='before'?'修复前':'修复后'}}协同检测</strong> · {{label(record.stages[stage].status)}} <span v-if="record.stages[stage].status==='success'">· {{record.stages[stage].findings?.length}} 条发现</span>
<p v-if="record.stages[stage].error">{{record.stages[stage].error}}</p><ul><li v-for="(f,i) in record.stages[stage].findings" :key="i">{{categories[f.vulnerability_type]}} · L{{f.start_line}} · {{f.description}}</li></ul></div>
<strong>Foundry</strong> · {{label(record.stages.foundry.status)}} <span>{{record.stages.foundry.reason}}</span>
<ul><li v-for="c in record.stages.foundry.checks" :key="c.name">{{c.group==='security'?'安全':'功能'}} · {{c.name}} · {{label(c.status)}} {{c.reason}}</li></ul>
<pre v-if="record.stages.foundry.diagnostic||record.stages.foundry.stderr">{{record.stages.foundry.diagnostic||record.stages.foundry.stderr}}</pre>
<p v-if="record.reference">人工参考 · {{record.reference.run}} · {{label(record.reference.case.status)}} · {{record.reference.inputs_match?'已核对源码与测试哈希':'参考输入哈希存在差异'}} <RouterLink v-if="record.case" class="text-link" :to="{path:'/cases',query:{case:record.case}}">查看人工修复对照</RouterLink></p>
<p v-if="record.usage">本次 API {{record.usage.api_calls}} 次 · {{record.usage.input_tokens}} 输入 / {{record.usage.output_tokens}} 输出 Token · 估算 USD {{record.usage.lower_usd.toFixed(6)}}–{{record.usage.upper_usd.toFixed(6)}} <span v-if="record.usage.unknown_cost_calls">· {{record.usage.unknown_cost_calls}} 次费用未知</span></p>
</div></section></template></div>
</template>
<style scoped>
.repair-page>.panel{margin-bottom:18px}.repair-page .panel-content{overflow-wrap:anywhere}.repair-page textarea{display:block;width:100%;margin:6px 0;padding:9px;border:1px solid #b7c7cc;border-radius:5px;font:inherit;resize:vertical}
.repair-page pre{white-space:pre-wrap;overflow:auto;max-height:30rem;font-size:12px}.repair-diff{background:#13202b;color:#e3eaf2;padding:16px;border-radius:6px}.repair-diff .added{color:#a7f3c0}.repair-diff .removed{color:#ffb7ad}.repair-tabs{max-width:360px;margin:14px 0}.repair-page li{margin:4px 0}
</style>
