import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { ProtectedRoute } from './components/ProtectedRoute'
import { AuthProvider } from './lib/auth'
import { ChangePassword } from './pages/ChangePassword'
import { Login } from './pages/Login'
import { Members } from './pages/Members'
import { TripDetail } from './pages/TripDetail'
import { TripsHome } from './pages/TripsHome'
import { MobileCapture } from './pages/MobileCapture'

export default function App() {
  return <BrowserRouter><AuthProvider><Routes>
    <Route path="/login" element={<Login />} />
    <Route element={<ProtectedRoute />}>
      <Route path="/change-password" element={<ChangePassword />} />
      <Route path="/" element={<TripsHome />} />
      <Route path="/trip/:tripId" element={<TripDetail />} />
      <Route path="/trip/:tripId/members" element={<Members />} />
      <Route path="/m" element={<MobileCapture />} />
      <Route path="/m/inbox" element={<MobileCapture />} />
      <Route path="*" element={<TripsHome />} />
    </Route>
  </Routes></AuthProvider></BrowserRouter>
}
