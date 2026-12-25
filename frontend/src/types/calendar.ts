// Calendar Types

export interface Settings {
  id: number
  work_start_time: string  // HH:MM
  work_end_time: string    // HH:MM
  weekend_days: number[]   // 0=Monday, 6=Sunday
  daily_task_hours: number // Most hours of tasks the assistant plans for a day
  is_set_up: boolean       // The setup dialog was finished or skipped
  reminder_minutes: number // Before a task starts, -1 for never. Desktop app only
  reminds_at_start: boolean // Once more when the task starts
  stays_in_tray: boolean   // After closing the window. Desktop app only
}

export interface SettingsUpdate {
  work_start_time: string
  work_end_time: string
  weekend_days: number[]
  daily_task_hours: number
  is_set_up: boolean
  reminder_minutes: number
  reminds_at_start: boolean
  stays_in_tray: boolean
}
