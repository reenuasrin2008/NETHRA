import { Component, type ErrorInfo, type ReactNode } from 'react';

interface Props {
  children: ReactNode;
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
    console.error('DRA-OPS UI ErrorBoundary caught:', error, info);
  }

  render() {
    if (this.state.error) {
      return (
        <div style={{ padding: 24, background: '#0B0E12', color: '#C9D1D9', fontFamily: 'monospace', height: '100vh' }}>
          <div style={{ color: '#E5484D', fontWeight: 700, marginBottom: 8 }}>DRA-OPS RUNTIME RECOVERY</div>
          <div style={{ marginBottom: 12 }}>{this.state.error.message}</div>
          <button type="button" onClick={() => window.location.reload()}>RELOAD CONSOLE</button>
        </div>
      );
    }
    return this.props.children;
  }
}
