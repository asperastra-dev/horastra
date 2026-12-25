import TaskListItem from './TaskListItem'
import { MouseEvent } from 'react'
import { useTaskStore } from '../../store/useTaskStore'
import { formatDateLimits } from '../../utils/date'

type BacklogPanelProps = {
  theme: 'dark' | 'light'
  onTaskClick?: (taskId: string) => void
  onTaskCalendarDrop?: (taskId: string, newStartTime: Date) => void
  onTaskContextMenu?: (e: MouseEvent, taskId: string, taskTitle: string) => void
  onAddTask?: () => void
  onRestoreTask?: (taskId: string) => void
}

const BacklogPanel = ({
  theme,
  onTaskClick,
  onTaskCalendarDrop,
  onTaskContextMenu,
  onAddTask,
  onRestoreTask,
}: BacklogPanelProps) => {
  const backlogTasks = useTaskStore(state => state.backlogTasks())
  // Done tasks that never had a time are not on the calendar, so list them here
  const doneTasks = useTaskStore(state => state.doneTasks()).filter(task => !task.start_time)
  
  const textClass = theme === 'dark' ? 'text-slate-400' : 'text-slate-600'
  const buttonClass = theme === 'dark'
    ? 'border-slate-800 text-slate-300 hover:border-slate-700 hover:bg-slate-900'
    : 'border-slate-300 text-slate-700 hover:bg-slate-100'

  return (
    <section className="min-h-full" data-backlog-drop="true">
      <div className="mb-3 flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold">Backlog</h2>
          <p className={`text-sm ${textClass}`}>{backlogTasks.length ? 'Drag a task onto the calendar' : 'Tasks without a time'}</p>
        </div>
        <button 
          onClick={onAddTask}
          className={`rounded-lg border px-2 py-1 text-xs ${buttonClass}`}
        >
          + Add
        </button>
      </div>

      <div className="space-y-2">
        {backlogTasks.length === 0 ? (
          <p className={`text-center text-sm ${textClass} py-4`}>Nothing here yet</p>
        ) : (
          backlogTasks.map((task) => (
            <TaskListItem
              key={task.id}
              title={task.title}
              meta={[`${task.duration_minutes} min`, formatDateLimits(task)].filter(Boolean).join(', ')}
              theme={theme}
              onClick={() => onTaskClick?.(task.id.toString())}
              onCalendarDrop={(newStartTime) => onTaskCalendarDrop?.(task.id.toString(), newStartTime)}
              onContextMenu={(e) => onTaskContextMenu?.(e, task.id.toString(), task.title)}
              durationMinutes={task.duration_minutes}
              isFixed={task.is_fixed}
              previewColorIndex={task.id}
            />
          ))
        )}
      </div>

      {doneTasks.length > 0 && (
        <details className="mt-3">
          <summary className={`cursor-pointer text-xs ${textClass}`}>Done ({doneTasks.length})</summary>
          <ul className="mt-2 space-y-1">
            {doneTasks.map((task) => (
              <li key={task.id} className="flex items-center justify-between gap-2 text-xs">
                <span className={`truncate line-through ${textClass}`}>{task.title}</span>
                <button
                  onClick={() => onRestoreTask?.(task.id.toString())}
                  className={`rounded-lg border px-2 py-1 ${buttonClass}`}
                >
                  Restore
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  )
}

export default BacklogPanel
