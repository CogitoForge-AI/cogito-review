const baseUrl = import.meta.env.VITE_API_URL ?? "/api/v1"

export class ApiError extends Error {
  status: number
  body: string

  constructor(status: number, body: string) {
    super(`API error ${status}: ${body}`)
    this.name = "ApiError"
    this.status = status
    this.body = body
  }
}

export function apiErrorMessage(error: unknown, fallback: string): string {
  if (!(error instanceof ApiError)) {
    return fallback
  }
  try {
    const parsed = JSON.parse(error.body) as {
      detail?: string | { message?: string }
    }
    const detail = parsed.detail
    if (typeof detail === "string" && detail.trim()) {
      return detail
    }
    if (
      detail &&
      typeof detail === "object" &&
      typeof detail.message === "string" &&
      detail.message.trim()
    ) {
      return detail.message
    }
  } catch {
    // ignore malformed error bodies
  }
  return fallback
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers)
  if (init?.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json")
  }

  const response = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers,
    credentials: "include",
  })

  if (response.status === 401 && typeof window !== "undefined") {
    const onLoginPage = window.location.pathname === "/login"
    if (!onLoginPage) {
      const returnTo = encodeURIComponent(
        window.location.pathname + window.location.search,
      )
      window.location.href = `/login?return_to=${returnTo}`
    }
  }

  if (!response.ok) {
    const body = await response.text()
    throw new ApiError(response.status, body)
  }

  if (response.status === 204) {
    return undefined as T
  }

  return response.json() as Promise<T>
}

export function apiBaseUrl(): string {
  return baseUrl.replace(/\/api\/v1$/, "")
}
