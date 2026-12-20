import { Navigate, Route, Routes } from 'react-router-dom'
import { getToken } from './api'
import Layout from './components/Layout'
import AuthPage from './pages/AuthPage'
import { AcceptInvite, ForgotPassword, ResetPassword } from './pages/AccountPages'
import Dashboard from './pages/Dashboard'
import Icps from './pages/Icps'
import Leads from './pages/Leads'
import Campaigns from './pages/Campaigns'
import Inbox from './pages/Inbox'
import Review from './pages/Review'
import Settings from './pages/Settings'
import EmailVerifier from './pages/EmailVerifier'

function Private({ children }) {
  return getToken() ? children : <Navigate to="/login" replace />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<AuthPage mode="login" />} />
      <Route path="/register" element={<AuthPage mode="register" />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route path="/accept-invite" element={<AcceptInvite />} />
      <Route element={<Private><Layout /></Private>}>
        <Route path="/" element={<Dashboard />} />
        <Route path="/icps" element={<Icps />} />
        <Route path="/leads" element={<Leads />} />
        <Route path="/email-verifier" element={<EmailVerifier />} />
        <Route path="/campaigns" element={<Campaigns />} />
        <Route path="/review" element={<Review />} />
        <Route path="/inbox" element={<Inbox />} />
        <Route path="/settings" element={<Settings />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
