import { createContext, useContext, useEffect, useState } from 'react'
import { api } from '../api/client'
import { forgetWallet, onAccountChanged } from '../lib/wallet'

/**
 * AuthContext — who is currently signed in.
 *
 * WHAT IS "CONTEXT" IN REACT?
 *   Normally a parent passes data to a child through props. But the signed-in user is needed
 *   by the top bar, the sidebar, and nearly every page. Passing it down through every level
 *   by hand ("prop drilling") would be tedious and easy to get wrong.
 *
 *   Context solves this: AuthProvider holds the value once at the top of the tree, and any
 *   component below can read it with useAuth(), no matter how deeply nested it is.
 *
 * WHAT IS STORED HERE?
 *       user     { id, wallet_address, short_address, role, display_name,
 *                  first_name, last_name, organization_name, organization_type,
 *                  profile_completed }
 *       token    the JWT access token — sent as "Authorization: Bearer ..." on every request
 *       refresh  the longer-lived token used to obtain a new access token
 *
 *   NOTE: no private key, no seed phrase, ever. The wallet holds the private key and
 *   never reveals it — this application only ever sees the ADDRESS and SIGNATURES.
 */

const AuthContext = createContext(null)

// localStorage keeps the session across a page refresh, so reloading does not sign the user
// out. It is per-origin and is never sent to the server automatically.
const STORAGE_KEY = 'identity_auth'

/**
 * Reads a previously saved session out of localStorage.
 *
 * WHY IS THIS A PLAIN FUNCTION RATHER THAN AN EFFECT?
 *   Reading localStorage is instant and synchronous, so we can do it while the very first
 *   render is being prepared. Doing it in a useEffect instead would mean the app renders
 *   once as "signed out", then immediately re-renders as "signed in" — which makes the
 *   login page flash on every refresh for a user who is already signed in.
 */
function readSavedSession() {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (!saved) return { user: null, token: null, refresh: null }

    const parsed = JSON.parse(saved)
    return {
      user: parsed.user ?? null,
      token: parsed.token ?? null,
      refresh: parsed.refresh ?? null,
    }
  } catch {
    // Corrupt or unreadable storage should never break the app — clear it and start
    // signed out rather than crashing on the first render.
    localStorage.removeItem(STORAGE_KEY)
    return { user: null, token: null, refresh: null }
  }
}

