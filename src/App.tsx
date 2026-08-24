import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { TripDetail } from './pages/TripDetail'
import { TripsHome } from './pages/TripsHome'

export default function App() {
  return <BrowserRouter><Routes><Route path="/" element={<TripsHome />} /><Route path="/trip/:tripId" element={<TripDetail />} /><Route path="*" element={<TripsHome />} /></Routes></BrowserRouter>
}
