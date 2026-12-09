<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import SolbitBrandMark from '../components/SolbitBrandMark.vue'
import { useHealth } from '../composables/useHealth'

defineOptions({ name: 'Home' })

// 居中羽化主图路径（放置于 frontend/public/hero-visual.jpg）
const HERO_IMAGE_SRC = '/hero-visual.jpg'

// GitHub 仓库与两位同学头像配置（若在 frontend/public/ 下放置 avatar-1.jpg 与 avatar-2.jpg 会优先加载）
const GITHUB_URL = 'https://github.com/Mplus0/SmartContract-Audit'
const TEAM_MEMBERS = [
  {
    name: 'Mplus0',
    initials: 'M',
    localSrc: '/avatar-1.jpg',
    githubAvatar: 'https://github.com/Mplus0.png?size=120',
    profileUrl: 'https://github.com/Mplus0',
  },
  {
    name: 'hesper941-ops',
    initials: 'H',
    localSrc: '/avatar-2.jpg',
    githubAvatar: 'https://github.com/hesper941-ops.png?size=120',
    profileUrl: 'https://github.com/hesper941-ops',
  },
]

const { online, checked } = useHealth()
const stage = ref<HTMLElement>()
const imgError = ref(false)
const avatarStage = ref<('local' | 'github' | 'initials')[]>(['local', 'local'])

function onAvatarError(idx: number) {
  const cur = avatarStage.value[idx]
  if (cur === 'local') {
    avatarStage.value[idx] = 'github'
  } else if (cur === 'github') {
    avatarStage.value[idx] = 'initials'
  }
}

const navLinks = [
  { label: '合约审计', to: '/audit' },
  { label: 'AI 修复', to: '/repair' },
  { label: '案例对照', to: '/manual-repair' },
  { label: '引擎评测', to: '/experiments' },
]

let rafId = 0
let targetX = 0.52
let targetY = 0.36
let curX = 0.52
let curY = 0.36
let targetPxX = 640
let targetPxY = 300
let curPxX = 640
let curPxY = 300
let reducedMotion = false

function applyVars() {
  const el = stage.value
  if (!el) return
  const dx = curX - 0.5
  const dy = curY - 0.5
  const px = -dx * 20
  const py = -dy * 18

  el.style.setProperty('--mx', `${curPxX.toFixed(1)}px`)
  el.style.setProperty('--my', `${curPxY.toFixed(1)}px`)
  el.style.setProperty('--nx', curX.toFixed(4))
  el.style.setProperty('--ny', curY.toFixed(4))
  el.style.setProperty('--px', `${px.toFixed(2)}px`)
  el.style.setProperty('--py', `${py.toFixed(2)}px`)
}

function tick() {
  const lerp = 0.1
  curX += (targetX - curX) * lerp
  curY += (targetY - curY) * lerp
  curPxX += (targetPxX - curPxX) * lerp
  curPxY += (targetPxY - curPxY) * lerp
  applyVars()

  if (
    Math.abs(targetX - curX) > 0.0005 ||
    Math.abs(targetY - curY) > 0.0005 ||
    Math.abs(targetPxX - curPxX) > 0.25 ||
    Math.abs(targetPxY - curPxY) > 0.25
  ) {
    rafId = requestAnimationFrame(tick)
  } else {
    rafId = 0
  }
}

function onPointerMove(e: MouseEvent) {
  if (reducedMotion || !stage.value) return
  const rect = stage.value.getBoundingClientRect()
  if (!rect.width || !rect.height) return
  targetPxX = e.clientX - rect.left
  targetPxY = e.clientY - rect.top
  targetX = Math.max(0, Math.min(1, targetPxX / rect.width))
  targetY = Math.max(0, Math.min(1, targetPxY / rect.height))
  if (!rafId) {
    rafId = requestAnimationFrame(tick)
  }
}

onMounted(() => {
  reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (stage.value) {
    const rect = stage.value.getBoundingClientRect()
    targetPxX = curPxX = rect.width * 0.54
    targetPxY = curPxY = rect.height * 0.34
  }
  applyVars()
  window.addEventListener('mousemove', onPointerMove, { passive: true })
})

onUnmounted(() => {
  window.removeEventListener('mousemove', onPointerMove)
  if (rafId) {
    cancelAnimationFrame(rafId)
    rafId = 0
  }
})
</script>