export function AuthProvider({ children }) {
  // Passing a FUNCTION to useState (rather than a value) makes React call it only once, on
  // the first render. Writing useState(readSavedSession()) would re-read localStorage on
  // every single render and throw the result away.
  const [session, setSession] = useState(readSavedSession)
  const { user, token, refresh } = session

  /**
   * Records a signed-in session. Called by the Login page once Django has verified the
   * wallet signature and returned a JWT.
   */
  function signIn(nextUser, nextToken, nextRefresh = null) {
    const next = { user: nextUser, token: nextToken, refresh: nextRefresh }
    setSession(next)
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next))
  }

  /**
   * Signs out. Note this clears OUR session only — it does not and cannot disconnect the
   * wallet itself, because a website has no authority over it. The user disconnects the
   * site from within MetaMask or Trust Wallet if they want to.
   */
  function disconnect() {
    setSession({ user: null, token: null, refresh: null })
    localStorage.removeItem(STORAGE_KEY)
    // Also forget WHICH wallet was used, so the next person to open the login page is
    // offered both buttons again instead of being silently tied to the previous choice.
    forgetWallet()
  }

  /**
   * Replaces the stored user with a fresh copy from the server.
   *
   * WHY IS THIS SEPARATE FROM signIn()?
   *   signIn() means "a new session has started" and writes the tokens too. This means "the
   *   same session, but the user's own details changed" — which is exactly what happens when
   *   the profile dialog saves a name. Reusing signIn() would require passing the tokens
   *   back in just to keep them, and forgetting to do so would sign the user out.
   *
   *   Writing it here rather than reloading the page is what makes the profile dialog close
   *   instantly: `profile_completed` flips to true in context, and the component that was
   *   rendering the dialog stops doing so on the very next render.
   */
  function updateUser(nextUser) {
    setSession((current) => {
      const next = { ...current, user: nextUser }
      localStorage.setItem(STORAGE_KEY, JSON.stringify(next))
      return next
    })
  }

  /**
   * Re-reads the user from the server on demand.
   *
   * WHY IS THIS NEEDED, GIVEN THE useEffect BELOW?
   *   The effect runs once when the token changes — on startup, essentially. This can be
   *   called at any moment afterwards. The role picker uses it immediately after submitting
   *   a request: without it the user would have to reload the page by hand before the
   *   waiting screen appeared, because nothing in the browser would know the status had
   *   changed from NONE to PENDING.
   *
   * WHY DOES IT NOT SIGN THE USER OUT ON FAILURE?
   *   Only a 401 means the session is genuinely over, and that is handled. Any other failure
   *   is transient — the server may be restarting — and ending the session over it would
   *   throw the user out for a problem that fixes itself. The current session is left
   *   untouched and the caller receives null.
   */
  async function refreshUser() {
    if (!token) return null

    try {
      const freshUser = await api.get('/auth/me/', token)
      setSession((current) => {
        const next = { ...current, user: freshUser }
        localStorage.setItem(STORAGE_KEY, JSON.stringify(next))
        return next
      })
      return freshUser
    } catch (error) {
      if (error?.status === 401) {
        disconnect()
      }
      return null
    }
  }

  /**
   * Re-reads the user from the server on startup.
   *
   * WHY, WHEN WE ALREADY SAVED THE USER AT LOGIN?
   *   Because the saved copy goes stale. Roles are assigned by an administrator, so a user
   *   who signed in as UNASSIGNED and was then approved as a HOLDER would stay stuck on the
   *   "pending approval" screen until their token expired. Asking the server on startup
   *   keeps the browser's copy in step with the database.
   *
   *   It also validates the saved token: if it has expired, Django answers 401 and we sign
   *   the user out here rather than letting every later request fail confusingly.
   *
   * Using an effect IS correct here — this synchronises React with an external system (the
   * API), and setState happens after an await, not synchronously during the render.
   */
  useEffect(() => {
    if (!token) return

    // `cancelled` guards against a race: if the component unmounts (or the token changes)
    // while the request is still in flight, we must not write the stale answer into state.
    let cancelled = false

    api.get('/auth/me/', token)
      .then((freshUser) => {
        if (cancelled) return
        setSession((current) => {
          const next = { ...current, user: freshUser }
          localStorage.setItem(STORAGE_KEY, JSON.stringify(next))
          return next
        })
      })
      .catch((error) => {
        if (cancelled) return
        // 401 means the token is expired or invalid — the session is genuinely over.
        // Any other failure (the server being down, for instance) must NOT sign the user
        // out; they can keep their session and retry.
        if (error?.status === 401) {
          disconnect()
        }
      })

    return () => { cancelled = true }
  }, [token])

  /**
   * Signs the user out if they switch accounts in their wallet.
   *
   * WHY IS THIS NECESSARY?
   *   Our JWT was issued for one specific wallet. If the user switches to a different
   *   account, the page would carry on showing the previous account's identity, credentials
   *   and access grants. That is both confusing and wrong, so we end the session and let
   *   them authenticate as the new account.
   *
   * The returned function is the cleanup: React runs it when the provider unmounts, which
   * removes the listener so it does not accumulate.
   */
  useEffect(() => {
    return onAccountChanged((nextAddress) => {
      // Only act if the account genuinely differs from the one we are signed in as.
      if (user && nextAddress !== user.wallet_address) {
        disconnect()
      }
    })
  }, [user])

  const value = { user, token, refresh, signIn, disconnect, updateUser, refreshUser }

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

/**
 * The hook every component uses to read the current user:
 *
 *     const { user, token, disconnect } = useAuth()
 *
 * The error below is a developer safety net: it fires immediately if someone renders a
 * component outside <AuthProvider>, instead of failing later with a confusing "cannot read
 * property of null".
 */
export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error('useAuth() must be used inside <AuthProvider>.')
  }
  return context
}