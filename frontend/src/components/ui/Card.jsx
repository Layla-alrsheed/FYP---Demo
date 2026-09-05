import './Card.css'

/**
 * Card, PageHeader, DataRow and StatTile — the layout pieces every page is built from.
 *
 * These are deliberately small and boring. They carry no logic; they only give the pages a
 * consistent shape so that spacing and typography never drift between screens.
 */

/**
 * A white panel with an optional title. The standard container for a section of a page.
 */
export function Card({ title, action, children, className = '' }) {
  return (
    <section className={`card ${className}`}>
      {(title || action) && (
        <header className="card__header">
          {title && <h2 className="card__title">{title}</h2>}
          {action && <div className="card__action">{action}</div>}
        </header>
      )}
      <div className="card__body">{children}</div>
    </section>
  )
}

/**
 * The title block at the top of every page.
 *
 * Every screen must answer "what am I looking at?" immediately. That is what this is for:
 * a clear title, an optional one-line description, and the page's main action on the right.
 */
export function PageHeader({ title, description, action }) {
  return (
    <header className="page-header">
      <div>
        <h1>{title}</h1>
        {description && <p className="page-header__description">{description}</p>}
      </div>
      {action && <div className="page-header__action">{action}</div>}
    </header>
  )
}

/**
 * One label-and-value pair, used on the Identity page and in credential details.
 *
 * Decision: a label above its value in a two-column grid, rather than a table.
 * Why: these are details of ONE record, not rows to compare. A definition layout reads
 *      naturally and collapses cleanly to one column on a phone.
 */
export function DataRow({ label, children }) {
  return (
    <div className="data-row">
      <span className="data-row__label">{label}</span>
      <span className="data-row__value">{children}</span>
    </div>
  )
}

/**
 * A single number on a dashboard: "Credentials — 3".
 *
 * THE RULE: every number here must come from real system data.
 * The UI brief forbids inventing statistics or charts to make a dashboard look busy. If we
 * do not have the number, we do not show the tile.
 */
export function StatTile({ label, value, hint }) {
  return (
    <div className="stat-tile">
      <span className="stat-tile__label">{label}</span>
      <span className="stat-tile__value">{value}</span>
      {hint && <span className="stat-tile__hint">{hint}</span>}
    </div>
  )
}
