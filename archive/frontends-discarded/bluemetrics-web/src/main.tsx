import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@itwin/itwinui-react/styles.css'
import '@itwin/itwinui-layouts-css/styles.css'
import './index.css'
import App from './App.tsx'
import { ThemeProvider } from '@itwin/itwinui-react'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ThemeProvider theme="os">
      <App />
    </ThemeProvider>
  </StrictMode>,
)
