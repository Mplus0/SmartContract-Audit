<script setup lang="ts">
import { ref } from 'vue'
import { useRoute } from 'vue-router'
import { Sun, Moon, Menu, X, Maximize2, Minimize2 } from 'lucide-vue-next'
import { useCommandPalette } from '../composables/useCommandPalette'
import SolbitBrandMark from './SolbitBrandMark.vue'
import { useTheme } from '../composables/useTheme'
import { useFullscreen } from '../composables/useFullscreen'
import { useHealth } from '../composables/useHealth'

const { toggle: toggleCommands } = useCommandPalette()
const route = useRoute()
const { isDark, toggleTheme } = useTheme()
const { online, checked } = useHealth()
const {
  isFullscreen,
  supported,
  pending: fullscreenPending,
  toggleFullscreen,
} = useFullscreen()
const mobileOpen = ref(false)

const navItems = [
  { path: '/audit', label: '合约审计', en: 'AUDIT' },
  { path: '/repair', label: 'AI 修复', en: 'REPAIR' },
  { path: '/manual-repair', label: '案例对照', en: 'CASES' },
  { path: '/experiments', label: '引擎评测', en: 'BENCHMARKS' },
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
          <span class="mono-num">{{
            online
              ? 'Multi-Engine Online'
              : checked
                ? 'Engine Offline'
                : 'Connecting'
          }}</span>
        </div>

        <button
          class="command-shortcut mono-num"
          type="button"
          aria-label="打开快捷命令面板"
          title="快捷命令 ⌘K / Ctrl+K"
          @click="toggleCommands"
        >
          ⌘K
        </button>
        <button
          class="ws-theme-btn"
          type="button"
          :aria-label="isFullscreen ? '退出全屏' : '进入全屏'"
          :title="
            supported
              ? isFullscreen
                ? '退出全屏 (F / Esc)'
                : '进入全屏 (F)'
              : '当前浏览器不支持网页全屏'
          "
          aria-keyshortcuts="F"
          :aria-pressed="isFullscreen"
          :disabled="!supported || fullscreenPending"
          @click="toggleFullscreen"
        >
          <Minimize2 v-if="isFullscreen" :size="15" /><Maximize2
            v-else
            :size="15"
          />
        </button>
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
  height: 52px;
  background: var(--nav-bg);
  backdrop-filter: blur(20px) saturate(130%);
  -webkit-backdrop-filter: blur(20px) saturate(130%);
  border-bottom: 1px solid var(--border-subtle);
}

.ws-navbar-inner {
  max-width: none;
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
  border-radius: 6px;
  transition: background-color 0.16s var(--motion-ease);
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
  align-items: stretch;
  align-self: stretch;
  gap: 24px;
}
.ws-nav-link {
  position: relative;
  display: flex;
  align-items: center;
  padding: 0 2px;
  font-size: 12px;
  white-space: nowrap;
  color: var(--text-muted);
}
.ws-nav-link:hover {
  color: var(--text-primary);
}
.ws-nav-link.active {
  color: var(--text-primary);
}
.ws-nav-link.active::after {
  content: '';
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  height: 2px;
  background: #e85a2a;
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
  border-radius: 6px;
  border: 0;
  background: transparent;
  font-size: 10px;
  color: var(--text-muted);
}

.ws-health-pill.online {
  color: var(--sem-emerald);
}

.ws-health-pill.offline {
  color: var(--sem-rose);
}

.ws-health-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
}

.ws-health-pill.online .ws-health-dot {
  box-shadow: 0 0 8px currentColor;
}

.ws-theme-btn,
.ws-mobile-btn {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 6px;
  border: 0;
  background: transparent;
  color: var(--text-secondary);
  transition:
    border-color 0.15s var(--motion-ease),
    color 0.15s var(--motion-ease),
    background-color 0.15s var(--motion-ease);
}

.ws-theme-btn:hover,
.ws-mobile-btn:hover {
  background: var(--bg-hover);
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

@media (max-width: 760px) {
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
