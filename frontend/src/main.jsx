import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import './styles/RoleSelection.css'

// The order matters: tokens must be loaded before global styles, because global.css uses
// the variables that tokens.css defines.
import './styles/tokens.css'
import './styles/global.css'

/**
 * The entry point.
 *
 * WHAT HAPPENS HERE?
 *   index.html contains a single empty <div id="root">. This file finds that div and tells
 *   React to render the whole application inside it. Everything the user sees is created by
 *   React from this one line onward.
 *
 * WHAT IS <StrictMode>?
 *   A development-only helper. It deliberately renders components twice to surface bugs
 *   caused by side effects that are not safe to repeat. It disappears in the production
 *   build and has no effect on users.
 */
createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
