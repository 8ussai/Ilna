import { authRequest, request } from './client'

export type Me = {
  id: number
  username: string
  first_name: string
  last_name: string
  email: string
  country: string
  university: string
  college: string
  major: string
  created_at: string
  // turned on by the admin: more summaries, quizzes and storage, and a gold name
  is_premium: boolean
  // the theme color: a preset name, a premium "#rrggbb", or null for the default (see accent.ts)
  accent_color: string | null
  // made by the admin: reads the blogs but can't post, reply, vote or use Contact us; its email isn't real
  is_test: boolean
}

// the logged-in student's own account
export function fetchMe() {
  return authRequest<Me>('/auth/me')
}

// changes the password; the server then logs out every session
export function changePassword(current_password: string, new_password: string) {
  return authRequest<null>('/auth/change-password', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ current_password, new_password }),
  })
}

type RegisterPayload = {
  username: string
  first_name: string
  last_name: string
  email: string
  password: string
  country: string
  university: string
  college: string
  major: string
}

// signs up; a 6-digit code is emailed to verify the address
export function register(payload: RegisterPayload) {
  return request('/auth/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

// register emails a 6-digit code; entering it here verifies the account and logs in (the server sets the cookie)
export async function verifyOtp(email: string, code: string): Promise<void> {
  await request('/auth/verify-otp', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, code }),
  })
}

// emails a new sign-up code
export function resendOtp(email: string) {
  return request<null>('/auth/resend-otp', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email }),
  })
}

// always succeeds for any email or username, so it doesn't tell which accounts exist; a code is emailed if one does
export function forgotPassword(identifier: string) {
  return request<null>('/auth/forgot-password', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ identifier }),
  })
}

// the emailed code and a new password; logs in (the server sets the cookie), and every other session is logged out
export async function resetPassword(identifier: string, code: string, new_password: string): Promise<void> {
  await request('/auth/reset-password', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ identifier, code, new_password }),
  })
}

// login answers 403 with this detail when the password is right but the email was never verified
export function unverifiedEmail(detail: unknown): string | null {
  if (detail && typeof detail === 'object' && 'code' in detail && detail.code === 'email_not_verified' && 'email' in detail) {
    return String(detail.email)
  }
  return null
}

// The backend uses OAuth2PasswordRequestForm, so login is form-encoded, not JSON. The server sets the login cookie.
export async function login(identifier: string, password: string): Promise<void> {
  await request('/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ username: identifier, password }),
  })
}

// clears the login cookie; a request that can't reach the server still logs out here
export async function logout(): Promise<void> {
  await request('/auth/logout', { method: 'POST' }, false).catch(() => {})
}

// The login itself is an HttpOnly cookie the page can't read, so the page keeps only this flag
// to know whether to open the app or the landing page. A stale flag just meets a 401 and logs out.
const LOGGED_IN_KEY = 'ilna-logged-in'

// whether this browser was logged in when the site was last used
export function isLoggedIn(): boolean {
  try {
    return localStorage.getItem(LOGGED_IN_KEY) === '1'
  } catch {
    return false
  }
}

// saves or clears the logged-in flag
export function setLoggedIn(loggedIn: boolean) {
  try {
    if (loggedIn) localStorage.setItem(LOGGED_IN_KEY, '1')
    else localStorage.removeItem(LOGGED_IN_KEY)
  } catch {
    // storage may be blocked; the student just logs in again next visit
  }
}

// where older versions of the site kept the login itself, readable by any script on the page
const LEGACY_TOKEN_KEY = 'ilna-token'

// a login an older version saved in storage, if any
export function readLegacyToken(): string | null {
  try {
    return localStorage.getItem(LEGACY_TOKEN_KEY)
  } catch {
    return null
  }
}

// Hands such a login to the server, which moves it into the cookie, so the update doesn't log anyone out.
// It's removed from storage whether or not that works.
export async function moveLegacyLogin(token: string): Promise<void> {
  try {
    await request('/auth/cookie', { method: 'POST', headers: { Authorization: `Bearer ${token}` } }, false)
  } finally {
    try {
      localStorage.removeItem(LEGACY_TOKEN_KEY)
    } catch {
      // storage may be blocked; then there was nothing to remove
    }
  }
}
