import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'

// Ketcher's standalone WASM worker is not compatible with Strict Mode remounts.
createRoot(document.getElementById('root')!).render(<App />)
