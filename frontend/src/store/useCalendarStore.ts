import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import { Task } from '../types/task'
import { Settings } from '../types/calendar'
import { calendarApi } from '../api/calendar'
import { formatDate, getMonday } from '../utils/date'

interface CalendarStore {
  // Current week start date (Monday)
  currentWeek: Date
  scheduledTasks: Task[]
  settings: Settings | null
  isLoading: boolean
  isOutOfDate: boolean // The last load of the week failed
  error: string | null
  
  // UI preferences
  timeFormat: '12h' | '24h'
  showClock: boolean
  showNonWorkingTime: boolean
  hideNonWorkingHours: boolean
  
  // Actions
  fetchWeek: () => Promise<void>
  fetchSettings: () => Promise<void>
  updateSettings: (settings: Partial<Settings>) => Promise<void>
  navigateWeek: (direction: 'prev' | 'next') => void
  setCurrentWeek: (date: Date) => void
  setTimeFormat: (format: '12h' | '24h') => void
  setShowClock: (show: boolean) => void
  setShowNonWorkingTime: (show: boolean) => void
  setHideNonWorkingHours: (hide: boolean) => void
}

export const useCalendarStore = create<CalendarStore>()(persist((set, get) => ({
  currentWeek: getMonday(new Date()),
  scheduledTasks: [],
  settings: null,
  isLoading: false,
  isOutOfDate: false,
  error: null,
  timeFormat: '24h',
  showClock: true,
  showNonWorkingTime: true,
  hideNonWorkingHours: false,

  // Fetch the displayed week
  fetchWeek: async () => {
    const week = get().currentWeek
    set({ isLoading: true, error: null })
    try {
      const tasks = await calendarApi.getWeek(formatDate(week))
      // The user may have moved on to another week meanwhile
      if (get().currentWeek !== week) return
      set({ scheduledTasks: tasks, isLoading: false, isOutOfDate: false })
    } catch (error) {
      if (get().currentWeek !== week) return
      set({ isOutOfDate: true, error: (error as Error).message, isLoading: false })
    }
  },

  // Fetch settings (working hours)
  fetchSettings: async () => {
    try {
      const settings = await calendarApi.getSettings()
      set({ settings })
    } catch (error) {
      console.error('Failed to fetch settings:', error)
    }
  },

  // Update settings
  updateSettings: async (updates: Partial<Settings>) => {
    const current = get().settings
    if (!current) return
    
    const updated = await calendarApi.updateSettings({
      work_start_time: updates.work_start_time || current.work_start_time,
      work_end_time: updates.work_end_time || current.work_end_time,
      weekend_days: updates.weekend_days || current.weekend_days,
      daily_task_hours: updates.daily_task_hours || current.daily_task_hours,
      is_set_up: updates.is_set_up ?? current.is_set_up,
      reminder_minutes: updates.reminder_minutes ?? current.reminder_minutes,
      reminds_at_start: updates.reminds_at_start ?? current.reminds_at_start,
      stays_in_tray: updates.stays_in_tray ?? current.stays_in_tray,
    })
    set({ settings: updated })
  },

  // Navigate to previous or next week
  navigateWeek: (direction: 'prev' | 'next') => {
    const current = get().currentWeek
    const newDate = new Date(current)
    newDate.setDate(current.getDate() + (direction === 'next' ? 7 : -7))
    set({ currentWeek: getMonday(newDate) })
    // Auto-fetch new week
    get().fetchWeek()
  },

  // Set specific week
  setCurrentWeek: (date: Date) => {
    const monday = getMonday(date)
    set({ currentWeek: monday })
    get().fetchWeek()
  },

  // Set time format preference
  setTimeFormat: (format: '12h' | '24h') => {
    set({ timeFormat: format })
  },
  
  // Set clock visibility preference
  setShowClock: (show: boolean) => {
    set({ showClock: show })
  },
  
  // Set non-working time visibility preference
  setShowNonWorkingTime: (show: boolean) => {
    set({ showNonWorkingTime: show })
  },
  
  // Set hide non-working hours preference
  setHideNonWorkingHours: (hide: boolean) => {
    set({ hideNonWorkingHours: hide })
  },
}), {
  name: 'calendar-view',
  partialize: ({ timeFormat, showClock, showNonWorkingTime, hideNonWorkingHours }) => ({
    timeFormat,
    showClock,
    showNonWorkingTime,
    hideNonWorkingHours,
  }),
}))
