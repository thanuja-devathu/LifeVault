import { BrowserRouter } from 'react-router-dom'
import { AppRoutes } from './router'
import { BackendGate, ErrorBoundary } from './gates'
import { ThemeApplier } from './providers'

const ROUTER_FUTURE = { v7_startTransition: true, v7_relativeSplatPath: true }

export function App() {
  return (
    <ErrorBoundary>
      <BrowserRouter future={ROUTER_FUTURE}>
        <BackendGate>
          <ThemeApplier />
          <AppRoutes />
        </BackendGate>
      </BrowserRouter>
    </ErrorBoundary>
  )
}
