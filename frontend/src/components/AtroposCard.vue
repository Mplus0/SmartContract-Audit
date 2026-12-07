<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import Atropos, { type AtroposInstance } from 'atropos'
import 'atropos/css'

const props = withDefaults(
  defineProps<{
    rotateXMax?: number
    rotateYMax?: number
    highlight?: boolean
  }>(),
  {
    rotateXMax: 12,
    rotateYMax: 12,
    highlight: true,
  },
)

const el = ref<HTMLElement>()
let instance: AtroposInstance | null = null

onMounted(() => {
  if (!el.value) return
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
  instance = Atropos({
    el: el.value,
    activeOffset: 24,
    shadow: false,
    highlight: props.highlight,
    rotateXMax: props.rotateXMax,
    rotateYMax: props.rotateYMax,
    duration: 240,
  })
})

onBeforeUnmount(() => {
  instance?.destroy()
  instance = null
})
</script>

<template>
  <div ref="el" class="atropos solbit-atropos">
    <div class="atropos-scale">
      <div class="atropos-rotate">
        <div class="atropos-inner">
          <slot />
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.solbit-atropos,
.solbit-atropos .atropos-scale,
.solbit-atropos .atropos-rotate,
.solbit-atropos .atropos-inner {
  width: 100%;
  height: 100%;
}

.solbit-atropos .atropos-inner {
  overflow: visible;
}
</style>
