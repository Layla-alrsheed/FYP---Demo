import { createContext, useContext, useEffect, useState } from 'react'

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
 *       user   { wallet_address, short_address, role, display_name }
 *       token  the JWT that Django issued (added in Phase 3)
 *
 *   NOTE: no private key, no seed phrase, ever. MetaMask keeps the private key and never
 *   reveals it — the application only ever sees the ADDRESS and SIGNATURES.
 */

const AuthContext = createContext(null)

// The browser's localStorage keeps these across a page refresh, so reloading does not log
// the user out. localStorage is per-origin and is never sent to the server automatically.
const STORAGE_KEY = 'identity_auth'

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [token, setToken] = useState(null)
  // `loading` covers the brief moment at startup while we read localStorage. Without it the
  // app would flash the login page for anyone who is already signed in.
  const [loading, setLoading] = useState(true)

  // Runs once when the app starts (the empty [] means "no dependencies, run once").
  useEffect(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY)
      if (saved) {
        const parsed = JSON.parse(saved)
        setUser(parsed.user)
        setToken(parsed.token)
      }
    } catch {
      // Corrupt or unreadable storage should never break the app — start signed out.
      localStorage.removeItem(STORAGE_KEY)
    }
    setLoading(false)
  }, [])

  /**
   * Records a signed-in session. Called by the login flow once Django has verified the
   * wallet signature and returned a JWT (Phase 3).
   */
  function signIn(nextUser, nextToken) {
    setUser(nextUser)
    setToken(nextToken)
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ user: nextUser, token: nextToken }))
  }

  /**
   * Signs out. Note this clears OUR session only — it does not and cannot disconnect
   * MetaMask itself, because a website has no authority over the user's wallet.
   */
  function disconnect() {
    setUser(null)
    setToken(null)
    localStorage.removeItem(STORAGE_KEY)
  }

  const value = { user, token, loading, signIn, disconnect }

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

/**
 * The hook every component uses to read the current user:
 *
 *     const { user, disconnect } = useAuth()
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
