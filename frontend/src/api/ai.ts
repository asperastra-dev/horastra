import { apiFetch } from './client'
import { AIApplyResponse, AIPlan, AIPlanRequest, AIPlanResponse, LLMSettings } from '../types/ai'

export const aiApi = {
  async getSettings(): Promise<LLMSettings> {
    return apiFetch<LLMSettings>('/ai/settings')
  },

  async updateSettings(provider: string, model: string, serverPath: string): Promise<LLMSettings> {
    return apiFetch<LLMSettings>('/ai/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ provider, model, server_path: serverPath }),
    })
  },

  async saveKey(provider: string, key: string): Promise<LLMSettings> {
    return apiFetch<LLMSettings>(`/ai/keys/${encodeURIComponent(provider)}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ key }),
    })
  },

  async deleteKey(provider: string): Promise<LLMSettings> {
    return apiFetch<LLMSettings>(`/ai/keys/${encodeURIComponent(provider)}`, { method: 'DELETE' })
  },

  // Asks the provider itself, so a failure tells why it cannot be used
  async getModels(provider: string): Promise<string[]> {
    return apiFetch<string[]>(`/ai/models?provider=${encodeURIComponent(provider)}`)
  },

  // Loads the model if the app runs it itself, so that the first answer comes sooner
  async warmUp(): Promise<void> {
    await apiFetch<null>('/ai/warmup', { method: 'POST' })
  },

  async requestPlan(request: AIPlanRequest, signal: AbortSignal): Promise<AIPlanResponse> {
    const response = await apiFetch<AIPlanResponse>('/ai/plan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(request),
      signal,
    })

    if (!response.success) {
      throw new Error(response.error || 'Failed to generate AI plan')
    }

    return response
  },

  async applyPlan(plan: AIPlan): Promise<AIApplyResponse> {
    const response = await apiFetch<AIApplyResponse>('/ai/apply', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ plan }),
    })

    if (!response.success) {
      throw new Error(response.error || 'Failed to apply AI plan')
    }

    return response
  },

  async undoPlan(undoId: string): Promise<void> {
    await apiFetch<null>('/ai/undo', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ undo_id: undoId }),
    })
  },
}
