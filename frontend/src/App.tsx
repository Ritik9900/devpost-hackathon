import { useEffect } from 'react';
import { Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom';
import { RingWatcher } from './components/RingWatcher';
import { Call } from './pages/call/Call';
import { FollowUp } from './pages/followup/FollowUp';
import { Guide } from './pages/guide/Guide';
import { Landing } from './pages/landing/Landing';
import { LogIn } from './pages/LogIn';
import { NotFound } from './pages/NotFound';
import { Promises } from './pages/promises/Promises';
import { Setup } from './pages/Setup';
import { SignUp } from './pages/SignUp';
import { Start } from './pages/Start';
import { UnderTheHood } from './pages/hood/UnderTheHood';
import { ByPhone } from './pages/live/ByPhone';
import { Dashboard } from './pages/live/Dashboard';
import { LiveFollowUp } from './pages/live/LiveFollowUp';
import { isLive } from './services';
import { useAuth } from './state/authContext';
import { WorkspaceProvider } from './state/WorkspaceProvider';

export function App() {
  const { user } = useAuth();
  // The saved session is still being checked. This takes a few milliseconds.
  if (user === undefined) return null;
  if (user === null) return <AppRoutes />;
  return (
    <WorkspaceProvider key={user.id} userId={user.id}>
      <RingWatcher />
      <AppRoutes />
    </WorkspaceProvider>
  );
}

function AppRoutes() {
  return (
    <>
      <ScrollToPlace />
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/signup" element={<SignUp />} />
        <Route path="/login" element={<LogIn />} />
        <Route path="/guide" element={<Guide />} />
        <Route path="/under-the-hood" element={<UnderTheHood />} />
        {isLive && <Route path="/by-phone" element={<ByPhone />} />}
        <Route element={<RequireUser />}>
          <Route path="/start" element={<Start />} />
          <Route path="/call/new" element={<Setup />} />
          <Route path="/call/:id" element={<Call />} />
          <Route path="/followup/live" element={<LiveFollowUp />} />
          <Route path="/followup/:id" element={<FollowUp />} />
          {isLive && <Route path="/dashboard" element={<Dashboard />} />}
          <Route path="/promises" element={<Promises />} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Routes>
    </>
  );
}

/** Sends visitors to log in, then back to the page they asked for. */
function RequireUser() {
  const { user } = useAuth();
  const { pathname, search } = useLocation();
  return user ? <Outlet /> : <Navigate to="/login" replace state={{ from: pathname + search }} />;
}

/** New pages open at the top, and links such as /guide#privacy open at their section. */
function ScrollToPlace() {
  const { pathname, hash, key } = useLocation();
  // Following the same section link twice should scroll to it again.
  const visit = hash ? key : '';
  useEffect(() => {
    const target = hash ? document.getElementById(hash.slice(1)) : null;
    if (target) target.scrollIntoView();
    else window.scrollTo({ top: 0, behavior: 'instant' });
  }, [pathname, hash, visit]);
  return null;
}
