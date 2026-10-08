import { useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import ProfileDialog from '../profile/ProfileDialog'
import { useAuth } from '../../context/AuthContext'
import './Layout.css'

/**
 * Layout — the frame every signed-in page sits inside.
 *
 * WHAT IS IT?
 *   The top bar and the sidebar. The page itself is rendered by <Outlet />.
 *
 * WHAT IS <Outlet />?
 *   React Router's placeholder for "the child route's component goes here". In App.jsx we
 *   nest the pages inside this Layout route, so the router swaps only the middle of the
 *   screen while the sidebar and top bar stay put. That is why navigating feels instant and
 *   the sidebar does not flicker.
 *
 * WHY IS THE NAVIGATION DIFFERENT PER ROLE?
 *   A Holder, an Issuer and a Verifier do genuinely different jobs. Showing a Verifier a
 *   "Issue Credential" link they can never use would be confusing. So each role gets only
 *   its own menu, defined below.
 */

// The navigation for each role, taken directly from the UI brief.
// Keeping it as plain data means adding a page is a one-line change.
const NAV_BY_ROLE = {
  HOLDER: [
    { to: '/holder', label: 'Dashboard', end: true },
    { to: '/holder/identity', label: 'Identity' },
    { to: '/holder/credentials', label: 'Credentials' },
    { to: '/holder/access', label: 'Access' },
    { to: '/holder/activity', label: 'Activity' },
    { to: '/profile', label: 'Profile' },
  ],
  ISSUER: [
    { to: '/issuer', label: 'Dashboard', end: true },
    { to: '/issuer/holders', label: 'Holders' },
    { to: '/issuer/issue', label: 'Issue Credential' },
    { to: '/issuer/credentials', label: 'Credentials' },
    { to: '/issuer/activity', label: 'Activity' },
    { to: '/profile', label: 'Profile' },
  ],
  VERIFIER: [
    { to: '/verifier', label: 'Dashboard', end: true },
    { to: '/verifier/verify', label: 'Verify Credentials' },
    { to: '/verifier/history', label: 'Verification History' },
    { to: '/verifier/activity', label: 'Activity' },
    { to: '/profile', label: 'Profile' },
  ],
}

export default function Layout() {
  const { user, disconnect } = useAuth()

  /**
   * Does this user still need to tell us who they are?
   *
   * WHY IS THE CHECK HERE, IN THE LAYOUT?
   *   Because the Layout wraps every signed-in page. Putting the check in one place means
   *   the dialog appears no matter which URL the user lands on — including a bookmark
   *   straight to /issuer/issue — without repeating the same guard in a dozen components.
   *
   * WHY NOT A REDIRECT TO A SEPARATE PAGE?
   *   A dialog over the dimmed application says "one thing is missing, then you are in".
   *   A full-page redirect reads as another gate, like the pending-approval screen, when
   *   the account has in fact already been approved.
   *
   * An UNASSIGNED wallet is excluded on purpose: it never reaches the Layout (App.jsx sends
   * it to /pending), and we could not build the form anyway, because the role is what
   * decides which questions to ask.
   */
  const needsProfile = Boolean(user) && user.role !== 'UNASSIGNED' && !user.profile_completed

  // On a phone the sidebar is hidden until the menu button is pressed. This state remembers
  // whether it is currently open.
  const [menuOpen, setMenuOpen] = useState(false)

  const navItems = NAV_BY_ROLE[user?.role] || []

  return (
    <div className="layout">
      <header className="topbar">
        <button
          type="button"
          className="topbar__menu-button"
          onClick={() => setMenuOpen((isOpen) => !isOpen)}
          aria-label={menuOpen ? 'Close navigation menu' : 'Open navigation menu'}
          aria-expanded={menuOpen}
        >
          {/* A plain hamburger drawn with three characters — no icon library needed. */}
          <span aria-hidden="true">☰</span>
        </button>

        <span className="topbar__brand">Digital Identity System</span>

        {/* The wallet state must ALWAYS be visible — that is a rule from the UI brief.
            The user should never have to wonder which account they are acting as. */}
        <div className="topbar__wallet">
          {user && (
            <>
              <span className="topbar__role">{user.role}</span>
              {/* The name is shown ALONGSIDE the address, never instead of it. The address is
                  what the blockchain acts on, so hiding it would leave the user unable to
                  confirm which account is about to sign a transaction. */}
              {user.display_name && (
                <span className="topbar__name" title={user.display_name}>
                  {user.display_name}
                </span>
              )}
              <code className="topbar__address" title={user.wallet_address}>
                {user.short_address}
              </code>
              <button type="button" className="topbar__disconnect" onClick={disconnect}>
                Disconnect
              </button>
            </>
          )}
        </div>
      </header>

      <div className="layout__body">
        {/* `layout__sidebar--open` is only meaningful below 768px; on desktop the sidebar is
            always visible. */}
        <nav
          className={`sidebar ${menuOpen ? 'sidebar--open' : ''}`}
          aria-label="Main navigation"
        >
          <ul className="sidebar__list">
            {navItems.map((item) => (
              <li key={item.to}>
                {/* NavLink is a Link that knows whether it points at the current page.
                    The function form receives { isActive } so we can highlight it. */}
                <NavLink
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) =>
                    `sidebar__link ${isActive ? 'sidebar__link--active' : ''}`
                  }
                  onClick={() => setMenuOpen(false)}   // close the menu after tapping, on mobile
                >
                  {item.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>

        {/* Tapping the dimmed area closes the mobile menu. */}
        {menuOpen && (
          <div className="layout__scrim" onClick={() => setMenuOpen(false)} aria-hidden="true" />
        )}

        <main className="layout__content">
          <div className="layout__content-inner">
            <Outlet />
          </div>
        </main>
      </div>

      {/* Rendered last so it sits above everything. It disappears by itself: saving the
          profile updates the user in context, `needsProfile` becomes false, and this line
          stops rendering on the next pass. */}
      {needsProfile && <ProfileDialog mode="setup" />}
    </div>
  )
}
