import { enterAsTestUser } from '../../api/admin'
import { setLoggedIn } from '../../api/auth'

// Opens the site in a new tab, logged in as the test user, which works while the site is closed.
// The server sets the test user's login as this browser's login cookie, so it replaces any student login open here.
export async function openSiteAs(userId: number) {
  // opened before waiting on the server, so the browser doesn't treat it as a popup and block it
  const tab = window.open('about:blank', '_blank')
  try {
    await enterAsTestUser(userId)
    setLoggedIn(true)
    if (tab) tab.location.href = '/'
    else window.location.href = '/'
  } catch (err) {
    tab?.close()
    throw err
  }
}
