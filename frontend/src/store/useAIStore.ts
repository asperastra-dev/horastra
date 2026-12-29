import { create } from 'zustand'
import { aiApi } from '../api/ai'
import { AIPlan } from '../types/ai'
import { getPlannedStarts } from '../utils/planPreview'
import { getMonday } from '../utils/date'
import { useCalendarStore } from './useCalendarStore'

/** One request in the conversation and the reply to it */
export interface AITurn {
  id: number
  prompt: string
  plan: AIPlan // Once applied, holds only the changes that were applied
  selected: number[] // Indexes of the actions to apply
  status: 'open' | 'applied' | 'undone'
  undoId: string | null
}

interface AIStore {
  isOpen: boolean
  prompt: string
  turns: AITurn[]
  pendingPrompt: string | null // The request the model is working on
  pendingSince: number // When it was sent
  isStartingModel: boolean // The app is loading the local model
  isApplying: boolean
  error: string | null
  includeExplanation: boolean

  openAssistant: () => void
  closeAssistant: () => void
  setPrompt: (prompt: string) => void
  toggleAction: (turnId: number, index: number) => void
  setIncludeExplanation: (include: boolean) => void
  submitPrompt: () => Promise<void>
  regenerate: () => Promise<void>
  stop: () => void
  startOver: () => void
  applyPlan: (turnId: number) => Promise<void>
  undoPlan: (undoId: string) => Promise<void>
  forgetUndo: () => void
}

/** The plan the user is deciding on: the calendar previews it, and it can be applied. */
export const getOpenTurn = ({ turns, pendingPrompt }: AIStore): AITurn | null => {
  const last = turns[turns.length - 1]
  return pendingPrompt === null && last?.status === 'open' && last.plan.actions.length ? last : null
}

/** Opens the week the plan is about, unless some of it is in the week on the screen. */
const showPlannedWeek = (plan: AIPlan) => {
  const { currentWeek, setCurrentWeek } = useCalendarStore.getState()
  const starts = getPlannedStarts(plan.actions)
  const isShown = (start: Date) => getMonday(start).getTime() === getMonday(currentWeek).getTime()
  if (starts.length && !starts.some(isShown)) setCurrentWeek(starts[0])
}

let nextTurnId = 1
let controller: AbortController | null = null

export const useAIStore = create<AIStore>((set, get) => {
  /** Sends the prompt after the given turns; the reply becomes the next one. */
  const send = async (prompt: string, earlier: AITurn[]) => {
    const request = new AbortController()
    controller = request
    set({ pendingPrompt: prompt, pendingSince: Date.now(), turns: earlier, error: null })

    try {
      const { plan } = await aiApi.requestPlan(
        {
          prompt,
          history: earlier.map((turn) => ({
            prompt: turn.prompt,
            plan: turn.plan,
            applied: turn.status === 'applied',
          })),
          include_explanation: get().includeExplanation,
        },
        request.signal
      )
      if (request.signal.aborted) return
      showPlannedWeek(plan)
      const selected = plan.actions.map((_, index) => index)
      set({
        turns: [...earlier, { id: nextTurnId++, prompt, plan, selected, status: 'open', undoId: null }],
        pendingPrompt: null,
        isOpen: true, // The user may have closed the panel while waiting
      })
    } catch (error) {
      if (request.signal.aborted) return
      set({
        pendingPrompt: null,
        prompt: get().prompt || prompt, // To correct it or send it again
        error: error instanceof Error ? error.message : 'Failed to get an answer',
        isOpen: true,
      })
    }
  }

  return {
    isOpen: false,
    prompt: '',
    turns: [],
    pendingPrompt: null,
    pendingSince: 0,
    isStartingModel: false,
    isApplying: false,
    error: null,
    includeExplanation: true,

    // The conversation and a running request stay when the panel closes
    openAssistant: () => {
      set({ isOpen: true, isStartingModel: true })
      aiApi
        .warmUp()
        .catch(() => {}) // The request itself reports what is wrong
        .finally(() => set({ isStartingModel: false }))
    },
    closeAssistant: () => set({ isOpen: false }),
    setPrompt: (prompt) => set({ prompt }),
    toggleAction: (turnId, index) =>
      set((state) => ({
        turns: state.turns.map((turn) => {
          if (turn.id !== turnId) return turn
          const selected = turn.selected.includes(index)
            ? turn.selected.filter((item) => item !== index)
            : [...turn.selected, index]
          return { ...turn, selected }
        }),
      })),
    setIncludeExplanation: (includeExplanation) => set({ includeExplanation }),

    submitPrompt: async () => {
      const prompt = get().prompt.trim()
      if (!prompt || get().pendingPrompt || get().isApplying) return
      set({ prompt: '' })
      await send(prompt, get().turns)
    },

    regenerate: async () => {
      const last = get().turns[get().turns.length - 1]
      if (!last || last.status !== 'open' || get().pendingPrompt) return
      await send(last.prompt, get().turns.slice(0, -1))
    },

    stop: () => {
      controller?.abort()
      set((state) => ({ pendingPrompt: null, prompt: state.prompt || state.pendingPrompt || '' }))
    },

    startOver: () => {
      controller?.abort()
      set({ turns: [], pendingPrompt: null, prompt: '', error: null })
    },

    applyPlan: async (turnId) => {
      const turn = get().turns.find((item) => item.id === turnId)
      if (!turn) return
      const actions = turn.plan.actions.filter((_, index) => turn.selected.includes(index))
      const plan = { ...turn.plan, actions }
      set({ isApplying: true })
      try {
        const { undo_id: undoId = null } = await aiApi.applyPlan(plan)
        set((state) => ({
          turns: state.turns.map((turn) =>
            turn.id === turnId ? { ...turn, plan, status: 'applied', undoId } : turn
          ),
        }))
      } finally {
        set({ isApplying: false })
      }
    },

    undoPlan: async (undoId) => {
      await aiApi.undoPlan(undoId)
      set((state) => ({
        turns: state.turns.map((turn) =>
          turn.undoId === undoId ? { ...turn, status: 'undone', undoId: null } : turn
        ),
      }))
    },

    // After an import the plans are about a calendar that is no longer there
    forgetUndo: () => set((state) => ({ turns: state.turns.map((turn) => ({ ...turn, undoId: null })) })),
  }
})
