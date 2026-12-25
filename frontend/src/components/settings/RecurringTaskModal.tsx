import React, { useState, useEffect } from 'react';
import { recurringTemplateService, RecurringTemplate, RecurringTemplateCreate, SavedRecurringTemplate } from '../../services/recurringTemplateService';
import { useToastStore } from '../../store/useToastStore';
import ReminderField from '../tasks/ReminderField';
import Backdrop from '../ui/Backdrop';

interface RecurringTaskModalProps {
  isOpen: boolean;
  onClose: () => void;
  template?: RecurringTemplate | null;
  onSuccess: () => void;
}

const WEEKDAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];

export const RecurringTaskModal: React.FC<RecurringTaskModalProps> = ({
  isOpen,
  onClose,
  template,
  onSuccess,
}) => {
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [time, setTime] = useState('08:00');
  const [duration, setDuration] = useState(30);
  const [recurrenceType, setRecurrenceType] = useState<'daily' | 'weekly'>('daily');
  const [selectedDays, setSelectedDays] = useState<number[]>([]);
  const [isFixed, setIsFixed] = useState(false);
  const [reminder, setReminder] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  
  const addToast = useToastStore((state) => state.addToast);

  useEffect(() => {
    if (template) {
      setTitle(template.title);
      setDescription(template.description || '');
      setTime(template.time);
      setDuration(template.duration_minutes);
      setRecurrenceType(template.recurrence_type as 'daily' | 'weekly');
      setSelectedDays(template.recurrence_pattern?.days || []);
      setIsFixed(template.is_fixed || false);
      setReminder(template.reminder_minutes ?? null);
    } else {
      // Reset for new template
      setTitle('');
      setDescription('');
      setTime('08:00');
      setDuration(30);
      setRecurrenceType('daily');
      setSelectedDays([]);
      setIsFixed(false);
      setReminder(null);
    }
  }, [template, isOpen]);

  const handleDayToggle = (dayIndex: number) => {
    setSelectedDays((prev) =>
      prev.includes(dayIndex)
        ? prev.filter((d) => d !== dayIndex)
        : [...prev, dayIndex].sort((a, b) => a - b)
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    
    if (!title.trim()) {
      addToast('Please enter a title', 'error');
      return;
    }

    if (recurrenceType === 'weekly' && selectedDays.length === 0) {
      addToast('Please select at least one day for weekly recurrence', 'error');
      return;
    }

    setLoading(true);

    try {
      const data: RecurringTemplateCreate = {
        title: title.trim(),
        description: description.trim() || undefined,
        time,
        duration_minutes: duration,
        recurrence_type: recurrenceType,
        recurrence_pattern: recurrenceType === 'weekly' ? { days: selectedDays } : undefined,
        is_active: true,
        is_fixed: isFixed,
        reminder_minutes: reminder,
      };

      let saved: SavedRecurringTemplate;
      if (template) {
        saved = await recurringTemplateService.update(template.id, data);
        addToast('Recurring task updated successfully!', 'success');
      } else {
        saved = await recurringTemplateService.create(data);
        addToast('Recurring task created successfully!', 'success');
      }

      if (saved.conflict_dates.length > 0) {
        const days = saved.conflict_dates.length;
        addToast(`Skipped on ${days} day${days !== 1 ? 's' : ''}: the time is already taken`, 'info');
      }

      onSuccess();
      onClose();
    } catch (error) {
      console.error('Failed to save recurring template:', error);
      const errorMessage = error instanceof Error ? error.message : 'Failed to save recurring task. Please try again.';
      addToast(errorMessage, 'error');
    } finally {
      setLoading(false);
    }
  };

  if (!isOpen) return null;

  return (
    <Backdrop onClose={onClose}>
      <div className="bg-white dark:bg-slate-800 rounded-2xl shadow-2xl max-w-md w-full max-h-[90vh] overflow-y-auto">
        <div className="p-6">
          <div className="flex items-center justify-between mb-6">
            <h2 className="text-xl font-bold text-slate-900 dark:text-white">
              {template ? 'Edit' : 'New'} Recurring Task
            </h2>
            <button
              onClick={onClose}
              className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-300 text-2xl leading-none"
            >
              ×
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {/* Title */}
            <div>
              <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">
                Title *
              </label>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., Breakfast, Gym, Sleep"
                className="w-full px-3 py-2 border border-slate-300 dark:border-slate-600 rounded-lg bg-white dark:bg-slate-700 text-slate-900 dark:text-white focus:ring-2 focus:ring-accent-500 focus:border-transparent"
                required
              />
            </div>

            {/* Description */}
            <div>
              <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">
                Description
              </label>
              <textarea
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Optional details"
                rows={2}
                className="w-full px-3 py-2 border border-slate-300 dark:border-slate-600 rounded-lg bg-white dark:bg-slate-700 text-slate-900 dark:text-white focus:ring-2 focus:ring-accent-500 focus:border-transparent resize-none"
              />
            </div>

            {/* Time & Duration */}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">
                  Time *
                </label>
                <input
                  type="time"
                  value={time}
                  onChange={(e) => setTime(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 dark:border-slate-600 rounded-lg bg-white dark:bg-slate-700 text-slate-900 dark:text-white focus:ring-2 focus:ring-accent-500 focus:border-transparent dark:[color-scheme:dark]"
                  required
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">
                  Duration (min) *
                </label>
                <input
                  type="text"
                  inputMode="numeric"
                  value={duration}
                  onChange={(e) => {
                    const val = e.target.value.replace(/\D/g, '')
                    setDuration(parseInt(val) || 30)
                  }}
                  placeholder="30"
                  className="w-full px-3 py-2 border border-slate-300 dark:border-slate-600 rounded-lg bg-white dark:bg-slate-700 text-slate-900 dark:text-white focus:ring-2 focus:ring-accent-500 focus:border-transparent [color-scheme:dark]"
                  required
                />
              </div>
            </div>

            {/* Recurrence Type */}
            <div>
              <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-2">
                Recurrence *
              </label>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => setRecurrenceType('daily')}
                  className={`flex-1 py-2 px-4 rounded-lg font-medium transition-all ${
                    recurrenceType === 'daily'
                      ? 'bg-accent-600 text-on-accent'
                      : 'bg-slate-100 dark:bg-slate-700 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-600'
                  }`}
                >
                  Daily
                </button>
                <button
                  type="button"
                  onClick={() => setRecurrenceType('weekly')}
                  className={`flex-1 py-2 px-4 rounded-lg font-medium transition-all ${
                    recurrenceType === 'weekly'
                      ? 'bg-accent-600 text-on-accent'
                      : 'bg-slate-100 dark:bg-slate-700 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-600'
                  }`}
                >
                  Weekly
                </button>
              </div>
            </div>

            {/* Weekly Day Picker */}
            {recurrenceType === 'weekly' && (
              <div>
                <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-2">
                  Days of Week *
                </label>
                <div className="grid grid-cols-7 gap-1">
                  {WEEKDAY_NAMES.map((day, index) => (
                    <button
                      key={index}
                      type="button"
                      onClick={() => handleDayToggle(index)}
                      className={`py-2 px-1 rounded-lg text-xs font-medium transition-all ${
                        selectedDays.includes(index)
                          ? 'bg-accent-600 text-on-accent'
                          : 'bg-slate-100 dark:bg-slate-700 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-600'
                      }`}
                    >
                      {day.slice(0, 3)}
                    </button>
                  ))}
                </div>
              </div>
            )}

            <ReminderField value={reminder} onChange={setReminder} />

            {/* Fixed Anchor Checkbox */}
            <div className="flex items-center gap-2">
              <input
                type="checkbox"
                id="isFixedTemplate"
                checked={isFixed}
                onChange={(e) => setIsFixed(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300 text-accent-600 focus:ring-2 focus:ring-accent-500"
              />
              <label htmlFor="isFixedTemplate" className="text-sm text-slate-700 dark:text-slate-300">
                Generate fixed anchors
                <span className="ml-1 text-xs text-slate-500">(tasks cannot be moved by AI)</span>
              </label>
            </div>

            {/* Submit Buttons */}
            <div className="flex gap-2 pt-4">
              <button
                type="button"
                onClick={onClose}
                className="flex-1 py-2 px-4 border border-slate-300 dark:border-slate-600 text-slate-700 dark:text-slate-300 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-700 transition-colors"
                disabled={loading}
              >
                Cancel
              </button>
              <button
                type="submit"
                className="flex-1 py-2 px-4 bg-accent-600 text-on-accent rounded-lg hover:bg-accent-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                disabled={loading}
              >
                {loading ? 'Saving...' : template ? 'Update' : 'Create'}
              </button>
            </div>
          </form>
        </div>
      </div>
    </Backdrop>
  );
};
