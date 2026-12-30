import { Link, Navigate, useLocation } from 'react-router-dom';
import { SignUpForm } from '../components/auth/SignUpForm';
import { PageTitle } from '../components/Page';
import { PromiseExample } from '../components/PromiseExample';
import { SplitLayout } from '../components/SplitLayout';
import { useAuth } from '../state/authContext';
import styles from './Auth.module.css';

export function SignUp() {
  const { user } = useAuth();
  const { state } = useLocation();
  const from = (state as { from?: string } | null)?.from;
  if (user) return <Navigate to={from ?? '/call/new'} replace />;
  return (
    <SplitLayout
      narrow
      corner={
        <>
          Have an account?{' '}
          <Link className={styles.switch} to="/login" state={state}>
            Log in
          </Link>
        </>
      }
      asideLabel="How it works"
      aside={
        <PromiseExample
          said="Wednesday. An online store says:"
          promise="We’ll refund the full $129 to your card by Friday."
          asked="Saturday. Your witness calls and asks:"
          question="Did the full $129 arrive?"
        />
      }
    >
      <PageTitle>Create your account</PageTitle>
      <h1>Create your account</h1>
      <p className={styles.intro}>It keeps your promises in one place, where only you can see them.</p>
      <SignUpForm />
    </SplitLayout>
  );
}
