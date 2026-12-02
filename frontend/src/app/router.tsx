import { Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { AppLayout } from '../components/layout/AppLayout'
import { SkeletonRows } from '../components/feedback/feedback'
import { CollectionsPage } from '../features/collections/CollectionsPage'
import { AnalyticsPage } from '../features/analytics/AnalyticsPage'
import { DocumentViewerPage } from '../features/documents/DocumentViewerPage'
import { FilesPage } from '../features/documents/FilesPage'
import { HomePage } from '../features/home/HomePage'
import { SearchPage } from '../features/search/SearchPage'
import { SettingsPage } from '../features/settings/SettingsPage'
import { UploadPage } from '../features/upload/UploadPage'
import { useSettings } from '../hooks/queries'

function StartupRedirect() {
  const { data: settings } = useSettings()
  const page = settings?.general.startup_page
  if (page === 'search') return <Navigate to="/search" replace />
  if (page === 'files') return <Navigate to="/files" replace />
  return <HomePage />
}

export function AppRoutes() {
  return (
    <Suspense fallback={<SkeletonRows />}>
      <Routes>
        <Route element={<AppLayout />}>
          <Route index element={<StartupRedirect />} />
          <Route path="search" element={<SearchPage />} />
          <Route path="files" element={<FilesPage />} />
          <Route path="files/upload" element={<UploadPage />} />
          <Route path="documents/:id" element={<DocumentViewerPage />} />
          <Route path="collections" element={<CollectionsPage />} />
          <Route path="analytics" element={<AnalyticsPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="settings/:section" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </Suspense>
  )
}
