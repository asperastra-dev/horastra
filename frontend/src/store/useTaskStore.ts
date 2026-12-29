import { create } from 'zustand'
import { Task, TaskCreate, TaskUpdate, TaskStatus } from '../types/task'
import { tasksApi } from '../api/tasks'
import { getLimitWarning } from '../utils/date'
import { useToastStore } from './useToastStore'

interface TaskStore {
  tasks: Task[]
  isLoading: boolean
  isOutOfDate: boolean // The last load failed
  error: string | null

  // Computed getters
  backlogTasks: () => Task[]
  scheduledTasks: () => Task[]
  doneTasks: () => Task[]

  // Actions
  fetchTasks: (status?: TaskStatus) => Promise<void>
  createTask: (data: TaskCreate) => Promise<Task>
  updateTask: (id: number, data: TaskUpdate) => Promise<Task>
  deleteTask: (id: number) => Promise<void>
  moveToBacklog: (id: number) => Promise<void>
  scheduleTask: (id: number, start_time: string, end_time: string) => Promise<void>
}

// The user may plan outside the limits, but should notice it
const warnAboutLimits = (task: Task, before?: Task) => {
  const isSame =
    before?.start_time === task.start_time &&
    before?.not_before === task.not_before &&
    before?.deadline === task.deadline
  const warning = getLimitWarning(task)
  if (warning && !isSame) useToastStore.getState().addToast(warning, 'info')
}

export const useTaskStore = create<TaskStore>((set, get) => ({
  tasks: [],
  isLoading: false,
  isOutOfDate: false,
  error: null,

  // Computed getters
  backlogTasks: () => get().tasks.filter(t => t.status === 'backlog'),
  scheduledTasks: () => get().tasks.filter(t => t.status === 'scheduled'),
  doneTasks: () => get().tasks.filter(t => t.status === 'done'),

  // Fetch all tasks (or filtered by status)
  fetchTasks: async (status?: TaskStatus) => {
    set({ isLoading: true, error: null })
    try {
      const tasks = await tasksApi.getTasks(status)
      set({ tasks, isLoading: false, isOutOfDate: false })
    } catch (error) {
      set({ isOutOfDate: true, error: (error as Error).message, isLoading: false })
    }
  },

  // Create a new task
  createTask: async (data: TaskCreate) => {
    set({ isLoading: true, error: null })
    try {
      const newTask = await tasksApi.createTask(data)
      set(state => ({ 
        tasks: [...state.tasks, newTask],
        isLoading: false 
      }))
      warnAboutLimits(newTask)
      return newTask
    } catch (error) {
      set({ error: (error as Error).message, isLoading: false })
      throw error
    }
  },

  // Update an existing task
  updateTask: async (id: number, data: TaskUpdate) => {
    set({ isLoading: true, error: null })
    try {
      const before = get().tasks.find(t => t.id === id)
      const updatedTask = await tasksApi.updateTask(id, data)
      set(state => ({
        tasks: state.tasks.map(t => t.id === id ? updatedTask : t),
        isLoading: false
      }))
      warnAboutLimits(updatedTask, before)
      return updatedTask
    } catch (error) {
      set({ error: (error as Error).message, isLoading: false })
      throw error
    }
  },

  // Delete a task
  deleteTask: async (id: number) => {
    set({ isLoading: true, error: null })
    try {
      await tasksApi.deleteTask(id)
      set(state => ({
        tasks: state.tasks.filter(t => t.id !== id),
        isLoading: false
      }))
    } catch (error) {
      set({ error: (error as Error).message, isLoading: false })
      throw error
    }
  },

  // Move task to backlog (unschedule)
  moveToBacklog: async (id: number) => {
    await get().updateTask(id, {
      status: 'backlog',
      start_time: undefined,
      end_time: undefined
    })
  },

  // Schedule a task
  scheduleTask: async (id: number, start_time: string, end_time: string) => {
    await get().updateTask(id, {
      status: 'scheduled',
      start_time,
      end_time
    })
  },
}))
