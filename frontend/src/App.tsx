import { useEffect, useState } from 'react'

import { clearAccent } from './lib/accent'
import { isLoggedIn, logout, moveLegacyLogin, readLegacyToken, setLoggedIn } from './api/auth'
import { setSessionHandler } from './api/client'
import type { LogoutReason } from './api/client'
import { MaintenanceBypassBanner, MaintenanceWarning } from './features/maintenance/MaintenanceBanners'
import { MaintenancePage } from './features/maintenance/MaintenanceScreen'
import { parseServerDate } from './lib/dates'
import { useMaintenance } from './features/maintenance/maintenance'
import { AdminApp } from './features/admin/AdminApp'
import { Home } from './features/home/Home'
import { Landing } from './features/landing/Landing'
import type { LandingNotice } from './features/landing/Landing'

// the whole app: the admin panel at /admin, the student site everywhere else
export default function App() {
  // /admin has its own login, whether or not a student is logged in here, and stays open during maintenance
  if (isAdminPath()) return <AdminApp />
  return <Site />
}

// the student site: landing page or the logged-in app, or the maintenance page
function Site() {
  const [loggedIn, setLoggedInState] = useState(isLoggedIn)
  // a login an older version kept in storage, moved into the cookie before the app opens
  const [legacyToken] = useState(readLegacyToken)
  const [movingLogin, setMovingLogin] = useState(legacyToken !== null)
  const [notice, setNotice] = useState<LandingNotice | null>(null)
  const { status, serverNow, refresh } = useMaintenance()

  // moves the old login into the cookie once; if it's no longer good, the landing page opens
  useEffect(() => {
    if (legacyToken === null) return
    moveLegacyLogin(legacyToken)
      .then(() => updateLoggedIn(true))
      .catch(() => updateLoggedIn(false))
      .finally(() => setMovingLogin(false))
  }, [legacyToken])

  // marks the student logged in or out and clears any notice; logging out also clears the login cookie
  function updateLoggedIn(next: boolean) {
    setLoggedIn(next)
    setLoggedInState(next)
    if (!next) {
      clearAccent()
      void logout()
    }
    setNotice(null)
  }

  // logs out to the landing page
  function onLogout() {
    // the landing page lives at "/"; don't leave the old page's path (e.g. /general) in the address bar
    window.history.replaceState(null, '', '/')
    updateLoggedIn(false)
  }

  // logs out after a password change, with a notice to sign in again
  function onPasswordChanged() {
    // the next sign-in should start on the feed, not back on the settings page
    window.history.replaceState(null, '', '/')
    updateLoggedIn(false)
    setNotice('passwordChanged')
  }

  // the server ended the session: expired, banned or turned off
  function onSessionEnded(reason: LogoutReason) {
    updateLoggedIn(false)
    // a banned student is told why they were logged out; the suspended email follows
    if (reason === 'suspended') setNotice('suspended')
    else if (reason === 'testOff') setNotice('testOff')
  }

  // set during render, so a refusal of the app's very first requests already ends the session
  setSessionHandler(loggedIn ? onSessionEnded : null)

  // nothing to show until an old login is moved, or the app's first requests would go out without it
  if (movingLogin) return null

  // closed: everyone sees the countdown instead of the site. The login is kept, and the page they were on
  // (it's in the address bar) opens again when the site does.
  if (status?.state === 'on' && !status.bypass && status.message && status.ends_at) {
    return <MaintenancePage message={status.message} endsAt={parseServerDate(status.ends_at)} serverNow={serverNow} onReached={refresh} />
  }

  return (
    <>
      {status && <MaintenanceWarning status={status} serverNow={serverNow} />}
      {status && <MaintenanceBypassBanner status={status} />}
      {loggedIn ? (
        <Home onLogout={onLogout} onPasswordChanged={onPasswordChanged} />
      ) : (
        <Landing notice={notice} onAuthenticated={() => updateLoggedIn(true)} />
      )}
    </>
  )
}

// whether the address is the admin panel
function isAdminPath() {
  const path = window.location.pathname.replace(/\/+$/, '')
  return path === '/admin' || path.startsWith('/admin/')
}
