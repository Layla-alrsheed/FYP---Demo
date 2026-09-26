import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/layout/Layout'
import { AuthProvider, useAuth } from './context/AuthContext'
import { homeFor } from './lib/routes'

import Login from './pages/Login'
import NotFound from './pages/NotFound'
import PendingRole from './pages/PendingRole'
import RoleSelection from './pages/RoleSelection'   // ← جديد
import Profile from './pages/Profile'

import HolderDashboard from './pages/holder/HolderDashboard'
import HolderIdentity from './pages/holder/HolderIdentity'
import HolderCredentials from './pages/holder/HolderCredentials'
import HolderAccess from './pages/holder/HolderAccess'

import IssuerDashboard from './pages/issuer/IssuerDashboard'
import IssuerHolders from './pages/issuer/IssuerHolders'
import IssuerIssue from './pages/issuer/IssuerIssue'
import IssuerCredentials from './pages/issuer/IssuerCredentials'

import VerifierDashboard from './pages/verifier/VerifierDashboard'
import VerifierVerify from './pages/verifier/VerifierVerify'
import VerifierHistory from './pages/verifier/VerifierHistory'

import Activity from './pages/Activity'

/**
 * App — routing.
 *
 * WHAT IS ROUTING?
 *   Mapping a URL to a component. This is a single-page application: the browser loads one
 *   HTML file, and React Router swaps components in and out as the URL changes, without a
 *   full page reload. That is why moving between pages is instant.
 *
 * HOW THE ROUTES ARE ORGANISED
 *   /login is on its own — it has no sidebar.
 *   Everything else is NESTED inside <Layout>, so all those pages share the top bar and
 *   sidebar, and only the middle of the screen changes.
 */

/**
 * RequireAuth — the gate in front of every protected page.
 *
 * WHY IS THIS NEEDED?
 *   Without it, typing /holder/identity into the address bar would render the page for
 *   someone who has never connected a wallet. This checks first and redirects if not.
 *
 * IMPORTANT SECURITY POINT students should be ready to explain:
 *   This is a CONVENIENCE, not a security control. Anyone can edit JavaScript in their own
 *   browser. The real enforcement is in Django, which checks the JWT and the user's role on
 *   every single request. Frontend checks improve the experience; backend checks provide
 *   the security.
 */
function RequireAuth({ children, role }) {
  const { user } = useAuth()

  // No loading check is needed: AuthProvider reads the saved session synchronously before
  // the first render, so `user` is already correct the first time this runs.

  // `replace` swaps the history entry instead of adding one, so pressing Back does not
  // bounce the user straight back into the page they were just redirected away from.
  if (!user) return <Navigate to="/login" replace />

  // Signed in, but at the wrong URL for this role — send them where they belong. An
  // UNASSIGNED user is covered by homeFor() too, which routes them to /pending.
  if (role && user.role !== role) return <Navigate to={homeFor(user.role)} replace />

  // The routes that are shared by all three roles pass no `role`, so the check above never
  // fires for them. A wallet with no role must still be kept out: there is no sidebar to
  // show it and no profile form to build, because the role is what decides the questions.
  if (user.role === 'UNASSIGNED') return <Navigate to="/pending" replace />

  return children
}

/** Sends "/" to the right place for whoever is signed in. */
function RootRedirect() {
  const { user } = useAuth()
  return <Navigate to={user ? homeFor(user.role) : '/login'} replace />
}

/**
 * The "waiting for a role" screen.
 *
 * It needs its own route rather than being rendered inline by RequireAuth, so that the URL
 * honestly reflects what is on screen and the user can reload the page without being
 * bounced somewhere else.
 *
 * WHERE THE ROLE PICKER GOES
 *   A wallet with no role and no request yet must land on the picker, not on the waiting
 *   screen. Otherwise it would be told to wait for an approval it has not asked for.
 *
 *   Once a request is submitted the status becomes PENDING and the same route renders the
 *   waiting screen instead. So this one route covers both halves of the flow, and the user
 *   never has to navigate anywhere manually.
 */
function PendingRoute() {
  const { user } = useAuth()

  if (!user) return <Navigate to="/login" replace />

  // Already approved — no reason to sit on this screen.
  if (user.role !== 'UNASSIGNED') return <Navigate to={homeFor(user.role)} replace />

  // No request has been made yet. Ask the user what they want before asking them to wait.
  if (!user.role_request_status || user.role_request_status === 'NONE') {
    return <RoleSelection />
  }

  // PENDING or REJECTED — the waiting screen handles both and words itself accordingly.
  return <PendingRole />
}

export default function App() {
  return (
    // AuthProvider wraps everything, so every route below can call useAuth().
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<RootRedirect />} />
          <Route path="/login" element={<Login />} />
          <Route path="/pending" element={<PendingRoute />} />

          {/* ---- Shared by every role ----
              RequireAuth is used WITHOUT a role here, because the profile page belongs to
              all three. Giving each role its own /profile route would not work: they would
              all claim the same path and only the first could ever match. */}
          <Route element={<RequireAuth><Layout /></RequireAuth>}>
            <Route path="/profile" element={<Profile />} />
          </Route>

          {/* ---- Holder ---- */}
          <Route
            element={<RequireAuth role="HOLDER"><Layout /></RequireAuth>}
          >
            <Route path="/holder" element={<HolderDashboard />} />
            <Route path="/holder/identity" element={<HolderIdentity />} />
            <Route path="/holder/credentials" element={<HolderCredentials />} />
            <Route path="/holder/access" element={<HolderAccess />} />
            <Route path="/holder/activity" element={<Activity />} />
          </Route>

          {/* ---- Issuer ---- */}
          <Route
            element={<RequireAuth role="ISSUER"><Layout /></RequireAuth>}
          >
            <Route path="/issuer" element={<IssuerDashboard />} />
            <Route path="/issuer/holders" element={<IssuerHolders />} />
            <Route path="/issuer/issue" element={<IssuerIssue />} />
            <Route path="/issuer/credentials" element={<IssuerCredentials />} />
            <Route path="/issuer/activity" element={<Activity />} />
          </Route>

          {/* ---- Verifier ---- */}
          <Route
            element={<RequireAuth role="VERIFIER"><Layout /></RequireAuth>}
          >
            <Route path="/verifier" element={<VerifierDashboard />} />
            <Route path="/verifier/verify" element={<VerifierVerify />} />
            <Route path="/verifier/history" element={<VerifierHistory />} />
            <Route path="/verifier/activity" element={<Activity />} />
          </Route>

          {/* `*` matches anything none of the routes above did. */}
          <Route path="*" element={<NotFound />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}