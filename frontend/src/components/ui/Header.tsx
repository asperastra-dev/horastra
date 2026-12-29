import { MouseEvent, ReactNode } from 'react'
import { ChevronLeft, ChevronRight, Download, Loader2, Maximize, PanelRight, Plus, Settings, Sparkles } from 'lucide-react'

import LiveClock from './LiveClock'
import { useAIStore } from '../../store/useAIStore'
import { useCalendarStore } from '../../store/useCalendarStore'
import { useUpdateStore } from '../../store/useUpdateStore'

type HeaderProps = {
  focusedDate: Date | null // Set in the single-day view
  backlogHidden: boolean
  onNavigateDay: (direction: 'prev' | 'next') => void
  onBackToWeek: () => void
  onToggleBacklog: () => void
  onToggleFullscreen: () => void
  onContextMenu: (e: MouseEvent) => void
  onAddTask: () => void
  onOpenSettings: () => void
}

type IconButtonProps = { title: string; onClick: () => void; children: ReactNode }

const IconButton = ({ title, onClick, children }: IconButtonProps) => (
  <button
    title={title}
    aria-label={title}
    onClick={onClick}
    className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-slate-600 hover:bg-slate-200 dark:text-slate-300 dark:hover:bg-slate-800"
  >
    {children}
  </button>
)

const outlineButton =
  'flex h-9 shrink-0 items-center gap-2 whitespace-nowrap rounded-lg border border-slate-300 px-3 text-sm font-medium hover:bg-slate-200 dark:border-slate-700 dark:hover:bg-slate-800'

/** "Dec 21 – 27, 2026", or both months when the week spans two */
const formatWeek = (monday: Date): string => {
  const sunday = new Date(monday)
  sunday.setDate(sunday.getDate() + 6)
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  }).formatRange(monday, sunday)
}

const Header = ({
  focusedDate,
  backlogHidden,
  onNavigateDay,
  onBackToWeek,
  onToggleBacklog,
  onToggleFullscreen,
  onContextMenu,
  onAddTask,
  onOpenSettings,
}: HeaderProps) => {
  const { currentWeek, navigateWeek, setCurrentWeek, showClock, timeFormat } = useCalendarStore()
  const { isOpen: isAssistantOpen, pendingPrompt, openAssistant, closeAssistant } = useAIStore()
  const isThinking = pendingPrompt !== null
  const { update, setDialogOpen } = useUpdateStore()

  const unit = focusedDate ? 'day' : 'week'
  const navigate = focusedDate ? onNavigateDay : navigateWeek
  const title = focusedDate
    ? focusedDate.toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' })
    : formatWeek(currentWeek)

  return (
    <header
      className="app-header flex items-center gap-2 border-b border-slate-200 px-4 py-2.5 dark:border-slate-800"
      onContextMenu={(e) => {
        e.preventDefault()
        onContextMenu(e)
      }}
    >
      {focusedDate ? (
        <button onClick={onBackToWeek} className={outlineButton}>
          Back to week
        </button>
      ) : (
        <button onClick={() => setCurrentWeek(new Date())} className={outlineButton}>
          Today
        </button>
      )}
      <IconButton title={`Previous ${unit}`} onClick={() => navigate('prev')}>
        <ChevronLeft className="h-5 w-5" />
      </IconButton>
      <IconButton title={`Next ${unit}`} onClick={() => navigate('next')}>
        <ChevronRight className="h-5 w-5" />
      </IconButton>
      <h1 className="ml-1 truncate text-lg font-semibold">{title}</h1>

      <div className="ml-auto flex items-center gap-2">
        {update && (
          <button onClick={() => setDialogOpen(true)} className={outlineButton}>
            <Download className="h-4 w-4 text-accent-600 dark:text-accent-400" />
            Update available
          </button>
        )}
        {showClock && <LiveClock timeFormat={timeFormat} />}
        <button onClick={onAddTask} className={outlineButton}>
          <Plus className="h-4 w-4" />
          Add task
        </button>
        <button
          onClick={isAssistantOpen ? closeAssistant : openAssistant}
          title="AI Assistant"
          aria-expanded={isAssistantOpen}
          className="flex h-9 shrink-0 items-center gap-2 whitespace-nowrap rounded-lg bg-accent-700 px-3 text-sm font-medium text-on-accent hover:bg-accent-800"
        >
          {isThinking ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
          {isThinking ? 'Thinking...' : 'Ask AI'}
        </button>
        <IconButton title={backlogHidden ? 'Show backlog' : 'Hide backlog'} onClick={onToggleBacklog}>
          <PanelRight className="h-5 w-5" />
        </IconButton>
        <IconButton title="Full screen (F11)" onClick={onToggleFullscreen}>
          <Maximize className="h-5 w-5" />
        </IconButton>
        <IconButton title="Settings" onClick={onOpenSettings}>
          <Settings className="h-5 w-5" />
        </IconButton>
      </div>
    </header>
  )
}

export default Header
