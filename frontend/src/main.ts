import {createApp} from 'vue'
import {createRouter,createWebHashHistory} from 'vue-router'
import App from './App.vue'
import './style.css'
const router=createRouter({history:createWebHashHistory(),scrollBehavior(to,from,saved){return to.path===from.path?false:saved||{top:0}},routes:[{path:'/',redirect:'/audit'},{path:'/audit',component:()=>import('./views/Audit.vue'),meta:{title:'合约审计'}},{path:'/results',component:()=>import('./views/Results.vue'),meta:{title:'实验结果'}},{path:'/repair',component:()=>import('./views/Repair.vue'),meta:{title:'AI 辅助修复'}},{path:'/cases',component:()=>import('./views/Cases.vue'),meta:{title:'漏洞案例'}},{path:'/:pathMatch(.*)*',redirect:'/audit'}]})
createApp(App).use(router).mount('#app')
