import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from '../auth/context'
import { LoadingState } from './States'

export function ProtectedRoute() {
  const { principal, isCheckingSession } = useAuth()

  if (isCheckingSession) {
    return (
      <div className="full-screen-state">
        <LoadingState label="Restoring your CIMS session…" />
      </div>
    )
  }
  if (!principal) return <Navigate to="/login" replace />
  return <Outlet />
}
