import { ref, shallowRef } from 'vue'

export interface PaletteCommand {
  id: string
  label: string
  keywords?: string
  detail?: string
  disabled?: boolean
  action: () => unknown
}

const open = ref(false)
const auditCommands = shallowRef<PaletteCommand[]>([])
export function useCommandPalette() {
  return {
    open,
    auditCommands,
    toggle: () => {
      open.value = !open.value
    },
  }
}
