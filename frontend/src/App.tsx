import { useState, useEffect } from 'react'
import Header from './components/ui/Header'
import WeekView from './components/calendar/WeekView'
import BacklogPanel from './components/tasks/BacklogPanel'
import Sidebar from './components/ui/Sidebar'
import AIAssistant from './components/ai/AIAssistant'
import SettingsPanel from './components/ui/SettingsPanel'
import SetupDialog from './components/settings/SetupDialog'
import CreateTaskModal from './components/tasks/CreateTaskModal'
import EditTaskModal from './components/tasks/EditTaskModal'
import ScheduleTaskModal from './components/tasks/ScheduleTaskModal'
import ContextMenu from './components/ui/ContextMenu'
import { ToastContainer } from './components/ui/Toast'
import UpdateDialog from './components/ui/UpdateDialog'
import { getErrorMessage, isTakenTime } from './utils/errors'
import { DEFAULT_ASSISTANT_WIDTH, DEFAULT_BACKLOG_WIDTH, useUIStore } from './store/useUIStore'
import { useTaskStore } from './store/useTaskStore'
import { useCalendarStore } from './store/useCalendarStore'
import { Task, TaskStatus } from './types/task'
import { useToastStore } from './store/useToastStore'
import { useAIStore } from './store/useAIStore'
import { formatDateTime, formatTimeOfDay, getMonday, getSuggestedStart, parseTime } from './utils/date'
import { exitDesktopFullscreen, toggleFullscreen } from './utils/desktop'

const DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

