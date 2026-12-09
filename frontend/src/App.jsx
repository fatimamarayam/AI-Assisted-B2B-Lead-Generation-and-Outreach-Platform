import { Navigate, Route, Routes } from 'react-router-dom'
import { getToken } from './api'
import Layout from './components/Layout'
import AuthPage from './pages/AuthPage'
import Dashboard from './pages/Dashboard'
import Icps from './pages/Icps'
import Leads from './pages/Leads'
import Placeholder from './pages/Placeholder'
import Review from './pages/Review'
import Settings from './pages/Settings'

function Private({ children }) {
  return getToken() ? children : <Navigate to="/login" replace />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<AuthPage mode="login" />} />
      <Route path="/register" element={<AuthPage mode="register" />} />
      <Route element={<Private><Layout /></Private>}>
        <Route path="/" element={<Dashboard />} />
        <Route path="/icps" element={<Icps />} />
        <Route path="/leads" element={<Leads />} />
        <Route path="/campaigns" element={<Placeholder title="Campaigns" sprint="Sprint 6" />} />
        <Route path="/review" element={<Review />} />
        <Route path="/inbox" element={<Placeholder title="Inbox" sprint="Sprint 7" />} />
        <Route path="/settings" element={<Settings />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
