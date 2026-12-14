import React from 'react'
import { AlertTriangle, RotateCw } from 'lucide-react'

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, errorMessage: '' }
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      errorMessage: error?.message || '畫面渲染時發生未預期錯誤。',
    }
  }

  componentDidCatch(error, info) {
    console.error('Console UI ErrorBoundary caught:', error, info)
  }

  handleReset = () => {
    this.setState({ hasError: false, errorMessage: '' })
    window.location.reload()
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex min-h-screen items-center justify-center bg-canvas p-6 text-foreground">
          <div
            role="alert"
            className="w-full max-w-md rounded-xl border border-destructive/50 bg-surface p-6 text-center"
          >
            <div className="mx-auto mb-3 flex size-12 items-center justify-center rounded-full bg-destructive/15 text-destructive-text">
              <AlertTriangle className="size-6" aria-hidden="true" />
            </div>
            <h1 className="text-base font-semibold text-foreground">控制台發生渲染異常</h1>
            <p className="mt-2 text-sm text-foreground-secondary">{this.state.errorMessage}</p>
            <button
              type="button"
              onClick={this.handleReset}
              className="mt-5 inline-flex min-h-11 cursor-pointer items-center justify-center gap-2 rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-canvas transition-colors hover:bg-accent-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
            >
              <RotateCw className="size-4" aria-hidden="true" />
              重新載入控制台
            </button>
          </div>
        </div>
      )
    }

    return this.props.children
  }
}
