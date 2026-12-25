import { create } from 'zustand'

import { AppUpdate, findUpdate, installUpdate } from '../utils/desktop'

const INSTALL_TIMEOUT = 60_000 // The app is closed long before

interface UpdateStore {
  update: AppUpdate | null
  isInstalling: boolean
  isDialogOpen: boolean
  setDialogOpen: (isOpen: boolean) => void
  /** Returns the newer version, or null if this one is the newest. */
  check: () => Promise<AppUpdate | null>
  /** Closes the app when it works, so it only comes back with an error. */
  install: () => Promise<void>
}

export const useUpdateStore = create<UpdateStore>((set) => ({
  update: null,
  isInstalling: false,
  isDialogOpen: false,
  setDialogOpen: (isDialogOpen) => set({ isDialogOpen }),

  check: async () => {
    const update = await findUpdate()
    set({ update })
    return update
  },

  install: async () => {
    set({ isInstalling: true })
    try {
      await installUpdate()
      await new Promise((resolve) => setTimeout(resolve, INSTALL_TIMEOUT))
      throw new Error('The update did not finish. Try again later.')
    } catch (error) {
      set({ isInstalling: false })
      throw error
    }
  },
}))
