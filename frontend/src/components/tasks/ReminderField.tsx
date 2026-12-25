import { useCalendarStore } from '../../store/useCalendarStore'
import { formatReminder, REMINDERS_OFF } from '../../utils/reminders'

const CHOICES = [REMINDERS_OFF, 0, 10, 30, 60, 120, 180, 1440]

type ReminderFieldProps = {
  value: number | null // Null follows the settings
  onChange: (value: number | null) => void
}

/** When the desktop app reminds of a task, for the ones that need more time to get ready. */
const ReminderField = ({ value, onChange }: ReminderFieldProps) => {
  const usual = useCalendarStore((state) => state.settings?.reminder_minutes)
  const choices = value === null || CHOICES.includes(value) ? CHOICES : [...CHOICES, value]

  return (
    <label className="block text-sm font-medium">
      <span className="mb-1 block">Reminder</span>
      <select
        value={value ?? ''}
        onChange={(e) => onChange(e.target.value === '' ? null : Number(e.target.value))}
        className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-accent-500 dark:border-slate-700 dark:bg-slate-800"
      >
        <option value="">As usual{usual === undefined ? '' : ` (${formatReminder(usual).toLowerCase()})`}</option>
        {choices.map((minutes) => (
          <option key={minutes} value={minutes}>{formatReminder(minutes)}</option>
        ))}
      </select>
    </label>
  )
}

export default ReminderField
