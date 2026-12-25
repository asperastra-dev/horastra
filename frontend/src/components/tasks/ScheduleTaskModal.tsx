import { useState, FormEvent } from 'react'
import { formatDate } from '../../utils/date'
import Backdrop from '../ui/Backdrop'

type ScheduleTaskModalProps = {
  theme: 'dark' | 'light'
  timeFormat: '12h' | '24h'
  taskTitle: string
  taskDuration: number
  onClose: () => void
  onSchedule: (date: Date, hour: number, minute: number) => Promise<void>
}

const ScheduleTaskModal = ({ theme, timeFormat, taskTitle, taskDuration, onClose, onSchedule }: ScheduleTaskModalProps) => {
  const [selectedDate, setSelectedDate] = useState<string>(formatDate(new Date()))
  const [selectedHour, setSelectedHour] = useState<number>(9)
  const [selectedMinute, setSelectedMinute] = useState<number>(0)
  const [isSubmitting, setIsSubmitting] = useState(false)

  const bgClass = theme === 'dark' ? 'bg-slate-900' : 'bg-white'
  const borderClass = theme === 'dark' ? 'border-slate-700' : 'border-slate-300'
  const textClass = theme === 'dark' ? 'text-slate-100' : 'text-slate-900'
  const inputClass = theme === 'dark'
    ? 'bg-slate-800 border-slate-700 text-slate-100 [color-scheme:dark]'
    : 'bg-white border-slate-300 text-slate-900 [color-scheme:light]'

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setIsSubmitting(true)
    try {
      const date = new Date(`${selectedDate}T00:00:00`)
      await onSchedule(date, selectedHour, selectedMinute)
      onClose()
    } catch (error) {
      console.error('Failed to schedule task:', error)
    } finally {
      setIsSubmitting(false)
    }
  }

  // Get minimum date (today)
  const today = formatDate(new Date())

  return (
    <Backdrop onClose={onClose}>
      <div
        className={`w-full max-w-md rounded-xl border p-6 shadow-xl ${bgClass} ${borderClass}`}
      >
        <h2 className={`mb-4 text-xl font-semibold ${textClass}`}>
          Schedule Task
        </h2>

        <div className={`mb-4 rounded-lg bg-slate-100 dark:bg-slate-800 p-3`}>
          <p className="text-sm font-medium text-slate-900 dark:text-white">
            {taskTitle}
          </p>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Duration: {taskDuration} minutes
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {/* Date */}
          <div>
            <label className={`mb-1 block text-sm font-medium ${textClass}`}>
              Date <span className="text-red-500">*</span>
            </label>
            <input
              type="date"
              value={selectedDate}
              onChange={(e) => setSelectedDate(e.target.value)}
              min={today}
              className={`w-full rounded-lg border px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-accent-500 ${inputClass}`}
              required
            />
          </div>

          {/* Time */}
          <div>
            <label className={`mb-1 block text-sm font-medium ${textClass}`}>
              Time <span className="text-red-500">*</span>
            </label>
            <input
              type="time"
              value={`${selectedHour.toString().padStart(2, '0')}:${selectedMinute.toString().padStart(2, '0')}`}
              onChange={(e) => {
                const [hours, minutes] = e.target.value.split(':').map(Number)
                setSelectedHour(hours)
                setSelectedMinute(minutes)
              }}
              className={`w-full rounded-lg border px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-accent-500 ${inputClass}`}
              required
            />
          </div>

          {/* Preview */}
          <div className={`rounded-lg bg-accent-50 dark:bg-accent-900/20 p-3 border border-accent-200 dark:border-accent-800`}>
            <p className="text-xs font-medium text-accent-900 dark:text-accent-300">
              Scheduled for:
            </p>
            <p className="text-sm font-semibold text-accent-700 dark:text-accent-200 mt-1">
              {new Date(`${selectedDate}T00:00:00`).toLocaleDateString('en-US', {
                weekday: 'short',
                month: 'short',
                day: 'numeric'
              })} at {new Date(2000, 0, 1, selectedHour, selectedMinute).toLocaleTimeString('en-US', {
                hour: '2-digit',
                minute: '2-digit',
                hour12: timeFormat === '12h'
              })}
            </p>
          </div>

          {/* Buttons */}
          <div className="flex gap-3 pt-2">
            <button
              type="button"
              onClick={onClose}
              className={`flex-1 rounded-lg border px-4 py-2 text-sm font-medium transition-colors hover:bg-slate-100 dark:hover:bg-slate-800 ${borderClass} ${textClass}`}
              disabled={isSubmitting}
            >
              Cancel
            </button>
            <button
              type="submit"
              className="flex-1 rounded-lg bg-accent-600 px-4 py-2 text-sm font-medium text-on-accent transition-colors hover:bg-accent-700 disabled:opacity-50"
              disabled={isSubmitting}
            >
              {isSubmitting ? 'Scheduling...' : 'Schedule'}
            </button>
          </div>
        </form>
      </div>
    </Backdrop>
  )
}

export default ScheduleTaskModal
