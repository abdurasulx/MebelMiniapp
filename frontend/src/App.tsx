import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { LiveProvider } from './lib/live'
import Dashboard from './pages/Dashboard'
import NewProject from './pages/NewProject'
import Projects from './pages/Projects'
import SettingsPage from './pages/SettingsPage'
import Upload from './pages/Upload'
import Generate from './pages/Generate'
import TextureStudio from './pages/TextureStudio'
import ViewerPage from './pages/ViewerPage'
import Dimensions from './pages/Dimensions'
import ExportPage from './pages/ExportPage'

export default function App() {
  return (
    <LiveProvider>
      <BrowserRouter>
        <Layout>
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/new" element={<NewProject />} />
            <Route path="/projects" element={<Projects />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="/p/:pid/upload" element={<Upload />} />
            <Route path="/p/:pid/generate" element={<Generate />} />
            <Route path="/p/:pid/texture" element={<TextureStudio />} />
            <Route path="/p/:pid/viewer" element={<ViewerPage />} />
            <Route path="/p/:pid/dimensions" element={<Dimensions />} />
            <Route path="/p/:pid/export" element={<ExportPage />} />
            <Route path="/p/:pid" element={<Navigate to="upload" replace />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Layout>
      </BrowserRouter>
    </LiveProvider>
  )
}
