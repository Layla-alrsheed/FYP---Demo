/**
 * The API client — the single place the frontend talks to Django.
 *
 * WHY ONE FILE INSTEAD OF CALLING fetch() FROM EACH PAGE?
 *   Every request needs the same three things: the base URL, the Authorization header, and
 *   sensible error handling. Writing that in twenty components would mean twenty chances to
 *   forget the token or mishandle a failure. One module = one place to fix a bug.
 *
 * HOW A REQUEST FLOWS
 *
 *     React component
 *           ↓  api.get('/identities/me/')
 *     this file adds the base URL + JWT header
 *           ↓  HTTP
 *     Django URL router → view → serializer → database
 *           ↓  JSON
 *     back here: parse, check status
 *           ↓
 *     component updates its state → the UI re-renders
 */

// Vite exposes variables from .env that start with VITE_. The fallback keeps the app
// working out of the box when no .env file has been created.
const BASE_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api'

/**
 * An error carrying the HTTP status alongside a message the user can actually read.
 *
 * THE RULE FROM THE UI BRIEF: the interface never shows a raw backend exception. So the
 * message here is written in plain language, while the full technical detail is logged to
 * the browser console for whoever is debugging.
 */
export class ApiError extends Error {
  constructor(message, status, detail) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

/**
 * Turns an HTTP status into a sentence a non-technical user can understand.
 * Django's own error text is deliberately NOT shown — it is written for developers.
 */
function friendlyMessage(status) {
  switch (status) {
    case 400: return 'The information sent was not valid. Please check the form and try again.'
    case 401: return 'Your session has expired. Please connect your wallet again.'
    case 403: return 'You do not have permission to perform this action.'
    case 404: return 'The requested information could not be found.'
    case 500: return 'The server encountered a problem. Please try again shortly.'
    default:  return 'Something went wrong. Please try again.'
  }
}

/**
 * The one function every request goes through.
 *
 * @param {string} path    e.g. '/identities/me/'
 * @param {object} options method, body, token, and whether the body is a file upload
 */
async function request(path, { method = 'GET', body, token, isFormData = false } = {}) {
  const headers = {}

  // A JSON body must declare its type. A file upload must NOT: the browser needs to set
  // Content-Type itself so it can add the multipart boundary marker. Setting it by hand is
  // a classic cause of "my file upload silently fails".
  if (!isFormData && body) {
    headers['Content-Type'] = 'application/json'
  }

  // This header is how Django knows who is asking. SimpleJWT reads it, validates the
  // signature and expiry, and attaches the matching user to request.user.
  if (token) {
    headers.Authorization = `Bearer ${token}`
  }

  let response
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method,
      headers,
      body: isFormData ? body : body ? JSON.stringify(body) : undefined,
    })
  } catch (networkError) {
    // fetch() only rejects when the request never reached the server at all — Django is not
    // running, or there is no network. A 404 or 500 is a successful round trip and lands in
    // the block below instead.
    console.error('[api] network failure:', networkError)
    throw new ApiError(
      'Cannot reach the server. Make sure the Django backend is running.',
      0,
      networkError.message,
    )
  }

  // 204 No Content has an empty body, so calling .json() on it would throw.
  if (response.status === 204) return null

  let data = null
  try {
    data = await response.json()
  } catch {
    // A non-JSON response (an HTML error page, for instance) leaves data as null.
  }

  if (!response.ok) {
    // The technical detail goes to the console...
    console.error(`[api] ${method} ${path} failed with ${response.status}:`, data)
    // ...and a readable sentence goes to the user. If the backend deliberately supplied a
    // user-facing message we prefer that.
    throw new ApiError(data?.message || friendlyMessage(response.status), response.status, data)
  }

  return data
}

// Small named wrappers, so a component reads as api.get(...) rather than request(..., {...}).
export const api = {
  get:  (path, token)               => request(path, { token }),
  post: (path, body, token)         => request(path, { method: 'POST', body, token }),
  put:  (path, body, token)         => request(path, { method: 'PUT', body, token }),
  patch:(path, body, token)         => request(path, { method: 'PATCH', body, token }),
  del:  (path, token)               => request(path, { method: 'DELETE', token }),

  /** Uploads a file. `formData` must be a FormData object holding the file. */
  upload: (path, formData, token) =>
    request(path, { method: 'POST', body: formData, token, isFormData: true }),
}
