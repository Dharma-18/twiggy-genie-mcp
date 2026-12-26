import { Component } from 'react'

// A safety net: without it, one mistake while drawing leaves a blank page.
// React only offers this as a class.
export default class ErrorBoundary extends Component {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <main className="center">
        <div className="greeting">
          <h2>Something went wrong on this page</h2>
          <p className="muted">Your cart and orders are safe.</p>
          <button className="primary" onClick={() => window.location.reload()}>Reload</button>
        </div>
      </main>
    )
  }
}
