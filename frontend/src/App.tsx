import { Route, Routes } from 'react-router';

import { HomePage } from './pages/HomePage';
import { NotFoundPage } from './pages/NotFoundPage';

/**
 * Route table. Screens W1–W7 from the Stage 1 design are added here in build
 * step 5; for now there is only a placeholder home page.
 */
export function App() {
  return (
    <Routes>
      <Route path="/" element={<HomePage />} />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
