<script setup lang="ts">
import { onMounted, onUnmounted } from 'vue'
import { useRoute } from 'vue-router'
import { NConfigProvider, NMessageProvider, zhCN, dateZhCN } from 'naive-ui'
import CommandPalette from './components/CommandPalette.vue'
import WorkspaceNavbar from './components/WorkspaceNavbar.vue'
import { useTheme } from './composables/useTheme'
import { useHealth } from './composables/useHealth'

const route = useRoute()
const { naiveTheme, themeOverrides } = useTheme()
const { retain, release } = useHealth()

onMounted(retain)
onUnmounted(release)
</script>

<template>
  <NConfigProvider
    :theme="naiveTheme"
    :theme-overrides="themeOverrides"
    :locale="zhCN"
    :date-locale="dateZhCN"
  >
    <NMessageProvider>
      <CommandPalette />
      <!-- 全局 2.5% 胶片颗粒噪点层 -->
      <div class="film-grain" aria-hidden="true" />

      <template v-if="route.meta.layout === 'portal'">
        <RouterView />
      </template>

      <div
        v-else
        class="workspace-shell"
        :class="{
          'audit-shell': [
            '/audit',
            '/repair',
            '/manual-repair',
            '/experiments',
          ].includes(route.path),
        }"
      >
        <WorkspaceNavbar />
        <main id="main-content" class="workspace-main">
          <RouterView v-slot="{ Component }">
            <KeepAlive :exclude="['Home']">
              <component :is="Component" />
            </KeepAlive>
          </RouterView>
        </main>
        <footer
          v-if="
            !['/audit', '/repair', '/manual-repair', '/experiments'].includes(
              route.path,
            )
          "
          class="workspace-footer"
        >
          <div class="workspace-footer-inner">
            <span>SOLBIT · Solidity 智能合约安全审计与 AI 自动修复平台</span>
            <span class="mono-num"
              >RULES · SLITHER · LLM TRIAGE · FOUNDRY VERIFICATION</span
            >
          </div>
        </footer>
      </div>
    </NMessageProvider>
  </NConfigProvider>
</template>
