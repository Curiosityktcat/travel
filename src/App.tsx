import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { ProtectedRoute } from './components/ProtectedRoute'
import { AuthProvider } from './lib/auth'
import { ChangePassword } from './pages/ChangePassword'
import { Login } from './pages/Login'
import { Members } from './pages/Members'
import { TripDetail } from './pages/TripDetail'
import { TripsHome } from './pages/TripsHome'
import { MobileCapture } from './pages/MobileCapture'
import { PublicHome } from './pages/PublicHome'
import { PublicGuide } from './pages/PublicGuide'
import { Register } from './pages/Register'
import { VerifyEmail } from './pages/VerifyEmail'
import { PostDetail } from './pages/PostDetail'
import { JournalDetail } from './pages/JournalDetail'
import { MyPage } from './pages/MyPage'
import { Moderation } from './pages/Moderation'
import { Bookings } from './pages/Bookings'
import { TripHistory } from './pages/TripHistory'

export default function App() {
  return <BrowserRouter><AuthProvider><Routes>
    <Route path="/login" element={<Login />} />
    <Route path="/register" element={<Register />} />
    <Route path="/verify-email" element={<VerifyEmail />} />
    <Route path="/" element={<PublicHome />} />
    <Route path="/guide/:tripId" element={<PublicGuide />} />
    <Route path="/journal/:journalId" element={<JournalDetail />} />
    <Route path="/post/:postId" element={<PostDetail />} />
    <Route element={<ProtectedRoute />}>
      <Route path="/change-password" element={<ChangePassword />} />
      <Route path="/member-trips" element={<TripsHome />} />
      <Route path="/trip/:tripId" element={<TripDetail />} />
      <Route path="/trip/:tripId/members" element={<Members />} />
      <Route path="/trip/:tripId/bookings" element={<Bookings />} />
      <Route path="/trip/:tripId/history" element={<TripHistory />} />
      <Route path="/m" element={<MobileCapture />} />
      <Route path="/m/inbox" element={<MobileCapture />} />
      <Route path="/me" element={<MyPage />} />
      <Route path="/admin/moderation" element={<Moderation />} />
    </Route>
    <Route path="*" element={<PublicHome />} />
  </Routes></AuthProvider></BrowserRouter>
}