<template>
  <div ref="stage" class="cine-stage">
    <!-- 电影级对角线暖橙至暖调黑曜石背景 + 鼠标追踪暖金色光晕 -->
    <div class="cine-bg-base" aria-hidden="true" />
    <div class="cine-bg-cursor-glow" aria-hidden="true" />

    <!-- 视觉绝对中心：巨型纯白 SOLBIT 大字 × 雾面羽化主图穿插融合 -->
    <div class="cine-centerpiece" aria-hidden="true">
      <!-- 底层：横跨视口约 78% 的纯白大字 -->
      <div class="cine-word-base">SOLBIT</div>

      <!-- 覆盖融合层：居中径向羽化主图（带反向轻柔视差与暖橙调色） -->
      <div class="cine-hero-veil">
        <img
          v-if="!imgError"
          :src="HERO_IMAGE_SRC"
          alt=""
          class="cine-hero-img"
          @error="imgError = true"
        />
        <div v-else class="cine-hero-fallback" />
        <div class="cine-hero-warmth" />
      </div>

      <!-- 极微弱顶层白字幽影，强化“雾面半隐穿插感” -->
      <div class="cine-word-ghost">SOLBIT</div>
    </div>

    <!-- 主内容框架 -->
    <div class="cine-shell">
      <!-- 顶部全透明极简导航条 -->
      <header class="cine-topbar">
        <div class="cine-top-left">
          <RouterLink to="/" class="cine-brand">
            <SolbitBrandMark :size="26" tone="light" />
            <span>SOLBIT</span>
          </RouterLink>

          <nav class="cine-nav" aria-label="主导航">
            <RouterLink v-for="item in navLinks" :key="item.to" :to="item.to" class="cine-nav-link">
              {{ item.label }}
            </RouterLink>
          </nav>
        </div>

        <RouterLink to="/audit" class="cine-cta-pill">
          <span>Start Audit</span>
        </RouterLink>
      </header>

      <!-- 上中层：左上角两位同学头像 + 实时状态 + GitHub 链接 | 右上角杂志感英文宣言 -->
      <div class="cine-upper-row">
        <section class="cine-status-cluster" aria-label="开发成员与项目仓库">
          <div class="team-avatars">
            <a
              v-for="(member, idx) in TEAM_MEMBERS"
              :key="member.name"
              :href="member.profileUrl"
              target="_blank"
              rel="noopener noreferrer"
              class="avatar-ring"
              :title="member.name"
            >
              <img
                v-if="avatarStage[idx] !== 'initials'"
                :src="avatarStage[idx] === 'local' ? member.localSrc : member.githubAvatar"
                :alt="member.name"
                class="avatar-img"
                @error="onAvatarError(idx)"
              />
              <span v-else class="avatar-initials">{{ member.initials }}</span>
            </a>
          </div>

          <div class="status-line">
            <span class="status-dot" :class="{ online, offline: checked && !online }" />
            <span>
              {{
                online
                  ? 'Multi-Engine Online'
                  : checked
                    ? 'Engine Offline'
                    : 'Probing Engines...'
              }}
            </span>
          </div>

          <a
            :href="GITHUB_URL"
            target="_blank"
            rel="noopener noreferrer"
            class="github-repo-link mono-num"
          >
            <svg class="github-icon" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <path d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.53 1.032 1.53 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0 1 12 6.844a9.59 9.59 0 0 1 2.504.337c1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.02 10.02 0 0 0 22 12.017C22 6.484 17.522 2 12 2Z" />
            </svg>
            <span>Mplus0/SmartContract-Audit</span>
            <span class="github-arrow" aria-hidden="true">↗</span>
          </a>
        </section>

        <aside class="cine-manifesto" aria-label="系统定位">
          <div class="manifesto-kicker">ENGINEERED FOR SECURITY</div>
          <p class="manifesto-copy">
            Multi-engine smart contract auditing,<br />
            LLM alert triage, and Foundry-verified<br />
            AI repair — built in one closed loop.
          </p>
        </aside>
      </div>

      <!-- 底部主标语 -->
      <footer class="cine-bottom-row">
        <section class="cine-headline-block">
          <h1 class="cine-headline">
            Securing Smart<br />
            Contracts With<br />
            Precision
          </h1>
          <p class="cine-subcopy">
            Static AST rules, Slither dataflow, LLM triage &amp; Foundry<br />
            regression testing united in one verifiable workflow.
          </p>
        </section>
      </footer>
    </div>
  </div>
</template>

<style scoped>
.cine-stage {
  --mx: 54%;
  --my: 34%;
  --nx: 0.54;
  --ny: 0.34;
  --px: 0px;
  --py: 0px;
  position: relative;
  height: 100dvh;
  width: 100%;
  overflow: hidden;
  background-color: #0E0606;
  color: #FFFFFF;
}

