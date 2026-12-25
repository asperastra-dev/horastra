import { useState, FormEvent } from 'react'
import { Task, TaskCreate } from '../../types/task'
import Backdrop from '../ui/Backdrop'
import DateLimitFields from './DateLimitFields'
import ReminderField from './ReminderField'

type EditTaskModalProps = {
  theme: 'dark' | 'light'
  task: Task
  onClose: () => void
  onUpdate: (taskId: number, updates: Partial<TaskCreate>) => Promise<void>
}

const EditTaskModal = ({ theme, task, onClose, onUpdate }: EditTaskModalProps) => {
  const [title, setTitle] = useState(task.title)
  const [description, setDescription] = useState(task.description || '')
  const [durationMinutes, setDurationMinutes] = useState(task.duration_minutes || 60)
  const [isFixed, setIsFixed] = useState(task.is_fixed || false)
  const [notBefore, setNotBefore] = useState(task.not_before ?? '')
  const [deadline, setDeadline] = useState(task.deadline ?? '')
  const [reminder, setReminder] = useState<number | null>(task.reminder_minutes ?? null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  const bgClass = theme === 'dark' ? 'bg-slate-900' : 'bg-white'
  const borderClass = theme === 'dark' ? 'border-slate-700' : 'border-slate-300'
  const textClass = theme === 'dark' ? 'text-slate-100' : 'text-slate-900'
  const inputClass = theme === 'dark'
    ? 'bg-slate-800 border-slate-700 text-slate-100 placeholder-slate-500'
    : 'bg-white border-slate-300 text-slate-900 placeholder-slate-400'

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!title.trim()) return

    setIsSubmitting(true)
    try {
      const updates: Partial<TaskCreate> = {
        title: title.trim(),
        description: description.trim(),
        duration_minutes: durationMinutes,
        is_fixed: isFixed,
        not_before: notBefore || null,
        deadline: deadline || null,
        reminder_minutes: reminder,
      }

      await onUpdate(task.id, updates)
      onClose()
    } catch (error) {
      console.error('Failed to update task:', error)
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <Backdrop onClose={onClose}>
      <div
        className={`custom-scrollbar max-h-full w-full max-w-md overflow-y-auto rounded-xl border p-6 shadow-xl ${bgClass} ${borderClass}`}
      >
        <h2 className={`mb-4 text-xl font-semibold ${textClass}`}>
          Edit Task
        </h2>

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
              placeholder="Optional description"
              rows={3}
              className={`w-full rounded-lg border px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-accent-500 ${inputClass}`}
            />
          </div>

          {/* Duration */}
          <div>
            <label className={`mb-1 block text-sm font-medium ${textClass}`}>
              Duration (minutes)
            </label>
            <input
              type="text"
              inputMode="numeric"
              value={durationMinutes}
              onChange={(e) => {
                const val = e.target.value.replace(/\D/g, '')
                setDurationMinutes(parseInt(val) || 60)
              }}
              placeholder="60"
              className={`w-full rounded-lg border px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-accent-500 ${inputClass}`}
            />
          </div>

          <DateLimitFields
            notBefore={notBefore}
            deadline={deadline}
            onNotBeforeChange={setNotBefore}
            onDeadlineChange={setDeadline}
          />

          <ReminderField value={reminder} onChange={setReminder} />

          {/* Fixed Checkbox */}
          {!task.recurring_template_id && (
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
                <span className="ml-1 text-xs text-slate-500">(cannot be moved by AI or drag)</span>
              </label>
            </div>
          )}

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
              disabled={isSubmitting || !title.trim()}
            >
              {isSubmitting ? 'Saving...' : 'Save Changes'}
            </button>
          </div>
        </form>
      </div>
    </Backdrop>
  )
}

export default EditTaskModal
