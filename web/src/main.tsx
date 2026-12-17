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
import TemplateImport from './pages/TemplateImport'
import Present from './pages/Present'
import Skills from './pages/Skills'
import Showcase from './pages/Showcase'
import ShowcaseView from './pages/ShowcaseView'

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
          <Route path="/templates/import" element={<TemplateImport />} />
          <Route path="/skills" element={<Skills />} />
          <Route path="/showcase" element={<Showcase />} />
          <Route path="/showcase/:id" element={<ShowcaseView />} />
        </Route>
      </Routes>
    </BrowserRouter>
  </StrictMode>,
)
