<script setup lang="ts">
import {ref,onMounted,onUnmounted} from 'vue'
import {useRoute} from 'vue-router'
import {NConfigProvider,NMessageProvider,zhCN,dateZhCN} from 'naive-ui'
import {ShieldCheck,ScanLine,ChartNoAxesCombined,Files,PanelLeftClose,Menu,BookOpen,Wrench} from 'lucide-vue-next'
const route=useRoute(),connected=ref(false),mobile=ref(false)
let interval:ReturnType<typeof setInterval>
async function health(){try{connected.value=(await fetch('/health')).ok}catch{connected.value=false}}
onMounted(()=>{health();interval=setInterval(health,20000)});onUnmounted(()=>clearInterval(interval))
const theme={common:{primaryColor:'#0f766e',primaryColorHover:'#115e59',primaryColorPressed:'#115e59',borderRadius:'6px',fontFamily:'system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif',fontSize:'14px',textColorBase:'#172b4d'},Button:{heightMedium:'36px'}}
const nav=[{path:'/audit',name:'合约审计',icon:ScanLine},{path:'/results',name:'实验结果',icon:ChartNoAxesCombined},{path:'/repair',name:'AI 辅助修复',icon:Wrench},{path:'/cases',name:'漏洞案例',icon:Files}]
</script>
<template><NConfigProvider :theme-overrides="theme" :locale="zhCN" :date-locale="dateZhCN"><NMessageProvider><div class="app-shell" @keydown.esc="mobile=false">
<button v-if="mobile" class="nav-backdrop" aria-label="关闭导航" @click="mobile=false"></button><aside class="sidebar" :class="{open:mobile}">
<RouterLink to="/audit" class="brand" @click="mobile=false"><span class="brand-mark"><ShieldCheck :size="25"/></span><span class="brand-name">CONTRACT<span>AUDIT LAB</span></span></RouterLink><div class="nav-section">WORKSPACE</div><nav aria-label="主导航"><RouterLink v-for="n in nav" :key="n.path" :to="n.path" class="nav-item" @click="mobile=false"><component :is="n.icon" :size="20"/><span>{{n.name}}</span><span class="nav-short" v-if="route.path===n.path">⌘</span></RouterLink></nav><div class="sidebar-bottom"><div class="research-note"><BookOpen :size="18"/><span>让每一项判断<br>都有代码证据。</span></div><div class="connection"><i :class="{online:connected}"></i><span>{{connected?'API 可连接':'API 未连接'}}</span><small>v0.2</small></div><div class="sidebar-foot">SMART CONTRACT AUDIT</div></div></aside>
<div class="main-shell"><header class="topbar"><div class="breadcrumb"><button class="icon-button mobile-toggle" aria-label="打开导航" :aria-expanded="mobile" @click="mobile=true"><Menu :size="20"/></button><PanelLeftClose class="desktop-mark" :size="18"/><span class="breadcrumb-root">工作空间</span><span class="slash">/</span><strong>{{route.meta.title}}</strong></div><div class="topbar-right"><span class="edition">Extension</span><span class="top-description">智能合约审计实验平台</span><span class="team-avatar" title="本地研究工作空间">SC</span></div></header><main id="main-content"><RouterView v-slot="{Component}"><KeepAlive><component :is="Component"/></KeepAlive></RouterView></main><footer class="global-footer"><span>SmartContract-Audit<span class="footer-sep">/</span>独立检测 · 真实实验 · 修复验证</span><span>RESEARCH, WITH EVIDENCE</span></footer></div>
</div></NMessageProvider></NConfigProvider></template>
