import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { TripDetail } from './pages/TripDetail'
import { TripsHome } from './pages/TripsHome'
import { MobileCapture } from './pages/MobileCapture'

export default function App() {
  return <BrowserRouter><Routes><Route path="/" element={<TripsHome />} /><Route path="/trip/:tripId" element={<TripDetail />} /><Route path="/m" element={<MobileCapture />} /><Route path="/m/inbox" element={<MobileCapture />} /><Route path="*" element={<TripsHome />} /></Routes></BrowserRouter>
}
