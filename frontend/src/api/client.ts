// The built frontend is served by the backend itself, the dev server runs apart from it
const DEFAULT_URL = import.meta.env.PROD ? '/api' : 'http://localhost:8000/api'

export const API_BASE_URL = (import.meta.env.VITE_API_URL || DEFAULT_URL).replace(/\/$/, '')

export class ApiError extends Error {
  status: number
  body: unknown

  constructor(message: string, status: number, body: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.body = body
  }
}

const isRecord = (value: unknown): value is Record<string, unknown> => {
  return typeof value === 'object' && value !== null
}

// The browser says only "Failed to fetch"
const NO_ANSWER = 'Horastra does not answer. Restart it and try again.'

// Pydantic puts this before the text of an error raised in the code
const OWN_CHECK = 'Value error, '

/** "reminder_minutes" to "Reminder minutes" */
const formatFieldName = (name: string) => {
  const words = name.replace(/_/g, ' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}

const extractErrorMessage = (body: unknown, fallback: string) => {
  if (typeof body === 'string' && body.trim()) {
    return body
  }

  if (isRecord(body)) {
    const detail = body.detail
    if (typeof detail === 'string' && detail.trim()) {
      return detail
    }

    if (isRecord(detail) && typeof detail.message === 'string') {
      return detail.message
    }

    // FastAPI validation errors: [{ loc: [...], msg: '...' }]
    if (Array.isArray(detail) && isRecord(detail[0])) {
      const { loc, msg } = detail[0]
      // Our own checks, worded for the user
      if (String(msg).startsWith(OWN_CHECK)) return String(msg).slice(OWN_CHECK.length)
      const field = Array.isArray(loc) ? formatFieldName(loc.slice(1).join(', ')) : ''
      return field ? `${field}: ${msg}` : String(msg)
    }

    const error = body.error
    if (typeof error === 'string' && error.trim()) {
      return error
    }

    const message = body.message
    if (typeof message === 'string' && message.trim()) {
      return message
    }
  }

  return fallback
}

const parseResponseBody = async (response: Response) => {
  if (response.status === 204) {
    return null
  }

  const contentType = response.headers.get('content-type') || ''

  if (contentType.includes('application/json')) {
    return response.json()
  }

  const text = await response.text()
  return text || null
}

export const apiFetch = async <T>(path: string, init: RequestInit = {}): Promise<T> => {
  const url = `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`
  const response = await fetch(url, init).catch((error) => {
    if (init.signal?.aborted) throw error
    throw new Error(NO_ANSWER)
  })
  const body = await parseResponseBody(response)

  if (!response.ok) {
    throw new ApiError(
      extractErrorMessage(body, `Request failed with status ${response.status}`),
      response.status,
      body
    )
  }

  return body as T
}
