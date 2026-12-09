<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useMessage } from 'naive-ui'
import { useFullscreen } from '../composables/useFullscreen'
import { Search, X, CornerDownLeft } from 'lucide-vue-next'
import { useTheme } from '../composables/useTheme'
import {
  useCommandPalette,
  type PaletteCommand,
} from '../composables/useCommandPalette'

const { open, auditCommands, toggle } = useCommandPalette()
const {
  isFullscreen,
  supported,
  fullscreenError,
  syncFullscreen,
  toggleFullscreen,
} = useFullscreen()
const message = useMessage()
watch(fullscreenError, (value) => {
  if (value) message.warning(value)
})
const { isDark, toggleTheme } = useTheme()
const route = useRoute()
const router = useRouter()
const query = ref('')
const activeIndex = ref(0)
const input = ref<HTMLInputElement>()
const panel = ref<HTMLElement>()
let previousFocus: HTMLElement | null = null
let previousOverflow = ''
let appWasInert = false
const commands = computed<PaletteCommand[]>(() => [
  ...[
    ['/audit', '前往合约审计', 'audit heyue shenji'],
    ['/repair', '前往 AI 修复', 'repair ai xiufu'],
    ['/manual-repair', '前往案例对照', 'reference cases anli duzhao'],
    ['/experiments', '前往引擎评测', 'experiments benchmarks pingce'],
    ['/', '返回 SOLBIT 首页', 'home shouye solbit'],
  ].map(([path, label, keywords]) => ({
    id: path!,
    label: label!,
    keywords,
    detail: '页面跳转',
    action: () => router.push(path!),
  })),
  {
    id: 'theme',
    label: isDark.value ? '切换为亮色主题' : '切换为暖黑曜石暗色主题',
    keywords: 'theme dark light zhuti 主题',
    detail: '外观',
    action: toggleTheme,
  },
  {
    id: 'fullscreen',
    label: isFullscreen.value ? '退出全屏' : '进入全屏',
    keywords: 'fullscreen quanping 全屏',
    detail: 'F',
    disabled: !supported.value,
    action: toggleFullscreen,
  },
  ...(route.path === '/audit' ? auditCommands.value : []),
])
function matches(text: string, search: string) {
  let i = 0
  for (const char of text.toLowerCase()) if (char === search[i]) i++
  return i === search.length
}
const filtered = computed(() => {
  const search = query.value.toLowerCase().replace(/\s+/g, '')
  return commands.value.filter(
    (c) => !search || matches(`${c.label}${c.keywords || ''}`, search),
  )
})
watch(query, () => {
  activeIndex.value = 0
})
watch(filtered, () => {
  if (activeIndex.value >= filtered.value.length) activeIndex.value = 0
})
function restoreBackground() {
  document.body.style.overflow = previousOverflow
  if (!appWasInert) document.getElementById('app')?.removeAttribute('inert')
}
watch(open, async (value) => {
  if (value) {
    previousFocus = document.activeElement as HTMLElement
    previousOverflow = document.body.style.overflow
    appWasInert = document.getElementById('app')?.hasAttribute('inert') || false
    document.body.style.overflow = 'hidden'
    document.getElementById('app')?.setAttribute('inert', '')
    query.value = ''
    activeIndex.value = 0
    await nextTick()
    input.value?.focus()
  } else {
    restoreBackground()
    await nextTick()
    if (previousFocus?.isConnected) previousFocus.focus({ preventScroll: true })
  }
})
async function execute(command?: PaletteCommand) {
  if (!open.value || !command || command.disabled) return
  open.value = false
  await command.action()
}
async function move(direction: number) {
  if (!filtered.value.length) return
  let index = activeIndex.value
  for (let i = 0; i < filtered.value.length; i++) {
    index = (index + direction + filtered.value.length) % filtered.value.length
    if (!filtered.value[index]?.disabled) break
  }
  activeIndex.value = index
  await nextTick()
  panel.value
    ?.querySelector(`[data-command-index="${index}"]`)
    ?.scrollIntoView({ block: 'nearest' })
}
function keydown(event: KeyboardEvent) {
  if (event.isComposing) return
  if (event.key === 'Escape') {
    event.preventDefault()
    event.stopPropagation()
    open.value = false
  } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault()
    move(event.key === 'ArrowDown' ? 1 : -1)
  } else if (event.key === 'Enter' && event.target === input.value) {
    event.preventDefault()
    execute(filtered.value[activeIndex.value])
  } else if (event.key === 'Tab') {
    const targets = panel.value?.querySelectorAll<HTMLElement>(
      'input, button[data-close]',
    )
    if (!targets?.length) return
    event.preventDefault()
    ;(document.activeElement === targets[0] ? targets[1] : targets[0])?.focus()
  }
}
function shortcut(event: KeyboardEvent) {
  if (event.isComposing || event.defaultPrevented) return
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault()
    if (!event.repeat) toggle()
    return
  }
  if (
    event.key.toLowerCase() !== 'f' ||
    event.repeat ||
    event.ctrlKey ||
    event.metaKey ||
    event.altKey ||
    event.shiftKey ||
    open.value
  )
    return
  const target = event.target
  if (
    target instanceof Element &&
    target.closest(
      'input, textarea, select, [contenteditable]:not([contenteditable="false"]), [role="textbox"], [role="combobox"]',
    )
  )
    return
  event.preventDefault()
  void toggleFullscreen()
}
onMounted(() => {
  window.addEventListener('keydown', shortcut)
  document.addEventListener('fullscreenchange', syncFullscreen)
  syncFullscreen()
})
onUnmounted(() => {
  window.removeEventListener('keydown', shortcut)
  document.removeEventListener('fullscreenchange', syncFullscreen)
  if (open.value) restoreBackground()
})
</script>

