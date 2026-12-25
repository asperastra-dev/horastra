import React, { useEffect, useState } from 'react';
import { recurringTemplateService, RecurringTemplate } from '../../services/recurringTemplateService';
import { useToastStore } from '../../store/useToastStore';
import { ConfirmModal } from '../ui/ConfirmModal';
import ContextMenu from '../ui/ContextMenu';

interface RecurringTasksPanelProps {
  onOpenModal: (template?: RecurringTemplate) => void;
}

export const RecurringTasksPanel: React.FC<RecurringTasksPanelProps> = ({ onOpenModal }) => {
  const [templates, setTemplates] = useState<RecurringTemplate[]>([]);
  const [loading, setLoading] = useState(true);
  const [deleteConfirm, setDeleteConfirm] = useState<{ isOpen: boolean; template: RecurringTemplate | null }>({
    isOpen: false,
    template: null,
  });
  const [contextMenu, setContextMenu] = useState<{ isOpen: boolean; x: number; y: number; template: RecurringTemplate | null }>({
    isOpen: false,
    x: 0,
    y: 0,
    template: null,
  });
  const addToast = useToastStore((state) => state.addToast);

  const loadTemplates = async () => {
    try {
      const data = await recurringTemplateService.getAll();
      setTemplates(data);
    } catch (error) {
      console.error('Failed to load recurring templates:', error);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadTemplates();
  }, []);

  const handleContextMenu = (e: React.MouseEvent, template: RecurringTemplate) => {
    e.preventDefault();
    setContextMenu({ isOpen: true, x: e.clientX, y: e.clientY, template });
  };

  const handleToggle = async (id: number) => {
    try {
      await recurringTemplateService.toggle(id);
      await loadTemplates();
      // Refresh calendar to show/hide tasks
      window.dispatchEvent(new CustomEvent('recurring-tasks-updated'));
      addToast('Recurring task toggled', 'success');
    } catch (error) {
      console.error('Failed to toggle template:', error);
      addToast('Failed to toggle task', 'error');
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await recurringTemplateService.delete(id);
      await loadTemplates();
      // Refresh calendar to remove deleted tasks
      window.dispatchEvent(new CustomEvent('recurring-tasks-updated'));
      addToast('Recurring task deleted', 'success');
      setDeleteConfirm({ isOpen: false, template: null });
    } catch (error) {
      console.error('Failed to delete template:', error);
      addToast('Failed to delete task', 'error');
    }
  };

  const formatRecurrenceType = (type: string, pattern?: RecurringTemplate['recurrence_pattern']) => {
    if (type === 'daily') return 'Every day';
    if (type === 'weekly' && pattern?.days) {
      const dayNames = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
      const days = pattern.days.map((d: number) => dayNames[d]).join(', ');
      return `Weekly: ${days}`;
    }
    return type.charAt(0).toUpperCase() + type.slice(1);
  };

  if (loading) {
    return <div className="text-sm text-slate-500 dark:text-slate-400">Loading...</div>;
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-4">
        <div>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            Tasks that repeat daily or weekly. Right-click one to edit or pause it.
          </p>
        </div>
        <button
          onClick={() => onOpenModal()}
          className="shrink-0 rounded-lg bg-accent-700 px-4 py-2 text-sm font-medium text-on-accent hover:bg-accent-800"
        >
          New template
        </button>
      </div>

      {templates.length === 0 ? (
        <div className="text-sm text-slate-500 dark:text-slate-400 text-center py-4">
          No recurring tasks yet. Create one with "New template".
        </div>
      ) : (
        <div className="space-y-2">
          {templates.map((template) => (
            <div
              key={template.id}
              onContextMenu={(e) => handleContextMenu(e, template)}
              className={`p-3 rounded-lg border transition-all cursor-pointer ${
                template.is_active
                  ? 'bg-slate-50 dark:bg-slate-800 border-slate-200 dark:border-slate-700'
                  : 'bg-slate-100 dark:bg-slate-900 border-slate-200 dark:border-slate-700 opacity-60'
              }`}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <h4 className="text-sm font-medium text-slate-900 dark:text-white truncate">
                      {template.title}
                    </h4>
                    {!template.is_active && (
                      <span className="text-xs px-1.5 py-0.5 bg-slate-200 dark:bg-slate-700 text-slate-600 dark:text-slate-400 rounded">
                        Paused
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-2 mt-1.5">
                    <span className="text-xs text-slate-900 dark:text-white font-medium bg-slate-200 dark:bg-slate-700 px-2 py-0.5 rounded">
                      {template.time}
                    </span>
                    <span className="text-xs text-slate-600 dark:text-slate-400">
                      {formatRecurrenceType(template.recurrence_type, template.recurrence_pattern)}
                    </span>
                    <span className="text-xs text-slate-600 dark:text-slate-400">•</span>
                    <span className="text-xs text-slate-600 dark:text-slate-400">
                      {template.duration_minutes}min
                    </span>
                  </div>
                  {template.description && (
                    <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 line-clamp-1">
                      {template.description}
                    </p>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {contextMenu.isOpen && (
        <>
          <div className="fixed inset-0 z-40" onClick={() => setContextMenu({ ...contextMenu, isOpen: false })} />
          <ContextMenu
            x={contextMenu.x}
            y={contextMenu.y}
            theme={document.documentElement.classList.contains('dark') ? 'dark' : 'light'}
            items={[
              {
                label: contextMenu.template?.is_active ? 'Pause' : 'Resume',
                action: () => {
                  if (contextMenu.template) handleToggle(contextMenu.template.id);
                  setContextMenu({ ...contextMenu, isOpen: false });
                },
              },
              {
                label: 'Edit',
                action: () => {
                  if (contextMenu.template) onOpenModal(contextMenu.template);
                  setContextMenu({ ...contextMenu, isOpen: false });
                },
              },
              {
                label: 'Delete',
                action: () => {
                  if (contextMenu.template) {
                    setDeleteConfirm({ isOpen: true, template: contextMenu.template });
                  }
                  setContextMenu({ ...contextMenu, isOpen: false });
                },
              },
            ]}
          />
        </>
      )}

      <ConfirmModal
        isOpen={deleteConfirm.isOpen}
        title="Delete Recurring Task?"
        message={`Are you sure you want to delete "${deleteConfirm.template?.title}"? This action cannot be undone.`}
        confirmText="Delete"
        cancelText="Cancel"
        type="danger"
        onConfirm={() => deleteConfirm.template && handleDelete(deleteConfirm.template.id)}
        onCancel={() => setDeleteConfirm({ isOpen: false, template: null })}
      />
    </div>
  );
};
