import { useState, FormEvent } from 'react'
import { TaskCreate } from '../../types/task'
import { formatClock, formatDateTime, getWorkingMinutes } from '../../utils/date'
import { useCalendarStore } from '../../store/useCalendarStore'
import Backdrop from '../ui/Backdrop'
import DateLimitFields from './DateLimitFields'
import DurationInput from './DurationInput'
import ReminderField from './ReminderField'

type CreateTaskModalProps = {
  theme: 'dark' | 'light'
  onClose: () => void
  onCreate: (task: TaskCreate) => Promise<void>
  defaultTime?: { date: Date; hour: number; minute: number }
}

const CreateTaskModal = ({ theme, onClose, onCreate, defaultTime }: CreateTaskModalProps) => {
  const settings = useCalendarStore(state => state.settings)
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [durationMinutes, setDurationMinutes] = useState<number | null>(60)
  const [isFixed, setIsFixed] = useState(false)
  const [notBefore, setNotBefore] = useState('')
  const [deadline, setDeadline] = useState('')
  const timeFormat = useCalendarStore((state) => state.timeFormat)
  const [reminder, setReminder] = useState<number | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  const start = defaultTime && new Date(new Date(defaultTime.date).setHours(defaultTime.hour, defaultTime.minute, 0, 0))

  // Check if task is outside working hours
  const isOutsideWorkingHours = (): boolean => {
    if (!defaultTime || !settings) return false
    
    const working = getWorkingMinutes(settings)
    const taskStart = defaultTime.hour * 60 + defaultTime.minute
    const taskEnd = taskStart + (durationMinutes ?? 0)
    
    // Check if weekend
    const dayOfWeek = defaultTime.date.getDay() === 0 ? 6 : defaultTime.date.getDay() - 1
    const isWeekend = settings.weekend_days?.includes(dayOfWeek) || false
    
    return isWeekend || taskStart < working.start || taskEnd > working.end
  }

  const bgClass = theme === 'dark' ? 'bg-slate-900' : 'bg-white'
  const borderClass = theme === 'dark' ? 'border-slate-700' : 'border-slate-300'
  const textClass = theme === 'dark' ? 'text-slate-100' : 'text-slate-900'
  const inputClass = theme === 'dark'
    ? 'bg-slate-800 border-slate-700 text-slate-100 placeholder-slate-500'
    : 'bg-white border-slate-300 text-slate-900 placeholder-slate-400'

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!title.trim() || !durationMinutes) return

    setIsSubmitting(true)
    try {
      const taskData: TaskCreate = {
        title: title.trim(),
        description: description.trim() || undefined,
        duration_minutes: durationMinutes,
        is_fixed: isFixed,
        not_before: notBefore || null,
        deadline: deadline || null,
        reminder_minutes: reminder,
      }

      // If defaultTime is provided, calculate start_time and end_time
      if (defaultTime) {
        const startDate = new Date(defaultTime.date)
        startDate.setHours(defaultTime.hour, defaultTime.minute, 0, 0)
        
        const endDate = new Date(startDate)
        endDate.setMinutes(endDate.getMinutes() + durationMinutes)

        taskData.start_time = formatDateTime(startDate)
        taskData.end_time = formatDateTime(endDate)
        taskData.status = 'scheduled' // Set status to scheduled when time is specified
      }

      await onCreate(taskData)
      onClose()
    } catch (error) {
      console.error('Failed to create task:', error)
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <Backdrop onClose={onClose}>
      <div role="dialog" aria-modal="true" aria-label="Create task" className={`custom-scrollbar max-h-full w-full max-w-md overflow-y-auto rounded-xl border p-6 shadow-xl ${bgClass} ${borderClass}`}
      >
        <h2 className={`mb-4 text-xl font-semibold ${textClass}`}>
          Create New Task
          {defaultTime && (
            <span className="ml-2 text-sm font-normal text-slate-500">
              {defaultTime.date.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })},{' '}
              {formatClock(start!, timeFormat)}
            </span>
          )}
        </h2>

        {start && start < new Date() && (
          <p role="status" className="mb-4 text-sm font-medium text-red-700 dark:text-red-300">
            This time has already passed
          </p>
        )}

        {/* Warning for outside working hours */}
        {isOutsideWorkingHours() && (
          <div className={`mb-4 rounded-lg border p-3 ${
            theme === 'dark'
              ? 'border-yellow-800 bg-yellow-900/20 text-yellow-300'
              : 'border-yellow-300 bg-yellow-50 text-yellow-800'
          }`}>
            <div className="flex items-start gap-2">
              {/* <span className="text-lg">⚠️</span> */}
              <div className="text-sm">
                {/* <strong>Outside working hours</strong> */}
                <p className="mt-1 text-xs opacity-80">
                  This task is scheduled outside your configured working hours or on a weekend.
                </p>
              </div>
            </div>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {/* Title */}
          <div>
            <label className={`mb-1 block text-sm font-medium ${textClass}`}>
              Title <span className="text-red-500">*</span>
            </label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Task name"
              className={`w-full rounded-lg border px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-accent-500 ${inputClass}`}
              autoFocus
              required
            />
          </div>

          {/* Description */}
          <div>
            <label className={`mb-1 block text-sm font-medium ${textClass}`}>
              Description
            </label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Optional details"
              rows={3}
              className={`w-full rounded-lg border px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-accent-500 ${inputClass}`}
            />
          </div>

          {/* Duration */}
          <div>
            <label htmlFor="create-duration" className={`mb-1 block text-sm font-medium ${textClass}`}>
              Duration (minutes)
            </label>
            <div className="flex gap-2">
              {[15, 30, 60, 90, 120].map((min) => (
                <button
                  key={min}
                  type="button"
                  onClick={() => setDurationMinutes(min)}
                  className={`flex-1 rounded-lg border px-3 py-2 text-sm transition-colors ${
                    durationMinutes === min
                      ? 'border-accent-600 bg-accent-500/20 font-medium text-accent-800 dark:text-accent-200'
                      : theme === 'dark'
                      ? 'border-slate-700 bg-slate-800 text-slate-300 hover:bg-slate-700'
                      : 'border-slate-300 bg-slate-100 text-slate-700 hover:bg-slate-200'
                  }`}
                >
                  {min}m
                </button>
              ))}
            </div>
            <DurationInput
              id="create-duration"
              value={durationMinutes}
              onChange={setDurationMinutes}
              className={`mt-2 w-full rounded-lg border px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-accent-500 ${inputClass}`}
            />
          </div>

          <DateLimitFields
            notBefore={notBefore}
            deadline={deadline}
            onNotBeforeChange={setNotBefore}
            onDeadlineChange={setDeadline}
          />

          <ReminderField value={reminder} onChange={setReminder} />

          {/* Fixed Anchor Checkbox */}
          <div className="flex items-center gap-2">
            <input
              type="checkbox"
              id="isFixed"
              checked={isFixed}
              onChange={(e) => setIsFixed(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-accent-600 focus:ring-2 focus:ring-accent-500"
            />
            <label htmlFor="isFixed" className={`text-sm ${textClass}`}>
              Fixed anchor
              <span className="ml-1 text-xs text-slate-500">(cannot be moved by AI)</span>
            </label>
          </div>

          {/* Actions */}
          <div className="flex gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className={`flex-1 rounded-lg border px-4 py-2 text-sm font-medium transition-colors ${
                theme === 'dark'
                  ? 'border-slate-700 text-slate-300 hover:bg-slate-800'
                  : 'border-slate-300 text-slate-700 hover:bg-slate-100'
              }`}
              disabled={isSubmitting}
            >
              Cancel
            </button>
            <button
              type="submit"
              className="flex-1 rounded-lg bg-accent-700 px-4 py-2 text-sm font-medium text-on-accent transition-colors hover:bg-accent-800 disabled:opacity-50"
              disabled={!title.trim() || isSubmitting}
            >
              {isSubmitting ? 'Creating...' : 'Create Task'}
            </button>
          </div>
        </form>
      </div>
    </Backdrop>
  )
}

export default CreateTaskModal
