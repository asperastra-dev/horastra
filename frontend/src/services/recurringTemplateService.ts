import { apiFetch } from '../api/client';

const PATH = '/recurring-templates';

const withBody = (method: string, data: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(data),
});

export interface RecurringTemplate {
  id: number;
  title: string;
  description?: string;
  duration_minutes: number;
  time: string; // HH:MM format
  recurrence_type: 'daily' | 'weekly' | 'monthly';
  recurrence_pattern?: { days?: number[]; dates?: number[] };
  is_active: boolean;
  reminder_minutes?: number | null; // As in Task
  is_fixed?: boolean;
  created_at: string;
  updated_at: string;
}

export interface SavedRecurringTemplate extends RecurringTemplate {
  conflict_dates: string[]; // Upcoming days skipped because the slot is taken
}

export interface RecurringTemplateCreate {
  title: string;
  description?: string;
  duration_minutes: number;
  time: string; // HH:MM format
  recurrence_type: 'daily' | 'weekly' | 'monthly';
  recurrence_pattern?: { days?: number[]; dates?: number[] };
  is_active?: boolean;
  reminder_minutes?: number | null;
  is_fixed?: boolean;
}

export interface RecurringTemplateUpdate {
  title?: string;
  description?: string;
  duration_minutes?: number;
  time?: string;
  recurrence_type?: 'daily' | 'weekly' | 'monthly';
  recurrence_pattern?: { days?: number[]; dates?: number[] };
  is_active?: boolean;
  reminder_minutes?: number | null;
  is_fixed?: boolean;
}

export const recurringTemplateService = {
  getAll: () => apiFetch<RecurringTemplate[]>(`${PATH}/`),

  create: (data: RecurringTemplateCreate) =>
    apiFetch<SavedRecurringTemplate>(`${PATH}/`, withBody('POST', data)),

  update: (id: number, data: RecurringTemplateUpdate) =>
    apiFetch<SavedRecurringTemplate>(`${PATH}/${id}`, withBody('PUT', data)),

  delete: (id: number) => apiFetch<null>(`${PATH}/${id}`, { method: 'DELETE' }),

  // Toggle active status
  toggle: (id: number) =>
    apiFetch<RecurringTemplate>(`${PATH}/${id}/toggle`, { method: 'POST' }),
};
