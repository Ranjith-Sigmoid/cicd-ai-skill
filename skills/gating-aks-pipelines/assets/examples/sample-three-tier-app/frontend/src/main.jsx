import React from 'react'
import { createRoot } from 'react-dom/client'
const API = import.meta.env.VITE_API_BASE || '/api'
function App() { return <h1>Shopfront (API: {API})</h1> }
createRoot(document.getElementById('root')).render(<App />)
