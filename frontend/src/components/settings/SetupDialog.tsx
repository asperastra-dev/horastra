import { useEffect, useState } from 'react'

import { notesApi } from '../../api/notes'
import { recurringTemplateService } from '../../services/recurringTemplateService'
import { useCalendarStore } from '../../store/useCalendarStore'
import { useToastStore } from '../../store/useToastStore'
import { Settings } from '../../types/calendar'
import Backdrop from '../ui/Backdrop'
import { AIModelPanel } from './AIModelPanel'
import WorkingHoursFields, { fieldClass, WorkingHours } from './WorkingHoursFields'

const LUNCH = 'Lunch'
const LUNCH_MINUTES = [30, 45, 60, 90]
const FOCUS_TIMES = ['morning', 'afternoon', 'evening']

const primaryButton =
  'rounded-lg bg-accent-700 px-4 py-2 text-sm font-medium text-on-accent hover:bg-accent-800 disabled:opacity-50'
const plainButton =
  'rounded-lg px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800'

type SetupDialogProps = {
  theme: 'dark' | 'light'
  settings: Settings
}

/** Asks for the basics once. It goes away when the settings say that the setup is done. */
const SetupDialog = ({ theme, settings }: SetupDialogProps) => {
  const updateSettings = useCalendarStore((state) => state.updateSettings)
  const addToast = useToastStore((state) => state.addToast)
  const [step, setStep] = useState<'day' | 'model'>('day')
  const [hours, setHours] = useState<WorkingHours>(settings)
  const [hasLunch, setHasLunch] = useState(false)
  const [canAddLunch, setCanAddLunch] = useState(false)
  const [lunchTime, setLunchTime] = useState('13:00')
  const [lunchMinutes, setLunchMinutes] = useState(60)
  const [focusTime, setFocusTime] = useState('')
  const [isSaving, setIsSaving] = useState(false)

  useEffect(() => {
    recurringTemplateService
      .getAll()
      .then((templates) => {
        const isNew = !templates.some((template) => template.title.toLowerCase() === LUNCH.toLowerCase())
        setCanAddLunch(isNew)
        setHasLunch(isNew)
      })
      .catch((error: Error) => addToast(error.message, 'error'))
  }, [addToast])

  const run = async (save: () => Promise<void>) => {
    setIsSaving(true)
    try {
      await save()
    } catch (error) {
      addToast(error instanceof Error ? error.message : 'Failed to save the setup', 'error')
    } finally {
      setIsSaving(false)
    }
  }

  const finish = () => run(() => updateSettings({ is_set_up: true }))

  const saveDay = () =>
    run(async () => {
      await updateSettings(hours)
      if (hasLunch) {
        await recurringTemplateService.create({
          title: LUNCH,
          duration_minutes: lunchMinutes,
          time: lunchTime,
          recurrence_type: 'daily',
          is_fixed: true,
        })
        // Not twice if the next request fails and the user tries again
        setHasLunch(false)
        setCanAddLunch(false)
        window.dispatchEvent(new CustomEvent('recurring-tasks-updated'))
      }
      if (focusTime) await notesApi.createNote(`I focus best in the ${focusTime}`)
      setStep('model')
    })

  return (
    <Backdrop onClose={step === 'day' ? undefined : finish} className="z-40">
      <div
        role="dialog"
        aria-label="Set up your planner"
        className="custom-scrollbar max-h-full w-full max-w-lg overflow-y-auto rounded-xl bg-white p-6 shadow-2xl dark:bg-slate-900"
      >
        <h2 className="text-lg font-semibold">{step === 'day' ? 'Set up your planner' : 'Choose the AI model'}</h2>
        <p className="mb-5 mt-1 text-sm text-slate-600 dark:text-slate-400">
          {step === 'day'
            ? 'The assistant plans around these. You can change them in Settings at any time.'
            : 'The assistant needs a model, on this computer or in the cloud. The calendar works without it.'}
        </p>

        {step === 'day' ? (
          <div className="space-y-5">
            <WorkingHoursFields value={hours} onChange={setHours} />
            {canAddLunch && (
              <div>
                <label className="flex items-center gap-2 text-sm font-medium">
                  <input
                    type="checkbox"
                    checked={hasLunch}
                    onChange={(e) => setHasLunch(e.target.checked)}
                    className="h-4 w-4 accent-accent-700"
                  />
                  Keep time for lunch every day
                </label>
                {hasLunch && (
                  <div className="mt-2 grid grid-cols-2 gap-4">
                    <input
                      type="time"
                      aria-label="Lunch time"
                      value={lunchTime}
                      onChange={(e) => setLunchTime(e.target.value)}
                      className={fieldClass}
                    />
                    <select
                      aria-label="Lunch length"
                      value={lunchMinutes}
                      onChange={(e) => setLunchMinutes(Number(e.target.value))}
                      className={fieldClass}
                    >
                      {LUNCH_MINUTES.map((minutes) => (
                        <option key={minutes} value={minutes}>{minutes} min</option>
                      ))}
                    </select>
                  </div>
                )}
              </div>
            )}
            <label className="block text-sm font-medium">
              When do you focus best?
              <select
                value={focusTime}
                onChange={(e) => setFocusTime(e.target.value)}
                className={`mt-1 ${fieldClass}`}
              >
                <option value="">No preference</option>
                {FOCUS_TIMES.map((time) => (
                  <option key={time} value={time}>In the {time}</option>
                ))}
              </select>
            </label>
          </div>
        ) : (
          <AIModelPanel theme={theme} />
        )}

        <div className="mt-6 flex justify-end gap-2">
          {step === 'day' ? (
            <>
              <button onClick={finish} disabled={isSaving} className={plainButton}>Skip</button>
              <button
                onClick={saveDay}
                disabled={isSaving || !hours.work_start_time || !hours.work_end_time || (hasLunch && !lunchTime)}
                className={primaryButton}
              >
                {isSaving ? 'Saving...' : 'Continue'}
              </button>
            </>
          ) : (
            <button onClick={finish} disabled={isSaving} className={plainButton}>Close</button>
          )}
        </div>
      </div>
    </Backdrop>
  )
}

export default SetupDialog
