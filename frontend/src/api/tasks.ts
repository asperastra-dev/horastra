import { Task, TaskCreate, TaskUpdate, TaskStatus } from '../types/task'
import { apiFetch } from './client'

export const tasksApi = {
  // Get all tasks, optionally filtered by status
  async getTasks(status?: TaskStatus): Promise<Task[]> {
    const path = status ? `/tasks/?status=${status}` : '/tasks/'
    return apiFetch<Task[]>(path)
  },

  // Get a single task by ID
  async getTask(id: number): Promise<Task> {
    return apiFetch<Task>(`/tasks/${id}`)
  },

  // Create a new task
  async createTask(data: TaskCreate): Promise<Task> {
    return apiFetch<Task>('/tasks/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    })
  },

  // Update an existing task
  async updateTask(id: number, data: TaskUpdate): Promise<Task> {
    return apiFetch<Task>(`/tasks/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    })
  },

  // Delete a task
  async deleteTask(id: number): Promise<void> {
    await apiFetch<void>(`/tasks/${id}`, {
      method: 'DELETE',
    })
  },
}