/* 对角线暖橙至暖调黑曜石大气渐变 */
.cine-bg-base {
  position: absolute;
  inset: 0;
  pointer-events: none;
  background:
    radial-gradient(62% 56% at 62% 10%, rgba(242, 125, 61, 0.92) 0%, rgba(232, 90, 42, 0.78) 32%, rgba(122, 30, 21, 0.56) 64%, transparent 100%),
    radial-gradient(56% 52% at 16% 18%, rgba(232, 90, 42, 0.58) 0%, rgba(122, 30, 21, 0.44) 48%, transparent 88%),
    radial-gradient(85% 65% at 50% 52%, rgba(61, 14, 11, 0.85) 0%, rgba(22, 11, 10, 0.96) 65%, #0E0606 100%);
}

/* 跟随鼠标的柔和暖金色径向光晕 */
.cine-bg-cursor-glow {
  position: absolute;
  inset: 0;
  pointer-events: none;
  background: radial-gradient(
    520px circle at var(--mx) var(--my),
    rgba(255, 198, 138, 0.24) 0%,
    rgba(242, 125, 61, 0.14) 34%,
    transparent 74%
  );
  mix-blend-mode: screen;
}

/* 视觉绝对中心：大字 × 羽化主图 */
.cine-centerpiece {
  position: absolute;
  inset: 0;
  z-index: 1;
  display: grid;
  place-items: center;
  pointer-events: none;
}

.cine-word-base,
.cine-word-ghost {
  grid-area: 1 / 1;
  font-family: var(--font-display);
  font-weight: 900;
  font-size: clamp(92px, 16.4vw, 248px);
  line-height: 0.9;
  letter-spacing: -0.04em;
  color: #FFFFFF;
  text-align: center;
  white-space: nowrap;
  user-select: none;
}

.cine-word-base {
  z-index: 1;
  text-shadow: 0 24px 64px rgba(14, 6, 6, 0.45);
}

.cine-word-ghost {
  z-index: 3;
  opacity: 0.14;
  mix-blend-mode: overlay;
}

.cine-hero-veil {
  grid-area: 1 / 1;
  position: relative;
  z-index: 2;
  width: clamp(300px, 40vw, 590px);
  height: clamp(320px, 68vh, 660px);
  transform: translate3d(var(--px), var(--py), 0);
  will-change: transform;
  -webkit-mask-image: radial-gradient(
    ellipse 68% 72% at 50% 48%,
    rgba(255, 255, 255, 0.96) 28%,
    rgba(255, 255, 255, 0.55) 60%,
    transparent 100%
  );
  mask-image: radial-gradient(
    ellipse 68% 72% at 50% 48%,
    rgba(255, 255, 255, 0.96) 28%,
    rgba(255, 255, 255, 0.55) 60%,
    transparent 100%
  );
}

.cine-hero-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: center 28%;
  filter: sepia(0.32) saturate(1.38) contrast(1.06) brightness(1.02);
  display: block;
}

.cine-hero-fallback {
  width: 100%;
  height: 100%;
  background: radial-gradient(
    circle at 46% 42%,
    rgba(255, 210, 160, 0.9) 0%,
    rgba(242, 125, 61, 0.68) 38%,
    rgba(122, 30, 21, 0.35) 72%,
    transparent 100%
  );
}

.cine-hero-warmth {
  position: absolute;
  inset: 0;
  pointer-events: none;
  background: radial-gradient(
    circle at calc(var(--nx) * 100%) calc(var(--ny) * 100%),
    rgba(255, 224, 178, 0.36) 0%,
    rgba(242, 125, 61, 0.16) 44%,
    transparent 76%
  );
  mix-blend-mode: screen;
}

/* 6 大结构前景内容容器 */
.cine-shell {
  position: relative;
  z-index: 4;
  height: 100%;
  max-width: 1560px;
  margin: 0 auto;
  padding: 26px 44px 34px;
  display: flex;
  flex-direction: column;
}

/* 顶部全透明极简导航条 */
.cine-topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  flex-wrap: wrap;
}

.cine-top-left {
  display: flex;
  align-items: center;
  gap: 44px;
  flex-wrap: wrap;
}

.cine-brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  font-family: var(--font-display);
  font-size: 17px;
  font-weight: 800;
  letter-spacing: 0.06em;
  color: #FFFFFF;
}

.cine-nav {
  display: flex;
  align-items: center;
  gap: 30px;
  flex-wrap: wrap;
}

