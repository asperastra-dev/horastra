/** What the desktop window offers to the page, see backend/desktop.py */
type DesktopApi = {
  toggle_fullscreen: () => Promise<void>
  pick_file: (extension: string) => Promise<string>
  get_autostart: () => Promise<boolean | null>
  set_autostart: (isOn: boolean) => Promise<void>
  get_version: () => Promise<AppVersion>
  find_update: () => Promise<AppUpdate | null>
  install_update: () => Promise<void>
}

export type AppVersion = { version: string; can_update: boolean; license_url: string }
export type AppUpdate = {
  version: string
  current: string
  notes: string
  license_url: string
  has_new_license: boolean
}

declare global {
  interface Window {
    pywebview?: { api?: Partial<DesktopApi> }
  }
}

let desktopFullscreen = false

/**
 * Switches full screen on or off. The desktop window does it itself: a page inside it
 * can only fill the window, not the screen.
 */
export const toggleFullscreen = async (): Promise<void> => {
  const desktopToggle = window.pywebview?.api?.toggle_fullscreen
  if (desktopToggle) {
    await desktopToggle()
    desktopFullscreen = !desktopFullscreen
  } else if (document.fullscreenElement) await document.exitFullscreen()
  else await document.documentElement.requestFullscreen()
}

/** For Escape in the desktop window. A browser leaves full screen by itself. */
export const exitDesktopFullscreen = async (): Promise<void> => {
  if (desktopFullscreen) await toggleFullscreen()
}

/** Asks for a file and gives its full path, or null if none was chosen. */
export const pickFile = async (extension: string): Promise<string | null> =>
  (await window.pywebview?.api?.pick_file?.(extension)) || null

/** Whether the page is in the desktop window. Only there it can remind of tasks. */
export const isDesktop = (): boolean => Boolean(window.pywebview?.api)

/** If the app starts with Windows. Null where it has no autostart and tray icon. */
export const getAutostart = async (): Promise<boolean | null> =>
  (await window.pywebview?.api?.get_autostart?.()) ?? null

/** Only the packed app can update itself. Null in a browser. */
export const getVersion = async (): Promise<AppVersion | null> =>
  (await window.pywebview?.api?.get_version?.()) ?? null

/** The newest version, or null if this one is the newest or cannot update itself. */
export const findUpdate = async (): Promise<AppUpdate | null> =>
  (await window.pywebview?.api?.find_update?.()) ?? null

/** Installs what findUpdate has found last. The app closes and opens again. */
export const installUpdate = async (): Promise<void> => {
  await window.pywebview?.api?.install_update?.()
}

export const setAutostart = async (isOn: boolean): Promise<void> => {
  await window.pywebview?.api?.set_autostart?.(isOn)
}
