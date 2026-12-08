import { Route, Routes } from 'react-router';

import { RequireAuth } from './auth/RequireAuth';
import { AppShell } from './components/AppShell';
import { GoalDetailPage } from './pages/GoalDetailPage';
import { GoalEditorPage } from './pages/GoalEditorPage';
import { HomePage } from './pages/HomePage';
import { JoinPage } from './pages/JoinPage';
import { LoginPage } from './pages/LoginPage';
import { NotFoundPage } from './pages/NotFoundPage';
import { RegisterPage } from './pages/RegisterPage';
import { TeamPage } from './pages/TeamPage';

/**
 * Route table, in the order of the main flow (build recommendation §4 step 5):
 * register / log in → join by invite → W1 timeline and Today → W2 proof sheet
 * (opened over W1, not a page) → W3 goal detail → goal editor.
 */
export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route element={<RequireAuth />}>
        <Route path="/join/:code" element={<JoinPage />} />
        <Route element={<AppShell />}>
          <Route path="/" element={<HomePage />} />
          <Route path="/team" element={<TeamPage />} />
          <Route path="/goals/new" element={<GoalEditorPage />} />
          <Route path="/occurrences/:occurrenceId" element={<GoalDetailPage />} />
        </Route>
      </Route>
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
