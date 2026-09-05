/**
 * Where each role belongs.
 *
 * WHY IS THIS IN ITS OWN FILE?
 *   Both App.jsx (deciding where to redirect) and Login.jsx (deciding where to go after
 *   signing in) need this answer, and they must never disagree. When the two had their own
 *   copies, they drifted: one sent an unassigned user to /pending and the other sent them
 *   to /login, which bounced the user straight back to the login page forever. One shared
 *   function makes that class of bug impossible.
 */
export function homeFor(role) {
  switch (role) {
    case 'HOLDER':
      return '/holder'
    case 'ISSUER':
      return '/issuer'
    case 'VERIFIER':
      return '/verifier'
    default:
      // The wallet is authenticated but an administrator has not given it a role yet.
      // It must NOT go to /login — the user is signed in, so the login page would just
      // send them back here in a loop.
      return '/pending'
  }
}
