import { Link, Navigate, useLocation } from 'react-router-dom';
import { LogInForm } from '../components/auth/LogInForm';
import { PageTitle } from '../components/Page';
import { PromiseExample } from '../components/PromiseExample';
import { SplitLayout } from '../components/SplitLayout';
import { useAuth } from '../state/authContext';
import styles from './Auth.module.css';

export function LogIn() {
  const { user } = useAuth();
  // Set by RequireAuth when someone opens a private page first.
  const { state } = useLocation();
  const from = (state as { from?: string } | null)?.from;
  if (user) return <Navigate to={from ?? '/promises'} replace />;
  return (
    <SplitLayout
      narrow
      corner={
        <>
          New here?{' '}
          <Link className={styles.switch} to="/signup" state={state}>
            Sign up
          </Link>
        </>
      }
      asideLabel="How it works"
      aside={
        <PromiseExample
          said="Monday. A letting agent says:"
          promise="A plumber will be with you tomorrow before noon."
          asked="Tuesday. Your witness calls and asks:"
          question="Did the plumber come before noon?"
        />
      }
    >
      <PageTitle>Log in</PageTitle>
      <h1>Log in</h1>
      <p className={styles.intro}>See what you were promised and what’s still open.</p>
      <LogInForm />
    </SplitLayout>
  );
}