.cine-nav-link {
  font-size: 15px;
  font-weight: 500;
  letter-spacing: 0.06em;
  color: rgba(255, 255, 255, 0.92);
  text-shadow: 0 1px 10px rgba(14, 6, 6, 0.45);
  transition: color 0.18s var(--motion-ease), transform 0.18s var(--motion-ease);
  white-space: nowrap;
}

.cine-nav-link:hover {
  color: #160B0A;
  text-shadow: none;
  transform: translateY(-1px);
}

.cine-cta-pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 38px;
  padding: 0 24px;
  border-radius: 999px;
  background: #160B0A;
  border: none;
  font-size: 13px;
  font-weight: 600;
  color: #FFFFFF;
  box-shadow: 0 10px 26px rgba(14, 6, 6, 0.38);
  transition: background-color 0.18s var(--motion-ease), color 0.18s var(--motion-ease), transform 0.18s var(--motion-ease);
  white-space: nowrap;
}

.cine-cta-pill:hover {
  background: #FFFFFF;
  color: #160B0A;
  transform: translateY(-1px);
}

/* 上中层：左上状态 + 右上宣言 */
.cine-upper-row {
  margin-top: 32px;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 24px;
}

.cine-status-cluster {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.team-avatars {
  display: flex;
  align-items: center;
  margin-bottom: 4px;
}

.avatar-ring {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  overflow: hidden;
  display: grid;
  place-items: center;
  background: rgba(22, 11, 10, 0.72);
  color: #FFFFFF;
  border: 2px solid rgba(255, 255, 255, 0.85);
  box-shadow: 0 8px 20px rgba(14, 6, 6, 0.42);
  transition: transform 0.18s var(--motion-ease), border-color 0.18s var(--motion-ease);
}

.avatar-ring + .avatar-ring {
  margin-left: -10px;
}

.avatar-ring:hover {
  transform: translateY(-2px);
  border-color: #FFFFFF;
  z-index: 2;
}

.avatar-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.avatar-initials {
  font-family: var(--font-display);
  font-size: 13px;
  font-weight: 800;
}

.status-line {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: 12px;
  font-weight: 500;
  color: rgba(255, 255, 255, 0.92);
}

.status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.5);
}

.status-dot.online {
  background: #34D399;
  box-shadow: 0 0 10px rgba(52, 211, 153, 0.85);
}

.status-dot.offline {
  background: #FB7185;
}

.github-repo-link {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 11.5px;
  color: rgba(255, 255, 255, 0.72);
  transition: color 0.16s var(--motion-ease), transform 0.16s var(--motion-ease);
  width: fit-content;
}

.github-repo-link:hover {
  color: #FFFFFF;
  transform: translateX(2px);
}

.github-icon {
  width: 14px;
  height: 14px;
  flex-shrink: 0;
}

.github-arrow {
  font-size: 11px;
  opacity: 0.8;
}

.cine-manifesto {
  text-align: right;
  max-width: 330px;
}

.manifesto-kicker {
  font-size: 10px;
  font-weight: 400;
  letter-spacing: 0.22em;
  color: rgba(255, 255, 255, 0.56);
  margin-bottom: 10px;
}

.manifesto-copy {
  font-size: 13px;
  font-weight: 300;
  line-height: 1.68;
  color: rgba(255, 255, 255, 0.8);
}

/* 底部左右分栏 */
.cine-bottom-row {
  margin-top: auto;
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 32px;
}

.cine-headline-block {
  max-width: 480px;
}

.cine-headline {
  font-size: clamp(32px, 3.6vw, 52px);
  font-weight: 500;
  line-height: 1.07;
  letter-spacing: -0.025em;
  color: #FFFFFF;
}

.cine-subcopy {
  margin-top: 16px;
  font-size: 12.5px;
  font-weight: 300;
  line-height: 1.65;
  color: rgba(255, 255, 255, 0.44);
}

@media (max-width: 1023px), (max-height: 680px) {
  .cine-stage {
    height: auto;
    min-height: 100dvh;
    overflow-y: auto;
  }
  .cine-shell {
    padding: 20px 22px 32px;
    gap: 24px;
  }
  .cine-top-left {
    gap: 18px;
  }
  .cine-nav {
    gap: 18px;
  }
  .cine-upper-row {
    margin-top: 12px;
  }
  .cine-bottom-row {
    flex-direction: column;
    align-items: stretch;
  }
}

@media (max-width: 640px) {
  .cine-upper-row {
    flex-direction: column;
  }
  .cine-manifesto {
    text-align: left;
  }
  .cine-hero-veil {
    width: 78vw;
    height: 46vh;
  }
}
</style>
