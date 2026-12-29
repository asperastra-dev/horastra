import { useCalendarStore } from '../../store/useCalendarStore'
import { useTaskStore } from '../../store/useTaskStore'
import { AITurn } from '../../store/useAIStore'
import { AIPlanAction, AIReminder } from '../../types/ai'
import { formatClock, formatDateLimits, formatTimeOfDay } from '../../utils/date'
import { getPlannedStarts } from '../../utils/planPreview'
import { formatReminder } from '../../utils/reminders'

type PlanReviewProps = {
  turn: AITurn
  isLatest: boolean // Only the latest plan can be applied, it replaces the earlier ones
  isBusy: boolean
  onToggle: (index: number) => void
  onApply: () => void
  onRegenerate: () => void
  onUndo: (undoId: string) => void
}

const formatReminderChange = (reminder: AIReminder): string =>
  `reminder ${reminder === 'usual' ? 'as usual' : formatReminder(reminder).toLowerCase()}`

const smallButton =
  'rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium hover:bg-slate-100 disabled:opacity-50 dark:border-slate-600 dark:hover:bg-slate-700'

/** The changes of one plan with checkboxes, or what became of them. */
const PlanReview = ({ turn, isLatest, isBusy, onToggle, onApply, onRegenerate, onUndo }: PlanReviewProps) => {
  const { plan, selected, status, undoId } = turn
  const tasks = useTaskStore((state) => state.tasks)
  const timeFormat = useCalendarStore((state) => state.timeFormat)
  const canApply = isLatest && status === 'open'

  const formatDateTime = (value: string): string => {
    const date = new Date(value)
    const day = date.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })
    return `${day}, ${formatClock(date, timeFormat)}`
  }

  const tasksById = new Map(tasks.map((task) => [task.id, task]))

  const getTaskLabel = (taskId: number, fallbackTitle?: string): string => {
    const title = fallbackTitle || tasksById.get(taskId)?.title
    return title ? `"${title}" (#${taskId})` : `task #${taskId}`
  }

  const formatAction = (action: AIPlanAction): { color: string; text: string } => {
    switch (action.type) {
      case 'create_task': {
        const limits = formatDateLimits(action.task)
        return {
          color: 'text-green-600 dark:text-green-400',
          text: `Create "${action.task.title}" (${action.task.duration_minutes} min)${
            action.task.status === 'scheduled' && action.task.start_time
              ? ` at ${formatDateTime(action.task.start_time)}`
              : ' in backlog'
          }${limits ? `, ${limits}` : ''}${
            action.task.reminder_minutes != null ? `, ${formatReminderChange(action.task.reminder_minutes)}` : ''
          }`,
        }
      }

      case 'update_task': {
        const updates: string[] = []
        const current = tasksById.get(action.task_id)

        if (action.set.title && action.set.title !== current?.title) updates.push(`title -> "${action.set.title}"`)
        if (action.set.description) updates.push('description updated')
        if (action.set.duration_minutes && action.set.duration_minutes !== current?.duration_minutes) {
          updates.push(`duration -> ${action.set.duration_minutes} min`)
        }
        if (typeof action.set.is_fixed === 'boolean' && action.set.is_fixed !== current?.is_fixed) {
          updates.push(`fixed -> ${action.set.is_fixed ? 'yes' : 'no'}`)
        }
        if (action.set.status === 'backlog') {
          updates.push('move to backlog')
        } else if (action.set.start_time) {
          updates.push(`time -> ${formatDateTime(action.set.start_time)}`)
        }
        const limits = formatDateLimits({
          not_before: action.set.not_before === current?.not_before ? null : action.set.not_before,
          deadline: action.set.deadline === current?.deadline ? null : action.set.deadline,
        })
        if (limits) updates.push(limits)
        const reminder = action.set.reminder_minutes
        if (reminder != null && (reminder === 'usual' ? null : reminder) !== (current?.reminder_minutes ?? null)) {
          updates.push(formatReminderChange(reminder))
        }
        if (action.set.status === 'done') {
          updates.push('mark as done')
        }

        return {
          color: 'text-accent-600 dark:text-accent-400',
          text: `Update ${getTaskLabel(action.task_id)}${updates.length ? `: ${updates.join(', ')}` : ''}`,
        }
      }

      case 'delete_task':
        return {
          color: 'text-red-600 dark:text-red-400',
          text: `Delete ${getTaskLabel(action.task_id)}`,
        }

      case 'create_recurring':
        return {
          color: 'text-purple-600 dark:text-purple-400',
          text: `Create recurring "${action.template.title}" at ${formatTimeOfDay(action.template.time, timeFormat)} (${action.template.duration_minutes} min) on ${action.template.days.join(', ')}${
            action.template.reminder_minutes != null
              ? `, ${formatReminderChange(action.template.reminder_minutes)}`
              : ''
          }`,
        }

      case 'update_recurring': {
        const title = tasks.find((task) => task.recurring_template_id === action.template_id)?.title
        return {
          color: 'text-purple-600 dark:text-purple-400',
          text: `Update recurring ${title ? `"${title}"` : `template #${action.template_id}`}: ${formatReminderChange(action.set.reminder_minutes)}`,
        }
      }

      case 'delete_recurring':
        return {
          color: 'text-red-600 dark:text-red-400',
          text: `Delete recurring template #${action.template_id}`,
        }

      case 'remember':
        return {
          color: 'text-accent-600 dark:text-accent-400',
          text: `Remember: ${action.note}`,
        }

      case 'forget':
        return {
          color: 'text-red-600 dark:text-red-400',
          text: `Forget: ${action.note ?? `note #${action.note_id}`}`,
        }

      default:
        return {
          color: 'text-slate-600 dark:text-slate-400',
          text: JSON.stringify(action),
        }
    }
  }

  return (
    <div className={canApply || status === 'applied' ? '' : 'opacity-60'}>
      <ul className="space-y-2">
        {plan.actions.map((action, index) => {
          const { color, text } = formatAction(action)
          // The reason is about the time, and models give one without a time too
          const hasTime = getPlannedStarts([action]).length > 0
          const reason =
            hasTime && 'reason' in action && action.time_choice !== 'user' ? action.reason : null

          return (
            <li key={index}>
              <label className="flex items-start gap-3 rounded-lg border border-slate-200 p-3 dark:border-slate-700">
                {canApply && (
                  <input
                    type="checkbox"
                    checked={selected.includes(index)}
                    onChange={() => onToggle(index)}
                    disabled={isBusy}
                    className="mt-0.5 h-4 w-4"
                  />
                )}
                <span className="min-w-0 text-sm">
                  <span className={`block break-words font-medium ${color}`}>{text}</span>
                  {reason && (
                    <span className="mt-0.5 block text-slate-600 dark:text-slate-400">
                      {'time_choice' in action && action.time_choice === 'assistant' ? 'Suggested time: ' : ''}
                      {reason}
                    </span>
                  )}
                </span>
              </label>
            </li>
          )
        })}
      </ul>

      <div className="mt-3 flex items-center gap-2">
        {canApply && (
          <>
            <button
              onClick={onApply}
              disabled={isBusy || selected.length === 0}
              className="rounded-lg bg-accent-700 px-4 py-1.5 text-sm font-medium text-on-accent hover:bg-accent-800 disabled:opacity-50"
            >
              {selected.length === plan.actions.length
                ? 'Apply'
                : `Apply ${selected.length} of ${plan.actions.length}`}
            </button>
            <button onClick={onRegenerate} disabled={isBusy} className={smallButton}>
              Regenerate
            </button>
          </>
        )}
        {status === 'applied' && (
          <>
            <span className="text-sm text-slate-600 dark:text-slate-400">Applied</span>
            {undoId && (
              <button onClick={() => onUndo(undoId)} disabled={isBusy} className={smallButton}>
                Undo
              </button>
            )}
          </>
        )}
        {status === 'undone' && (
          <span className="text-sm text-slate-600 dark:text-slate-400">Undone</span>
        )}
        {status === 'open' && !isLatest && (
          <span className="text-sm text-slate-600 dark:text-slate-400">Not applied</span>
        )}
      </div>
    </div>
  )
}

export default PlanReview
