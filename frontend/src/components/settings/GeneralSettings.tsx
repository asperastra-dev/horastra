import { ReactNode, useEffect, useState } from 'react'

import { useCalendarStore } from '../../store/useCalendarStore'
import { useToastStore } from '../../store/useToastStore'
import { ThemeMode, useUIStore } from '../../store/useUIStore'
import { useUpdateStore } from '../../store/useUpdateStore'
import { DESIGNS } from '../../themes/designs'
import { Settings } from '../../types/calendar'
import { AppVersion, getAutostart, getVersion, isDesktop, setAutostart } from '../../utils/desktop'
import { getErrorMessage } from '../../utils/errors'
import { formatReminder, REMINDERS_OFF } from '../../utils/reminders'
import LicenseLink from '../ui/LicenseLink'

type ChoiceProps<T extends string> = {
  label: string
  value: T
  options: readonly { value: T; label: string }[]
  onChange: (value: T) => void
}

const Row = ({ title, hint, children }: { title: string; hint?: ReactNode; children: ReactNode }) => (
  <div className="flex items-center justify-between gap-6 py-3">
    <div>
      <p className="text-sm font-medium">{title}</p>
      {hint && <p className="text-sm text-slate-600 dark:text-slate-400">{hint}</p>}
    </div>
    {children}
  </div>
)

const Choice = <T extends string>({ label, value, options, onChange }: ChoiceProps<T>) => (
  <div role="group" aria-label={label} className="flex rounded-lg bg-slate-200 p-1 dark:bg-slate-800">
    {options.map((option) => (
      <button
        key={option.value}
        aria-pressed={option.value === value}
        onClick={() => onChange(option.value)}
        className={`rounded-md px-3 py-1 text-sm ${
          option.value === value
            ? 'bg-white font-medium shadow-sm dark:bg-slate-600'
            : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100'
        }`}
      >
        {option.label}
      </button>
    ))}
  </div>
)

const Switch = ({ label, checked, onChange }: { label: string; checked: boolean; onChange: (checked: boolean) => void }) => (
  <button
    role="switch"
    aria-label={label}
    aria-checked={checked}
    onClick={() => onChange(!checked)}
    className={`h-6 w-11 shrink-0 rounded-full p-0.5 transition-colors ${
      checked ? 'bg-accent-600' : 'bg-slate-300 dark:bg-slate-700'
    }`}
  >
    <span className={`block h-5 w-5 rounded-full bg-white shadow transition-transform ${checked ? 'translate-x-5' : ''}`} />
  </button>
)

const THEMES: { value: ThemeMode; label: string }[] = [
  { value: 'system', label: 'System' },
  { value: 'light', label: 'Light' },
  { value: 'dark', label: 'Dark' },
]

const REMINDERS = [REMINDERS_OFF, 0, 5, 10, 15, 30, 60, 120]

/** Rows that only the desktop app has, some of them only on Windows */
const DesktopRows = () => {
  const { settings, updateSettings } = useCalendarStore()
  const addToast = useToastStore((state) => state.addToast)
  const [autostart, setAutostartState] = useState<boolean | null>(null)

  useEffect(() => {
    getAutostart().then(setAutostartState)
  }, [])

  if (!settings || !isDesktop()) return null

  const run = async (change: () => Promise<void>) => {
    try {
      await change()
    } catch (error) {
      addToast(error instanceof Error && error.message ? error.message : 'Failed to save the setting', 'error')
    }
  }
  const save = (updates: Partial<Settings>) => run(() => updateSettings(updates))

  const handleAutostart = (isOn: boolean) =>
    run(async () => {
      await setAutostart(isOn)
      setAutostartState(await getAutostart())
    })

  return (
    <>
      <Row title="Remind me of tasks" hint="A task can have its own time, see Edit">
        <select
          aria-label="Remind me of tasks"
          value={settings.reminder_minutes}
          onChange={(e) => save({ reminder_minutes: Number(e.target.value) })}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
        >
          {REMINDERS.map((minutes) => (
            <option key={minutes} value={minutes}>{formatReminder(minutes)}</option>
          ))}
        </select>
      </Row>
      <Row title="Remind again at the start">
        <Switch
          label="Remind again at the start"
          checked={settings.reminds_at_start}
          onChange={(reminds_at_start) => save({ reminds_at_start })}
        />
      </Row>
      {autostart !== null && (
        <>
          <Row title="Keep running after closing" hint="The app stays next to the clock. Reminders need it to run">
            <Switch
              label="Keep running after closing"
              checked={settings.stays_in_tray}
              onChange={(stays_in_tray) => save({ stays_in_tray })}
            />
          </Row>
          <Row title="Start with Windows" hint="Without a window, only the icon next to the clock">
            <Switch label="Start with Windows" checked={autostart} onChange={handleAutostart} />
          </Row>
        </>
      )}
    </>
  )
}

