import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import './index.css'
import { AppShell } from './components/AppShell'
import { FontLoader } from './components/FontLoader'
import Home from './pages/Home'
import ConversationPage from './pages/Conversation'
import Templates from './pages/Templates'
import TemplateNew from './pages/TemplateNew'
import Present from './pages/Present'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <FontLoader />
    <BrowserRouter>
      <Routes>
        <Route path="/present/:deckId" element={<Present />} />
        <Route element={<AppShell />}>
          <Route path="/" element={<Home />} />
          <Route path="/c/:id" element={<ConversationPage />} />
          <Route path="/templates" element={<Templates />} />
          <Route path="/templates/new" element={<TemplateNew />} />
        </Route>
      </Routes>
    </BrowserRouter>
  </StrictMode>,
)
