import { useState, type FormEvent } from 'react';
import { AuthError, isEmail } from '../../services/auth';
import { useAuth } from '../../state/authContext';
import { Button } from '../Button';
import { authMessage } from './messages';
import { PasswordField, TextField } from './TextField';
import styles from './forms.module.css';

export function LogInForm() {
  const { logIn } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<unknown>(null);

  const wrong = failure instanceof AuthError && failure.code === 'wrong-details';

  async function submit(event: FormEvent) {
    event.preventDefault();
    setTried(true);
    if (busy || !isEmail(email) || !password) return;
    setBusy(true);
    setFailure(null);
    try {
      // The log-in page moves on by itself once there is a user.
      await logIn(email, password);
    } catch (error) {
      setFailure(error);
      setBusy(false);
    }
  }

  let emailError = null;
  if (tried && !isEmail(email)) {
    emailError = email ? 'That email looks incomplete. Try name@example.com.' : 'Enter your email.';
  }

  return (
    <form onSubmit={(event) => void submit(event)} noValidate className={styles.form}>
      {failure !== null && (
        <p role="alert" className={styles.problem}>
          {authMessage(failure)}
        </p>
      )}
      <TextField
        label="Email"
        type="email"
        autoComplete="username"
        value={email}
        onChange={(value) => {
          setEmail(value);
          setFailure(null);
        }}
        error={emailError}
        invalid={wrong}
      />
      <PasswordField
        label="Password"
        autoComplete="current-password"
        value={password}
        onChange={(value) => {
          setPassword(value);
          setFailure(null);
        }}
        error={tried && !password ? 'Enter your password.' : null}
        invalid={wrong}
      />
      <Button type="submit" wide disabled={busy}>
        {busy ? 'Logging in…' : 'Log in'}
      </Button>
    </form>
  );
}
