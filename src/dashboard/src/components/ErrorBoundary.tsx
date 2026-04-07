import { Component, type ErrorInfo, type ReactNode } from "react";

interface Props {
  children: ReactNode;
  fallback?: ReactNode;
}

interface State {
  error: Error | null;
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("ErrorBoundary caught:", error, info.componentStack);
  }

  render() {
    if (this.state.error) {
      if (this.props.fallback) return this.props.fallback;
      return (
        <div className="flex min-h-screen items-center justify-center bg-verdis-bg p-8 dark:bg-verdis-dark-bg">
          <div className="max-w-md rounded-lg border border-red-200 bg-verdis-surface p-6 shadow-sm dark:border-red-900 dark:bg-verdis-dark-surface">
            <h2 className="mb-2 text-lg font-semibold text-red-600 dark:text-red-400">
              Something went wrong
            </h2>
            <p className="mb-4 text-sm text-verdis-text-secondary dark:text-verdis-dark-text-secondary">
              {this.state.error.message}
            </p>
            <button
              onClick={() => this.setState({ error: null })}
              className="rounded-md bg-verdis-primary px-4 py-2 text-sm text-white hover:bg-blue-700"
            >
              Try again
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
