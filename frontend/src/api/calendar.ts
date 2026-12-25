import { Task } from '../types/task'
import { Settings, SettingsUpdate } from '../types/calendar'
import { apiFetch } from './client'

export const calendarApi = {
  // Get scheduled and done tasks for a specific week
  async getWeek(startDate: string): Promise<Task[]> {
    return apiFetch<Task[]>(`/calendar/week?start_date=${startDate}`)
  },

  // Settings (Working Hours)
  async getSettings(): Promise<Settings> {
    return apiFetch<Settings>('/settings/')
  },

  async updateSettings(settings: SettingsUpdate): Promise<Settings> {
    return apiFetch<Settings>('/settings/', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(settings),
    })
  },
}