const VersionRows = () => {
  const { checksUpdates, setChecksUpdates } = useUIStore()
  const { check, setDialogOpen } = useUpdateStore()
  const addToast = useToastStore((state) => state.addToast)
  const [app, setApp] = useState<AppVersion | null>(null)
  const [isChecking, setIsChecking] = useState(false)

  useEffect(() => {
    getVersion().then(setApp)
  }, [])

  if (!app) return null
  const title = `Version ${app.version}`
  const license = <LicenseLink url={app.license_url}>License</LicenseLink>
  if (!app.can_update) return <Row title={title} hint={license}>{null}</Row>

  const handleCheck = async () => {
    setIsChecking(true)
    try {
      if (await check()) setDialogOpen(true)
      else addToast('You have the newest version', 'success')
    } catch (error) {
      addToast(getErrorMessage(error, 'Failed to look for updates'), 'error')
    } finally {
      setIsChecking(false)
    }
  }

  return (
    <>
      <Row title="Look for updates" hint="Once a day. Nothing is installed until you agree">
        <Switch label="Look for updates" checked={checksUpdates} onChange={setChecksUpdates} />
      </Row>
      <Row title={title} hint={license}>
        <button
          onClick={handleCheck}
          disabled={isChecking}
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:hover:bg-slate-800"
        >
          {isChecking ? 'Checking...' : 'Check now'}
        </button>
      </Row>
    </>
  )
}

const GeneralSettings = () => {
  const { design, setDesign, themeMode, setThemeMode } = useUIStore()
  const calendar = useCalendarStore()

  return (
    <div className="divide-y divide-slate-200 dark:divide-slate-800">
      <Row title="Design" hint="Panel also shows how full each day is">
        <Choice label="Design" value={design} options={DESIGNS} onChange={setDesign} />
      </Row>
      <Row title="Theme" hint="System follows your computer">
        <Choice label="Theme" value={themeMode} options={THEMES} onChange={setThemeMode} />
      </Row>
      <Row title="Time format">
        <Choice
          label="Time format"
          value={calendar.timeFormat}
          options={[{ value: '24h', label: '24h' }, { value: '12h', label: '12h' }]}
          onChange={calendar.setTimeFormat}
        />
      </Row>
      <Row title="Show clock">
        <Switch label="Show clock" checked={calendar.showClock} onChange={calendar.setShowClock} />
      </Row>
      <Row title="Shade non-working time" hint="Hours outside work and weekend days are gray">
        <Switch
          label="Shade non-working time"
          checked={calendar.showNonWorkingTime}
          onChange={calendar.setShowNonWorkingTime}
        />
      </Row>
      <Row title="Hide non-working hours" hint="Shows only your working hours">
        <Switch
          label="Hide non-working hours"
          checked={calendar.hideNonWorkingHours}
          onChange={calendar.setHideNonWorkingHours}
        />
      </Row>
      <DesktopRows />
      <VersionRows />
    </div>
  )
}

export default GeneralSettings
