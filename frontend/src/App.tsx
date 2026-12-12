import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './auth/AuthProvider'
import { AppShell } from './components/AppShell'
import { ProtectedRoute } from './components/ProtectedRoute'
import { BottleDetailPage } from './pages/BottleDetailPage'
import { BottlesPage } from './pages/BottlesPage'
import { CompoundDetailPage } from './pages/CompoundDetailPage'
import { CompoundsPage } from './pages/CompoundsPage'
import { DataQualityPage } from './pages/DataQualityPage'
import { LoginPage } from './pages/LoginPage'
import { LocationsPage } from './pages/LocationsPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { OperationsPage } from './pages/OperationsPage'
import { StructureEditorPage } from './pages/StructureEditorPage'

export default function App() {
  return (
    <BrowserRouter basename={import.meta.env.VITE_BASE_PATH || undefined}>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route element={<ProtectedRoute />}>
            <Route element={<AppShell />}>
              <Route index element={<Navigate to="/compounds" replace />} />
              <Route path="/compounds" element={<CompoundsPage />} />
              <Route
                path="/compounds/:cimsId"
                element={<CompoundDetailPage />}
              />
              <Route path="/bottles" element={<BottlesPage />} />
              <Route path="/locations" element={<LocationsPage />} />
              <Route
                path="/bottles/:bottleId"
                element={<BottleDetailPage />}
              />
              <Route path="/quality" element={<DataQualityPage />} />
              <Route path="/operations" element={<OperationsPage />} />
              <Route
                path="/structure-editor"
                element={<StructureEditorPage />}
              />
              <Route path="*" element={<NotFoundPage />} />
            </Route>
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  )
}
