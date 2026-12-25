import { create } from 'zustand'
import { persist } from 'zustand/middleware'

import { DEFAULT_DESIGN, Design, knownDesign } from '../themes/designs'

export type Theme = 'light' | 'dark'
export type ThemeMode = 'system' | Theme

// Panels right of the calendar
export const SIDEBAR_WIDTH = { min: 200, max: 640 }
export const DEFAULT_BACKLOG_WIDTH = 288
export const DEFAULT_ASSISTANT_WIDTH = 400

const clampSidebar = (width: number) =>
  Math.round(Math.min(SIDEBAR_WIDTH.max, Math.max(SIDEBAR_WIDTH.min, width)))

const systemDark = window.matchMedia('(prefers-color-scheme: dark)')

/** Resolve the mode and show it on the page. */
const applyTheme = (mode: ThemeMode): Theme => {
  const theme = mode === 'system' ? (systemDark.matches ? 'dark' : 'light') : mode
  document.documentElement.classList.toggle('dark', theme === 'dark')
  return theme
}

const applyDesign = (saved: string): Design => {
  const design = knownDesign(saved)
  document.documentElement.dataset.design = design
  return design
}

interface UIStore {
  design: Design
  setDesign: (design: Design) => void

  // Theme: what the user chose, and what it means right now
  themeMode: ThemeMode
  theme: Theme
  setThemeMode: (mode: ThemeMode) => void

  checksUpdates: boolean // Looks for new versions by itself
  setChecksUpdates: (isOn: boolean) => void

  // Modals
  activeModal: string | null
  openModal: (modalId: string) => void
  closeModal: () => void
  
  // Context Menu
  contextMenu: {
    x: number
    y: number
    type: 'day' | 'week' | 'backlog-task' | 'scheduled-task' | 'time-slot'
    day?: string
    taskId?: string
    taskTitle?: string
    timeLabel?: string
  } | null
  setContextMenu: (menu: UIStore['contextMenu']) => void
  closeContextMenu: () => void
  
  // Panels right of the calendar
  backlogWidth: number
  assistantWidth: number
  backlogHidden: boolean
  setBacklogWidth: (width: number) => void
  setAssistantWidth: (width: number) => void
  setBacklogHidden: (hidden: boolean) => void

  // Single-day view
  focusedDay: string | null // 'Mon', 'Tue', etc. or null for week view
  setFocusedDay: (day: string | null) => void
  navigateDay: (direction: 'prev' | 'next') => void
}

export const useUIStore = create<UIStore>()(
  persist(
    (set) => ({
      design: applyDesign(DEFAULT_DESIGN),
      setDesign: (design) => set({ design: applyDesign(design) }),

      // Theme state
      themeMode: 'system',
      theme: applyTheme('system'),
      setThemeMode: (themeMode) => set({ themeMode, theme: applyTheme(themeMode) }),

      checksUpdates: true,
      setChecksUpdates: (checksUpdates) => set({ checksUpdates }),

      // Modal state
      activeModal: null,
      openModal: (modalId) => set({ activeModal: modalId }),
      closeModal: () => set({ activeModal: null }),
      
      // Context menu state
      contextMenu: null,
      setContextMenu: (menu) => set({ contextMenu: menu }),
      closeContextMenu: () => set({ contextMenu: null }),
      
      // Side panels state
      backlogWidth: DEFAULT_BACKLOG_WIDTH,
      assistantWidth: DEFAULT_ASSISTANT_WIDTH,
      backlogHidden: false,
      setBacklogWidth: (width) => set({ backlogWidth: clampSidebar(width) }),
      setAssistantWidth: (width) => set({ assistantWidth: clampSidebar(width) }),
      setBacklogHidden: (backlogHidden) => set({ backlogHidden }),

      // Single-day view state
      focusedDay: null,
      setFocusedDay: (focusedDay) => set({ focusedDay }),
      navigateDay: (direction) => {
        const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
        set((state) => {
          if (!state.focusedDay) return state
          const currentIndex = days.indexOf(state.focusedDay)
          const newIndex = direction === 'prev' 
            ? (currentIndex - 1 + 7) % 7 
            : (currentIndex + 1) % 7
          return { focusedDay: days[newIndex] }
        })
      },
    }),
    {
      name: 'ui-storage',
      version: 1,
      // Version 0 knew no system mode and stored only the theme in use
      migrate: (saved) => ({ themeMode: (saved as { theme?: Theme }).theme ?? 'system' }),
      partialize: ({ design, themeMode, checksUpdates, backlogWidth, assistantWidth, backlogHidden }) => ({
        design,
        themeMode,
        checksUpdates,
        backlogWidth,
        assistantWidth,
        backlogHidden,
      }),
      onRehydrateStorage: () => (state) => {
        state?.setDesign(state.design)
        state?.setThemeMode(state.themeMode)
      },
    }
  )
)

systemDark.addEventListener('change', () => {
  const { themeMode, setThemeMode } = useUIStore.getState()
  setThemeMode(themeMode)
})
