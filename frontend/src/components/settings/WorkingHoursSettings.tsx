import { useEffect, useState } from 'react'

import { useCalendarStore } from '../../store/useCalendarStore'
import { useToastStore } from '../../store/useToastStore'
import WorkingHoursFields, { WorkingHours } from './WorkingHoursFields'

const WorkingHoursSettings = () => {
  const { settings, updateSettings } = useCalendarStore()
  const addToast = useToastStore((state) => state.addToast)
  const [hours, setHours] = useState<WorkingHours | null>(settings)
  const [isSaving, setIsSaving] = useState(false)

  useEffect(() => setHours(settings), [settings])

  if (!hours) return null

  const handleSave = async () => {
    setIsSaving(true)
    try {
      await updateSettings(hours)
      addToast('Working hours saved', 'success')
    } catch (error) {
      addToast(error instanceof Error ? error.message : 'Failed to save working hours', 'error')
    } finally {
      setIsSaving(false)
    }
  }

  return (
    <div className="space-y-5">
      <p className="text-sm text-slate-600 dark:text-slate-400">
        The assistant plans tasks inside these hours and avoids days off.
      </p>
      <WorkingHoursFields value={hours} onChange={setHours} />
      <button
        onClick={handleSave}
        disabled={isSaving}
        className="rounded-lg bg-accent-700 px-4 py-2 text-sm font-medium text-on-accent hover:bg-accent-800 disabled:opacity-50"
      >
        {isSaving ? 'Saving...' : 'Save working hours'}
      </button>
    </div>
  )
}

export default WorkingHoursSettings