const App = () => {
  const [createTaskModal, setCreateTaskModal] = useState<{ 
    show: boolean
    defaultTime?: { date: Date; hour: number; minute: number } 
  }>({ show: false })
  const [editTaskModal, setEditTaskModal] = useState<{ show: boolean; taskId: number | null }>({
    show: false,
    taskId: null,
  })
  const [scheduleTaskModal, setScheduleTaskModal] = useState<{ show: boolean; taskId: number | null }>({
    show: false,
    taskId: null,
  })
  
  const [settingsOpen, setSettingsOpen] = useState(false)

  // UI Store
  const { 
    theme, 
    contextMenu, 
    setContextMenu, 
    closeContextMenu,
    focusedDay,
    setFocusedDay,
    navigateDay,
    backlogHidden,
    backlogWidth,
    assistantWidth,
    setBacklogHidden,
    setBacklogWidth,
    setAssistantWidth
  } = useUIStore()
  const { isOpen: isAssistantOpen, closeAssistant } = useAIStore()
  
  // Task Store
  const { tasks, fetchTasks, createTask, updateTask, deleteTask, moveToBacklog, scheduleTask, isOutOfDate: areTasksOutOfDate } = useTaskStore()
  
  // Calendar Store
  const {
    scheduledTasks,
    currentWeek,
    navigateWeek,
    setCurrentWeek,
    fetchWeek,
    timeFormat,
    settings,
    fetchSettings,
    isOutOfDate: isWeekOutOfDate,
  } = useCalendarStore()
  
  // Toast Store
  const addToast = useToastStore((state) => state.addToast)

  // The two lists load on their own, so a task may be in the calendar only
  const findTask = (taskId: number | null) =>
    tasks.find((task) => task.id === taskId) ?? scheduledTasks.find((task) => task.id === taskId)
  const editedTask = editTaskModal.show ? findTask(editTaskModal.taskId) : undefined

  const reload = () => {
    fetchTasks()
    fetchWeek()
    if (!settings) fetchSettings()
  }

  // Fetch initial data on mount
  useEffect(() => {
    fetchTasks()
    fetchWeek()
    fetchSettings()
  }, [fetchTasks, fetchWeek, fetchSettings])

  // The app can wait in the background for days, so show the present when it is seen again
  useEffect(() => {
    let lastDay = new Date()
    const handleVisible = () => {
      if (document.visibilityState !== 'visible') return
      const today = new Date()
      const { currentWeek, setCurrentWeek } = useCalendarStore.getState()
      const wasOnThatWeek = currentWeek.getTime() === getMonday(lastDay).getTime()
      lastDay = today
      fetchTasks()
      if (wasOnThatWeek && currentWeek.getTime() !== getMonday(today).getTime()) setCurrentWeek(today)
      else fetchWeek()
    }
    document.addEventListener('visibilitychange', handleVisible)
    return () => document.removeEventListener('visibilitychange', handleVisible)
  }, [fetchTasks, fetchWeek])

  // Listen for recurring tasks updates
  useEffect(() => {
    const handleRecurringTasksUpdate = () => {
      fetchWeek()
    }
    
    window.addEventListener('recurring-tasks-updated', handleRecurringTasksUpdate)
    return () => window.removeEventListener('recurring-tasks-updated', handleRecurringTasksUpdate)
  }, [fetchWeek])

  // Close context menu on click
  useEffect(() => {
    const handleClick = () => closeContextMenu()
    document.addEventListener('click', handleClick)
    return () => document.removeEventListener('click', handleClick)
  }, [closeContextMenu])

  const handleToggleFullscreen = () => {
    closeContextMenu()
    toggleFullscreen().catch(() => useToastStore.getState().addToast('Full screen is not available.', 'error'))
  }

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !e.defaultPrevented) exitDesktopFullscreen()
      if (e.key !== 'F11' || e.repeat) return
      e.preventDefault()
      handleToggleFullscreen()
    }
    // On window, so that an open dialog gets Escape first
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  })

  // The day view runs on into the neighbouring week
  const handleNavigateDay = (direction: 'prev' | 'next') => {
    if (focusedDay === (direction === 'next' ? 'Sun' : 'Mon')) navigateWeek(direction)
    navigateDay(direction)
  }

  const applyTaskSchedule = async (taskId: number, startTime: Date, durationMinutes: number) => {
    const endTime = new Date(startTime) // Can be after midnight, the next day shows the rest
    endTime.setMinutes(endTime.getMinutes() + durationMinutes)

    await scheduleTask(taskId, formatDateTime(startTime), formatDateTime(endTime))
    await fetchWeek()
  }

  const moveTaskIntoBacklog = async (taskId: number) => {
    await moveToBacklog(taskId)
    await fetchWeek()
    await fetchTasks()
  }

  const handleCreateTask = () => {
    setCreateTaskModal({ show: true })
  }

  const handleScheduleTask = (date: Date, hour: number, minute: number) => {
    closeContextMenu()
    setCreateTaskModal({ show: true, defaultTime: { date, hour, minute } })
  }

  const handleEditTask = (taskId?: string) => {
    closeContextMenu()
    if (taskId) {
      setEditTaskModal({ show: true, taskId: parseInt(taskId) })
    }
  }

  const handleScheduleBacklogTask = (taskId?: string) => {
    closeContextMenu()
    if (taskId) {
      setScheduleTaskModal({ show: true, taskId: parseInt(taskId) })
    }
  }

  const handleDropBacklogTaskToCalendar = async (taskId: string, newStartTime: Date) => {
    const task = tasks.find((item) => item.id.toString() === taskId)
    if (!task) {
      return
    }

    try {
      await applyTaskSchedule(task.id, newStartTime, task.duration_minutes || 60)
    } catch (error) {
      console.error('Failed to drag backlog task:', error)
      addToast(getErrorMessage(error, 'Failed to schedule task.'), 'error')
    }
  }

  const restoreTask = async (task: Task) => {
    try {
      await createTask(task).catch((error) => {
        if (!isTakenTime(error)) throw error
        addToast(`The time of "${task.title}" is taken now, so it is in the backlog`, 'info')
        return createTask({ ...task, status: 'backlog', start_time: undefined, end_time: undefined })
      })
      await refreshSchedule()
    } catch (error) {
      const message = getErrorMessage(error, 'Failed to bring the task back.')
      addToast(message, 'error', { label: 'Try again', run: () => restoreTask(task) })
    }
  }

  const handleDeleteTask = async (taskId?: string) => {
    closeContextMenu()
    if (taskId) {
      try {
        const task = findTask(parseInt(taskId))
        await deleteTask(parseInt(taskId))
        if (task) addToast(`Deleted "${task.title}"`, 'success', { label: 'Undo', run: () => restoreTask(task) })
        // Refresh calendar with current displayed week
        fetchWeek()
        fetchTasks()
      } catch (error) {
        console.error('Failed to delete task:', error)
        addToast(getErrorMessage(error, 'Failed to delete task.'), 'error')
      }
    }
  }

  const handleDragTask = async (taskId: string, newStartTime: Date) => {
    try {
      const task = findTask(parseInt(taskId))
      if (!task || !task.start_time) return

      const oldStart = new Date(task.start_time.replace(' ', 'T'))
      const oldEnd = new Date(task.end_time!.replace(' ', 'T'))
      const durationMinutes = Math.max(1, Math.round((oldEnd.getTime() - oldStart.getTime()) / 60000))

      await applyTaskSchedule(parseInt(taskId), newStartTime, durationMinutes)
    } catch (error) {
      console.error('Failed to drag task:', error)
      addToast(getErrorMessage(error, 'Failed to move task.'), 'error')
    }
  }

  const handleMoveToBacklog = async (taskId?: string) => {
    closeContextMenu()
    if (taskId) {
      try {
        await moveTaskIntoBacklog(parseInt(taskId))
      } catch (error) {
        console.error('Failed to move task:', error)
        addToast(getErrorMessage(error, 'Failed to move task to backlog.'), 'error')
      }
    }
  }

  const handleDropTaskToBacklog = async (taskId: string) => {
    try {
      await moveTaskIntoBacklog(parseInt(taskId))
    } catch (error) {
      console.error('Failed to drop task into backlog:', error)
      addToast(getErrorMessage(error, 'Failed to move task to backlog.'), 'error')
    }
  }

  const handleSetStatus = async (taskId: string | undefined, status: TaskStatus) => {
    closeContextMenu()
    if (!taskId) return

    try {
      await updateTask(parseInt(taskId), { status })
      await fetchWeek()
    } catch (error) {
      addToast(getErrorMessage(error, 'Failed to update task.'), 'error')
    }
  }

  const refreshSchedule = async () => {
    await fetchTasks()
    await fetchWeek()
  }

  // The assistant takes the place of the backlog while it is open
  const isBacklogShown = !isAssistantOpen && !backlogHidden

  const toggleBacklog = () => {
    setBacklogHidden(isBacklogShown)
    closeAssistant()
  }

  // Opens the assistant and asks right away; the answer or the plan shows up there
  const askAI = (prompt: string) => {
    closeContextMenu()
    const { pendingPrompt, openAssistant, startOver, setPrompt, submitPrompt } = useAIStore.getState()
    openAssistant()
    if (pendingPrompt) return
    startOver()
    setPrompt(prompt)
    submitPrompt()
  }

  const handleViewDay = (day: string) => {
    closeContextMenu()
    setFocusedDay(day)
  }

  const getScheduledTaskMenu = (taskId?: string) => {
    const task = scheduledTasks.find((item) => item.id.toString() === taskId)
    if (!task) return []

    const isDone = task.status === 'done'
    const toggleDone = {
      label: isDone ? 'Mark as Not Done' : 'Mark as Done',
      action: () => handleSetStatus(taskId, isDone ? 'scheduled' : 'done'),
    }

    // Recurring tasks are edited through their template in Settings
    if (task.recurring_template_id) return [toggleDone]

    const items = [
      toggleDone,
      { label: 'Edit', action: () => handleEditTask(taskId) },
      { label: 'Delete', action: () => handleDeleteTask(taskId) },
      { label: 'Move to Backlog', action: () => handleMoveToBacklog(taskId) },
    ]
    if (isDone) return items

    const name = `task "${task.title}" (ID ${task.id})`
    return [
      ...items,
      { label: '---', action: () => {} },
      {
        label: 'Analyze with AI',
        action: () => askAI(
          `Analyze ${name}: do its time and duration fit well with the rest of my schedule? Only give advice, do not change anything.`
        ),
      },
      {
        label: 'Suggest optimizations',
        action: () => askAI(
          `Suggest a better way to schedule ${name}, taking the rest of my schedule into account. Propose concrete changes.`
        ),
      },
    ]
  }

  let focusedDate: Date | null = null
  if (focusedDay) {
    focusedDate = new Date(currentWeek)
    focusedDate.setDate(focusedDate.getDate() + DAY_NAMES.indexOf(focusedDay))
  }

  /** The first time to offer for a task: on the days in view, but not before the task may be done. */
  const getFirstStart = (task: Task): Date => {
    const shownDay = focusedDate ?? currentWeek
    const notBefore = task.not_before ? parseTime(`${task.not_before} 00:00:00`) : shownDay
    return getSuggestedStart(notBefore > shownDay ? notBefore : shownDay, task.duration_minutes || 60, settings)
  }

  const textClass = theme === 'dark' ? 'text-slate-100' : 'text-slate-900'

  return (
    <div className={`flex h-screen flex-col bg-page ${textClass}`}>
      <Header
        focusedDate={focusedDate}
        backlogHidden={!isBacklogShown}
        onNavigateDay={handleNavigateDay}
        onBackToWeek={() => setFocusedDay(null)}
        onToggleBacklog={toggleBacklog}
        onToggleFullscreen={handleToggleFullscreen}
        onContextMenu={(e) => setContextMenu({ x: e.clientX, y: e.clientY, type: 'week' })}
        onAddTask={handleCreateTask}
        onOpenSettings={() => setSettingsOpen(true)}
      />

      {(areTasksOutOfDate || isWeekOutOfDate) && (
        <div
          role="alert"
          className="flex items-center justify-center gap-3 border-y border-red-300 bg-red-50 px-4 py-2 text-sm text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-200"
        >
          Some tasks could not be loaded, so they may be missing here.
          <button onClick={reload} className="font-semibold underline">
            Try again
          </button>
        </div>
      )}

      <main className="app-main flex min-h-0 flex-1">
        <section className="app-panel min-w-0 flex-1">
          <WeekView
            theme={theme}
            timeFormat={timeFormat}
            focusedDay={focusedDay}
            onOpenDay={handleViewDay}
            onDayContextMenu={(e, day) => {
              setContextMenu({ x: e.clientX, y: e.clientY, type: 'day', day })
            }}
            onTaskContextMenu={(e, taskId, taskTitle) => {
              e.preventDefault()
              setContextMenu({ x: e.clientX, y: e.clientY, type: 'scheduled-task', taskId, taskTitle })
            }}
            onTimeSlotClick={(date, hour, minute) => {
              if (!contextMenu) handleScheduleTask(date, hour, minute) // Otherwise the click only closes the menu
            }}
            onTimeSlotContextMenu={(e, date, hour, minute) => {
              e.preventDefault()
              // Store date in context menu metadata for later use
              const timeLabel = `${hour.toString().padStart(2, '0')}:${minute.toString().padStart(2, '0')}`
              setContextMenu({ 
                x: e.clientX, 
                y: e.clientY, 
                type: 'time-slot', 
                timeLabel,
                day: date.toISOString() // Store date as ISO string
              })
            }}
            onDragTask={handleDragTask}
            onDropToBacklog={handleDropTaskToBacklog}
          />
        </section>

        {isAssistantOpen ? (
          <Sidebar
            label="AI Assistant"
            width={assistantWidth}
            defaultWidth={DEFAULT_ASSISTANT_WIDTH}
            onResize={setAssistantWidth}
          >
            <AIAssistant onScheduleChanged={refreshSchedule} />
          </Sidebar>
        ) : (
          isBacklogShown && (
            <Sidebar
              label="Backlog"
              width={backlogWidth}
              defaultWidth={DEFAULT_BACKLOG_WIDTH}
              onResize={setBacklogWidth}
            >
              <div className="custom-scrollbar h-full overflow-y-auto p-4">
                <BacklogPanel
                  theme={theme}
                  onTaskClick={handleScheduleBacklogTask}
                  onTaskCalendarDrop={handleDropBacklogTaskToCalendar}
                  onTaskContextMenu={(e, taskId, taskTitle) => {
                    e.preventDefault()
                    setContextMenu({ x: e.clientX, y: e.clientY, type: 'backlog-task', taskId, taskTitle })
                  }}
                  onAddTask={handleCreateTask}
                  onRestoreTask={(taskId) => handleSetStatus(taskId, 'backlog')}
                />
              </div>
            </Sidebar>
          )
        )}
      </main>

      {settings && !settings.is_set_up && <SetupDialog theme={theme} settings={settings} />}
      {settingsOpen && <SettingsPanel theme={theme} onClose={() => setSettingsOpen(false)} />}

      {/* Context Menu */}
      {contextMenu && (() => {
        // Check if we're already on current week
        const today = new Date()
        today.setHours(0, 0, 0, 0)
        const day = today.getDay()
        const diff = today.getDate() - day + (day === 0 ? -6 : 1) // Monday as first day
        const monday = new Date(today)
        monday.setDate(diff)
        monday.setHours(0, 0, 0, 0)
        
        return (
          <ContextMenu
            x={contextMenu.x}
            y={contextMenu.y}
            onClose={closeContextMenu}
            theme={theme}
            items={
              contextMenu.type === 'day'
                ? [
                    { label: `View ${contextMenu.day}`, action: () => handleViewDay(contextMenu.day!) },
                    { label: 'Add to Backlog', action: handleCreateTask }
                  ]
                : contextMenu.type === 'week'
                ? [
                    { label: 'Full screen (F11)', action: handleToggleFullscreen },
                    { label: isBacklogShown ? 'Hide Backlog' : 'Show Backlog', action: toggleBacklog },
                    { label: 'Add Task', action: handleCreateTask }
                  ]
                : contextMenu.type === 'backlog-task'
                ? [
                    { label: 'Schedule', action: () => handleScheduleBacklogTask(contextMenu.taskId) },
                    { label: 'Mark as Done', action: () => handleSetStatus(contextMenu.taskId, 'done') },
                    { label: 'Edit', action: () => handleEditTask(contextMenu.taskId) },
                    { label: 'Delete', action: () => handleDeleteTask(contextMenu.taskId) }
                  ]
                : contextMenu.type === 'time-slot'
                ? [
                    { label: `Schedule at ${formatTimeOfDay(contextMenu.timeLabel ?? '00:00', timeFormat)}`, action: () => {
                      const [hour, minute] = contextMenu.timeLabel?.split(':').map(Number) || [0, 0]
                      const date = contextMenu.day ? new Date(contextMenu.day) : new Date()
                      handleScheduleTask(date, hour, minute)
                    }}
                  ]
                : contextMenu.type === 'scheduled-task'
                ? getScheduledTaskMenu(contextMenu.taskId)
                : []
            }
          />
        )
      })()}

      {/* Create Task Modal */}
      {createTaskModal.show && (
        <CreateTaskModal
          theme={theme}
          onClose={() => setCreateTaskModal({ show: false })}
          onCreate={async (task) => {
            try {
              await createTask(task)
              await fetchTasks() // Refresh backlog
              // Refresh calendar with current week to see newly created tasks
              await fetchWeek()
            } catch (error) {
              addToast(getErrorMessage(error, 'Failed to create task.'), 'error')
              throw error
            }
          }}
          defaultTime={createTaskModal.defaultTime}
        />
      )}

      {/* Edit Task Modal */}
      {editedTask && (
        <EditTaskModal
          theme={theme}
          task={editedTask}
          onClose={() => setEditTaskModal({ show: false, taskId: null })}
          onUpdate={async (taskId, updates) => {
            try {
              await updateTask(taskId, updates)
              await fetchTasks() // Refresh backlog
              // Refresh calendar with current displayed week
              await fetchWeek()
            } catch (error) {
              addToast(getErrorMessage(error, 'Failed to update task.'), 'error')
              throw error
            }
          }}
        />
      )}

      {/* Schedule Task Modal */}
      {scheduleTaskModal.show && scheduleTaskModal.taskId && (() => {
        const task = useTaskStore.getState().tasks.find(t => t.id === scheduleTaskModal.taskId)
        return task ? (
          <ScheduleTaskModal
            theme={theme}
            timeFormat={timeFormat}
            taskTitle={task.title}
            taskDuration={task.duration_minutes || 60}
            suggestedStart={getFirstStart(task)}
            onClose={() => setScheduleTaskModal({ show: false, taskId: null })}
            onSchedule={async (date, hour, minute) => {
              try {
                const startDate = new Date(date)
                startDate.setHours(hour, minute, 0, 0)
              
              const endDate = new Date(startDate)
              endDate.setMinutes(endDate.getMinutes() + (task.duration_minutes || 60))

              await scheduleTask(scheduleTaskModal.taskId!, formatDateTime(startDate), formatDateTime(endDate))
              await fetchTasks() // Refresh backlog
              setCurrentWeek(startDate) // Shows where the task went
              if (focusedDay) setFocusedDay(DAY_NAMES[(startDate.getDay() + 6) % 7])
            } catch (error) {
              addToast(getErrorMessage(error, 'Failed to schedule task.'), 'error')
              throw error
            }
          }}
          />
        ) : null
      })()}

      <UpdateDialog />
      {/* Toast Notifications */}
      <ToastContainer />
    </div>
  )
}

export default App
