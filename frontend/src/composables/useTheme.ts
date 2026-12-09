import { computed, ref } from 'vue'
import { darkTheme, type GlobalThemeOverrides } from 'naive-ui'

export type ThemeMode = 'dark' | 'light'

const STORAGE_KEY = 'solbit-theme'

function readInitialTheme(): ThemeMode {
  if (typeof window === 'undefined') return 'dark'
  const saved = window.localStorage.getItem(STORAGE_KEY)
  return saved === 'light' ? 'light' : 'dark'
}

const theme = ref<ThemeMode>(readInitialTheme())

function applyDocumentTheme(mode: ThemeMode) {
  if (typeof document === 'undefined') return
  document.documentElement.dataset.theme = mode
  const meta = document.querySelector('meta[name="theme-color"]')
  if (meta) {
    meta.setAttribute('content', mode === 'dark' ? '#0B0707' : '#FAF7F5')
  }
}

applyDocumentTheme(theme.value)

export function useTheme() {
  const isDark = computed(() => theme.value === 'dark')

  function setTheme(mode: ThemeMode) {
    theme.value = mode
    if (typeof window !== 'undefined') {
      window.localStorage.setItem(STORAGE_KEY, mode)
    }
    applyDocumentTheme(mode)
  }

  function toggleTheme() {
    setTheme(theme.value === 'dark' ? 'light' : 'dark')
  }

  const naiveTheme = computed(() => (isDark.value ? darkTheme : null))

  const themeOverrides = computed<GlobalThemeOverrides>(() => {
    const dark = isDark.value
    const border = dark ? 'rgba(255, 255, 255, 0.06)' : 'rgba(28, 14, 12, 0.12)'
    const borderHover = dark
      ? 'rgba(255, 255, 255, 0.16)'
      : 'rgba(28, 14, 12, 0.22)'
    const bgSurface = dark ? '#110C0B' : '#FFFFFF'
    const bgElevated = dark ? '#191311' : '#F4EEEA'
    const textMain = dark ? '#FFFFFF' : '#1C0E0C'
    const textMuted = dark ? 'rgba(255, 255, 255, 0.72)' : '#5B4540'

    return {
      common: {
        primaryColor: '#E85A2A',
        primaryColorHover: '#F27D3D',
        primaryColorPressed: '#C9481E',
        primaryColorSuppl: '#E85A2A',
        infoColor: '#38BDF8',
        successColor: '#34D399',
        warningColor: '#F59E0B',
        errorColor: '#F43F5E',
        borderRadius: '6px',
        borderRadiusSmall: '6px',
        fontFamily:
          "'Inter', 'PingFang SC', 'Microsoft YaHei', system-ui, sans-serif",
        fontFamilyMono:
          "'JetBrains Mono', ui-monospace, Menlo, Consolas, monospace",
        fontSize: '13px',
        textColorBase: textMain,
        textColor1: textMain,
        textColor2: textMuted,
        bodyColor: dark ? '#0B0707' : '#FAF7F5',
        cardColor: bgSurface,
        modalColor: bgSurface,
        popoverColor: bgElevated,
        inputColor: dark ? 'rgba(255, 255, 255, 0.045)' : '#F4EEEA',
        borderColor: border,
      },
      Button: {
        heightMedium: '36px',
        heightLarge: '40px',
        fontWeight: '600',
        borderRadiusMedium: '6px',
        borderRadiusLarge: '6px',
        textColorPrimary: '#FFFFFF',
        textColorHoverPrimary: '#FFFFFF',
        textColorPressedPrimary: '#FFFFFF',
        textColorFocusPrimary: '#FFFFFF',
      },
      Select: {
        peers: {
          InternalSelection: {
            color: dark ? 'rgba(255, 255, 255, 0.045)' : '#F4EEEA',
            colorActive: bgElevated,
            border: `1px solid ${border}`,
            borderHover: `1px solid ${borderHover}`,
            borderActive: `1px solid ${borderHover}`,
            borderFocus: `1px solid ${borderHover}`,
            boxShadowActive: 'none',
            boxShadowFocus: 'none',
            borderRadius: '6px',
          },
          InternalSelectMenu: {
            color: bgElevated,
            optionColorActive: dark
              ? 'rgba(255,255,255,0.09)'
              : 'rgba(28,14,12,0.08)',
            optionColorPending: dark
              ? 'rgba(255, 255, 255, 0.07)'
              : 'rgba(28, 14, 12, 0.05)',
            optionTextColorActive: textMain,
          },
        },
      },
      Tabs: {
        tabColorSegment: dark
          ? 'rgba(255,255,255,0.09)'
          : 'rgba(28,14,12,0.08)',
        colorSegment: dark ? 'rgba(14, 6, 6, 0.8)' : '#EAE1DC',
        tabBorderRadius: '6px',
        tabTextColorActiveSegment: textMain,
        tabTextColorSegment: textMuted,
        barColor: '#E85A2A',
        tabTextColorActiveBar: textMain,
        tabTextColorActiveLine: textMain,
      },
      Checkbox: {
        colorChecked: '#E85A2A',
        borderChecked: '1px solid #E85A2A',
        borderFocus: `1px solid ${borderHover}`,
        boxShadowFocus: 'none',
        checkMarkColor: '#FFFFFF',
      },
      Alert: {
        borderRadius: '6px',
      },
      Drawer: {
        color: bgSurface,
        headerBorderBottom: `1px solid ${border}`,
      },
    }
  })

  return {
    theme,
    isDark,
    setTheme,
    toggleTheme,
    naiveTheme,
    themeOverrides,
  }
}
