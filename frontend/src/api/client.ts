const BASE_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export class ApiError extends Error {
  status: number
  detail: unknown

  constructor(status: number, detail: unknown) {
    super(typeof detail === 'string' ? detail : `Request failed (${status})`)
    this.status = status
    this.detail = detail
  }
}

// status 0 means the request never reached the server;
// admin requests pass notifyUnauthorized = false so a 401 there doesn't log the student out.
// Every request sends the student login cookie, which the page's scripts can't read (backend/core/session_cookie.py)
export async function request<T>(path: string, init?: RequestInit, notifyUnauthorized = true): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${BASE_URL}${path}`, { ...init, credentials: 'include' })
  } catch {
    throw new ApiError(0, 'network')
  }

  const body = await response.json().catch(() => null)
  if (!response.ok) {
    if (notifyUnauthorized) checkSession(response.status, body?.detail)
    throw new ApiError(response.status, body?.detail)
  }
  return body as T
}

// matches ACCOUNT_SUSPENDED in backend/core/dependencies.py
export const ACCOUNT_SUSPENDED = 'Account suspended'
// matches TEST_ACCOUNT_OFF: the admin turned this test account off
export const TEST_ACCOUNT_OFF = 'Test account turned off'

// why the session ended: the login ran out, the admin banned the account, or turned the test account off
export type LogoutReason = 'expired' | 'suspended' | 'testOff'

let onUnauthorized: ((reason: LogoutReason) => void) | null = null

// told when a request is refused because the site is closed for maintenance; the session stays
let onMaintenance: (() => void) | null = null

// called when the site closes for maintenance mid-session
export function setMaintenanceHandler(handler: (() => void) | null) {
  onMaintenance = handler
}

// the 503 detail while the site is closed (backend/maintenance/service.py closed_detail)
function isMaintenanceDetail(detail: unknown) {
  return !!detail && typeof detail === 'object' && 'code' in detail && detail.code === 'maintenance'
}

// reacts to an answer that ends the session or means the site is closed
function checkSession(status: number, detail: unknown) {
  if (status === 401) onUnauthorized?.('expired')
  else if (status === 403 && detail === ACCOUNT_SUSPENDED) onUnauthorized?.('suspended')
  else if (status === 403 && detail === TEST_ACCOUNT_OFF) onUnauthorized?.('testOff')
  else if (status === 503 && isMaintenanceDetail(detail)) onMaintenance?.()
}

// App sets this while a student is logged in, so a refused request ends the session
export function setSessionHandler(handleUnauthorized: ((reason: LogoutReason) => void) | null) {
  onUnauthorized = handleUnauthorized
}

// a request that needs the student login; the cookie carries it, like every request
export function authRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  return request<T>(path, init)
}

// a file the API only serves to its owner, so it can't be a plain <a href> or <img src>
export function authBlob(path: string): Promise<Blob> {
  return blobRequest(path, null, true)
}

// token is the admin login, null for the student's (the cookie);
// notifySession is false for the admin panel, whose 401 mustn't log the student out
export async function blobRequest(path: string, token: string | null, notifySession: boolean): Promise<Blob> {
  const headers = new Headers()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  let response: Response
  try {
    response = await fetch(`${BASE_URL}${path}`, { headers, credentials: 'include' })
  } catch {
    throw new ApiError(0, 'network')
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    if (notifySession) checkSession(response.status, body?.detail)
    throw new ApiError(response.status, body?.detail)
  }
  return response.blob()
}

// fetch can't report upload progress, so uploads go through XHR; onProgress gets 0..1
export function authUpload<T>(
  path: string,
  form: FormData,
  onProgress: (fraction: number) => void,
  signal?: AbortSignal,
): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${BASE_URL}${path}`)
    // sends the login cookie
    xhr.withCredentials = true
    xhr.responseType = 'json'

    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(e.loaded / e.total)
    }
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(xhr.response as T)
        return
      }
      checkSession(xhr.status, xhr.response?.detail)
      reject(new ApiError(xhr.status, xhr.response?.detail))
    }
    xhr.onerror = () => reject(new ApiError(0, 'network'))
    xhr.onabort = () => reject(new DOMException('Upload cancelled', 'AbortError'))

    if (signal?.aborted) {
      reject(new DOMException('Upload cancelled', 'AbortError'))
      return
    }
    signal?.addEventListener('abort', () => xhr.abort(), { once: true })
    xhr.send(form)
  })
}