<template>
  <Teleport to="body">
    <Transition name="command">
      <div v-if="open" class="command-backdrop" @click.self="open = false">
        <section
          ref="panel"
          class="command-panel"
          role="dialog"
          aria-modal="true"
          aria-label="SOLBIT 快捷命令"
          @keydown="keydown"
        >
          <div class="command-search">
            <Search :size="17" /><input
              ref="input"
              v-model="query"
              type="text"
              role="combobox"
              aria-label="搜索命令"
              aria-autocomplete="list"
              aria-controls="solbit-command-list"
              :aria-expanded="true"
              :aria-activedescendant="
                filtered.length ? `solbit-command-${activeIndex}` : undefined
              "
              placeholder="搜索页面、操作或样本合约…"
              autocomplete="off"
            /><button
              data-close
              type="button"
              class="command-close"
              aria-label="关闭命令面板"
              @click="open = false"
            >
              <X :size="16" />
            </button>
          </div>
          <div
            id="solbit-command-list"
            class="command-list"
            role="listbox"
            aria-label="可用命令"
          >
            <button
              v-for="(command, i) in filtered"
              :id="`solbit-command-${i}`"
              :key="command.id"
              type="button"
              role="option"
              :aria-selected="activeIndex === i"
              :data-command-index="i"
              :disabled="command.disabled"
              :tabindex="-1"
              :class="{ selected: activeIndex === i }"
              @mouseenter="activeIndex = i"
              @click="execute(command)"
            >
              <span>{{ command.label }}</span><small>{{
                command.disabled ? '当前不可用' : command.detail
              }}</small
              ><CornerDownLeft v-if="activeIndex === i" :size="12" />
            </button>
            <p v-if="!filtered.length" class="command-empty">没有匹配的命令</p>
          </div>
          <div class="command-footer mono-num">
            <span>↑ ↓ 选择 · Enter 执行</span><span>Esc 关闭</span>
          </div>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.command-backdrop {
  position: fixed;
  inset: 0;
  z-index: 2200;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px 16px;
  background: rgba(5, 3, 3, 0.5);
  backdrop-filter: blur(5px);
}
.command-panel {
  width: 560px;
  max-width: 100%;
  border-radius: 8px;
  border: 1px solid var(--border-subtle);
  background: color-mix(in srgb, var(--bg-panel-solid) 94%, transparent);
  backdrop-filter: blur(24px);
  color: var(--text-primary);
  overflow: hidden;
  box-shadow: 0 24px 80px rgba(0, 0, 0, 0.25);
}
.command-search {
  height: 52px;
  padding: 0 16px;
  display: flex;
  align-items: center;
  gap: 12px;
  border-bottom: 1px solid var(--border-subtle);
  color: var(--text-muted);
}
.command-search input {
  flex: 1;
  width: 0;
  border: 0;
  outline: 0;
  background: transparent;
  color: var(--text-primary);
  font-size: 13px;
}
.command-search input::placeholder {
  color: var(--text-muted);
}
.command-close {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text-muted);
}
.command-list {
  padding: 6px;
  max-height: min(400px, 55dvh);
  overflow: auto;
}
.command-list button {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 12px;
  border: 0;
  border-radius: 6px;
  padding: 11px 12px;
  text-align: left;
  background: transparent;
  color: var(--text-secondary);
  font-size: 12px;
}
.command-list button.selected {
  background: var(--bg-selected);
  color: var(--text-primary);
}
.command-list button:disabled {
  opacity: 0.4;
}
.command-list small {
  margin-left: auto;
  font-family: var(--font-mono);
  font-size: 9px;
  color: var(--text-muted);
  flex-shrink: 0;
}
.command-list svg {
  flex-shrink: 0;
}
.command-empty {
  padding: 32px 16px;
  text-align: center;
  color: var(--text-muted);
  font-size: 12px;
}
.command-footer {
  display: flex;
  justify-content: space-between;
  border-top: 1px solid var(--border-subtle);
  padding: 10px 16px;
  color: var(--text-muted);
  font-size: 9px;
}
.command-enter-active,
.command-leave-active {
  transition: opacity 200ms var(--motion-ease);
}
.command-enter-active .command-panel,
.command-leave-active .command-panel {
  transition: transform 200ms var(--motion-ease);
}
.command-enter-from,
.command-leave-to {
  opacity: 0;
}
.command-enter-from .command-panel,
.command-leave-to .command-panel {
  transform: translateY(-6px);
}
@media (prefers-reduced-motion: reduce) {
  .command-enter-active,
  .command-leave-active,
  .command-enter-active .command-panel,
  .command-leave-active .command-panel {
    transition: none;
  }
}
</style>
