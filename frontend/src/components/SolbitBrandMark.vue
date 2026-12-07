<script setup lang="ts">
withDefaults(
  defineProps<{
    size?: number
    tone?: 'light' | 'accent'
  }>(),
  {
    size: 28,
    tone: 'light',
  },
)
</script>

<template>
  <svg
    class="solbit-brand-mark"
    :class="`tone-${tone}`"
    :width="size"
    :height="size"
    viewBox="0 0 32 32"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    aria-hidden="true"
  >
    <circle v-if="tone === 'light'" cx="16" cy="16" r="15" fill="#FFFFFF" />
    <circle v-else cx="16" cy="16" r="15" fill="url(#solbitBrandGrad)" />
    <path d="M12.5 10L22.5 16L12.5 22V10Z" :fill="tone === 'light' ? '#0E0606' : '#FFFFFF'" />
    <defs>
      <linearGradient id="solbitBrandGrad" x1="3" y1="3" x2="29" y2="29" gradientUnits="userSpaceOnUse">
        <stop stop-color="#F27D3D" />
        <stop offset="1" stop-color="#E85A2A" />
      </linearGradient>
    </defs>
  </svg>
</template>

<style scoped>
.solbit-brand-mark {
  display: block;
  flex-shrink: 0;
}
</style>
