<script setup lang="ts">
import { ref } from 'vue'
import { useRoute } from 'vue-router'
import { Sun, Moon, Menu, X, ScanLine, Wrench, BookCheck, BarChart3 } from 'lucide-vue-next'
import SolbitBrandMark from './SolbitBrandMark.vue'
import { useTheme } from '../composables/useTheme'
import { useHealth } from '../composables/useHealth'

const route = useRoute()
const { isDark, toggleTheme } = useTheme()
const { online, checked } = useHealth()
const mobileOpen = ref(false)

const navItems = [
  { path: '/audit', label: '合约审计', en: 'AUDIT', icon: ScanLine },
  { path: '/repair', label: 'AI 辅助修复', en: 'REPAIR', icon: Wrench },
  { path: '/manual-repair', label: '案例对照库', en: 'CASES', icon: BookCheck },
  { path: '/experiments', label: '引擎评测', en: 'BENCHMARKS', icon: BarChart3 },
]
</script>

<template>
  <header class="ws-navbar">
    <div class="ws-navbar-inner">
      <div class="ws-nav-left">
        <RouterLink to="/" class="ws-brand" title="返回 SOLBIT 门户首页">
          <SolbitBrandMark :size="26" tone="accent" />
          <span class="ws-brand-copy">
            <strong>SOLBIT</strong>
            <small>SECURITY STUDIO</small>
          </span>
        </RouterLink>
      </div>

      <nav class="ws-nav-links" aria-label="工作台导航">
        <RouterLink
          v-for="item in navItems"
          :key="item.path"
          :to="item.path"
          class="ws-nav-link"
          :class="{ active: route.path === item.path }"
        >
          <component :is="item.icon" :size="15" />
          <span>{{ item.label }}</span>
        </RouterLink>
      </nav>

      <div class="ws-nav-right">
        <div
          class="ws-health-pill"
          :class="{ online, offline: checked && !online }"
          :title="online ? '后端引擎在线' : '后端引擎离线或不可达'"
        >
          <span class="ws-health-dot" />
          <span class="mono-num">{{ online ? 'ENGINE ONLINE' : checked ? 'OFFLINE' : 'PROBING' }}</span>
        </div>

        <button
          class="ws-theme-btn"
          type="button"
          :aria-label="isDark ? '切换为亮色模式' : '切换为暖调黑曜石模式'"
          :title="isDark ? '切换为暖象牙亮色模式' : '切换为暖调黑曜石暗色模式'"
          @click="toggleTheme"
        >
          <Sun v-if="isDark" :size="15" />
          <Moon v-else :size="15" />
        </button>

        <button
          class="ws-mobile-btn"
          type="button"
          aria-label="切换导航菜单"
          :aria-expanded="mobileOpen"
          @click="mobileOpen = !mobileOpen"
        >
          <X v-if="mobileOpen" :size="18" />
          <Menu v-else :size="18" />
        </button>
      </div>
    </div>

    <div v-if="mobileOpen" class="ws-mobile-drawer">
      <RouterLink
        v-for="item in navItems"
        :key="item.path"
        :to="item.path"
        class="ws-mobile-link"
        :class="{ active: route.path === item.path }"
        @click="mobileOpen = false"
      >
        <component :is="item.icon" :size="16" />
        <span>{{ item.label }}</span>
        <small class="mono-num">{{ item.en }}</small>
      </RouterLink>
    </div>
  </header>
</template>

<style scoped>
.ws-navbar {
  position: sticky;
  top: 0;
  z-index: 40;
  height: 56px;
  background: var(--nav-bg);
  backdrop-filter: blur(20px) saturate(130%);
  -webkit-backdrop-filter: blur(20px) saturate(130%);
  border-bottom: 1px solid var(--border-subtle);
}

.ws-navbar-inner {
  max-width: 1680px;
  margin: 0 auto;
  height: 100%;
  padding: 0 28px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.ws-nav-left {
  display: flex;
  align-items: center;
  flex-shrink: 0;
}

.ws-brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  padding: 5px 10px 5px 5px;
  border-radius: 999px;
  transition: background-color 0.16s ease;
}

.ws-brand:hover {
  background: var(--bg-elevated);
}

.ws-brand-copy {
  display: flex;
  flex-direction: column;
  line-height: 1.05;
}

.ws-brand-copy strong {
  font-family: var(--font-display);
  font-size: 14px;
  font-weight: 800;
  letter-spacing: 0.08em;
  color: var(--text-primary);
}

.ws-brand-copy small {
  font-family: var(--font-mono);
  font-size: 9px;
  letter-spacing: 0.14em;
  color: var(--brand-light);
  margin-top: 2px;
}

.ws-nav-links {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 4px;
  border-radius: 999px;
  background: var(--bg-elevated);
  border: 1px solid var(--border-subtle);
}

.ws-nav-link {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 6px 14px;
  border-radius: 999px;
  font-size: 12.5px;
  font-weight: 400;
  color: var(--text-secondary);
  transition: color 0.16s ease, background-color 0.16s ease;
  white-space: nowrap;
}

.ws-nav-link:hover {
  color: var(--text-primary);
}

.ws-nav-link.active {
  color: #ffffff;
  font-weight: 500;
  background: linear-gradient(135deg, var(--brand-light), var(--brand));
  box-shadow: 0 4px 16px rgba(232, 90, 42, 0.28);
}

.ws-nav-right {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}

.ws-health-pill {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 30px;
  padding: 0 12px;
  border-radius: 999px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  font-size: 11px;
  color: var(--text-muted);
}

.ws-health-pill.online {
  color: var(--sem-emerald);
  border-color: rgba(52, 211, 153, 0.28);
}

.ws-health-pill.offline {
  color: var(--sem-rose);
  border-color: rgba(244, 63, 94, 0.32);
}

.ws-health-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
}

.ws-health-pill.online .ws-health-dot {
  box-shadow: 0 0 8px currentColor;
  animation: solbit-pulse 2s ease-in-out infinite;
}

.ws-theme-btn,
.ws-mobile-btn {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 50%;
  border: 1px solid var(--border-subtle);
  background: var(--bg-elevated);
  color: var(--text-secondary);
  transition: border-color 0.14s ease, color 0.14s ease, background-color 0.14s ease;
}

.ws-theme-btn:hover,
.ws-mobile-btn:hover {
  border-color: var(--brand);
  color: var(--text-primary);
}

.ws-mobile-btn {
  display: none;
}

.ws-mobile-drawer {
  display: none;
  flex-direction: column;
  padding: 10px 16px 16px;
  background: var(--bg-panel-solid);
  border-bottom: 1px solid var(--border-subtle);
  gap: 4px;
}

.ws-mobile-link {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  border-radius: 10px;
  color: var(--text-secondary);
  font-size: 13px;
}

.ws-mobile-link small {
  margin-left: auto;
  font-size: 10px;
  color: var(--text-muted);
}

.ws-mobile-link.active {
  background: var(--brand-soft);
  color: var(--text-primary);
  font-weight: 600;
}

@media (max-width: 960px) {
  .ws-navbar-inner {
    padding: 0 16px;
  }
  .ws-nav-links {
    display: none;
  }
  .ws-mobile-btn {
    display: grid;
  }
  .ws-mobile-drawer {
    display: flex;
  }
}

@media (max-width: 520px) {
  .ws-health-pill span:last-child {
    display: none;
  }
}
</style>
