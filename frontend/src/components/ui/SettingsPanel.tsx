import { useState } from 'react'
import { X } from 'lucide-react'

import Backdrop from './Backdrop'
import AIMemorySettings from '../settings/AIMemorySettings'
import { AIModelPanel } from '../settings/AIModelPanel'
import { ExportModal } from '../settings/ExportModal'
import GeneralSettings from '../settings/GeneralSettings'
import { ImportModal } from '../settings/ImportModal'
import { RecurringTaskModal } from '../settings/RecurringTaskModal'
import { RecurringTasksPanel } from '../settings/RecurringTasksPanel'
import WorkingHoursSettings from '../settings/WorkingHoursSettings'
import type { ExportFile } from '../../api/dataTransfer'
import { RecurringTemplate } from '../../services/recurringTemplateService'
import { useAIStore } from '../../store/useAIStore'
import { useCalendarStore } from '../../store/useCalendarStore'
import { useTaskStore } from '../../store/useTaskStore'
import { useToastStore } from '../../store/useToastStore'

const SECTIONS = ['General', 'Working hours', 'Recurring tasks', 'AI model', 'AI memory', 'Data'] as const
type Section = (typeof SECTIONS)[number]

const outlineButton =
  'rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800'

type SettingsPanelProps = {
  theme: 'dark' | 'light'
  onClose: () => void
}

const SettingsPanel = ({ theme, onClose }: SettingsPanelProps) => {
  const [section, setSection] = useState<Section>('General')
  const [openModal, setOpenModal] = useState<'template' | 'export' | 'import' | null>(null)
  const [editingTemplate, setEditingTemplate] = useState<RecurringTemplate | null>(null)
  const [refreshKey, setRefreshKey] = useState(0)
  const fetchTasks = useTaskStore((state) => state.fetchTasks)
  const fetchSettings = useCalendarStore((state) => state.fetchSettings)

  const refreshRecurring = () => {
    setRefreshKey((key) => key + 1)
    window.dispatchEvent(new CustomEvent('recurring-tasks-updated')) // Reloads the calendar
  }

  const handleImported = (file: ExportFile) => {
    useAIStore.getState().forgetUndo()
    if (file.backlog || file.scheduled || file.recurring) useToastStore.getState().forgetActions()
    fetchTasks()
    fetchSettings()
    refreshRecurring()
  }

  return (
    <>
      <Backdrop onClose={onClose} className="z-40">
        <div
          role="dialog"
          aria-label="Settings"
          className="flex h-[620px] max-h-full w-full max-w-3xl overflow-hidden rounded-xl bg-white shadow-2xl dark:bg-slate-900"
        >
          <nav className="w-48 shrink-0 space-y-1 bg-slate-100 p-3 dark:bg-slate-950/60">
            <h2 className="px-3 pb-3 pt-2 text-lg font-semibold">Settings</h2>
            {SECTIONS.map((name) => (
              <button
                key={name}
                aria-current={name === section}
                onClick={() => setSection(name)}
                className={`w-full rounded-lg px-3 py-2 text-left text-sm ${
                  name === section
                    ? 'bg-accent-700 font-medium text-on-accent'
                    : 'hover:bg-slate-200 dark:hover:bg-slate-800'
                }`}
              >
                {name}
              </button>
            ))}
          </nav>

          <div className="flex min-w-0 flex-1 flex-col">
            <div className="flex items-center justify-between px-6 pb-2 pt-5">
              <h3 className="text-lg font-semibold">{section}</h3>
              <button
                onClick={onClose}
                aria-label="Close settings"
                className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-200 dark:text-slate-400 dark:hover:bg-slate-800"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="custom-scrollbar flex-1 overflow-y-auto px-6 pb-6">
              {section === 'General' && <GeneralSettings />}
              {section === 'Working hours' && <WorkingHoursSettings />}
              {section === 'Recurring tasks' && (
                <RecurringTasksPanel
                  key={refreshKey}
                  onOpenModal={(template) => {
                    setEditingTemplate(template ?? null)
                    setOpenModal('template')
                  }}
                />
              )}
              {section === 'AI model' && <AIModelPanel theme={theme} />}
              {section === 'AI memory' && <AIMemorySettings />}
              {section === 'Data' && (
                <div className="space-y-4">
                  <p className="text-sm text-slate-600 dark:text-slate-400">
                    Save your tasks, recurring tasks, working hours and AI memory to a file, or load them from one.
                  </p>
                  <div className="flex gap-3">
                    <button onClick={() => setOpenModal('export')} className={outlineButton}>
                      Export
                    </button>
                    <button onClick={() => setOpenModal('import')} className={outlineButton}>
                      Import
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </Backdrop>

      <RecurringTaskModal
        isOpen={openModal === 'template'}
        onClose={() => {
          setOpenModal(null)
          setEditingTemplate(null)
        }}
        template={editingTemplate}
        onSuccess={refreshRecurring}
      />
      <ExportModal isOpen={openModal === 'export'} onClose={() => setOpenModal(null)} theme={theme} />
      {/* Mounted only while open, so that it never keeps a file from the last time */}
      {openModal === 'import' && (
        <ImportModal onClose={() => setOpenModal(null)} theme={theme} onImported={handleImported} />
      )}
    </>
  )
}

export default SettingsPanel
