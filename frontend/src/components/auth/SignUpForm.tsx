import { useState, type FormEvent } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { config } from '../../config';
import { AuthError, isEmail } from '../../services/auth';
import { useAuth } from '../../state/authContext';
import { Button } from '../Button';
import { authMessage } from './messages';
import { PasswordField, TextField } from './TextField';
import styles from './forms.module.css';

export function SignUpForm() {
  const { state } = useLocation();
  const { signUp } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<unknown>(null);

  const enough = password.length >= config.minPasswordLength;
  const taken = failure instanceof AuthError && failure.code === 'email-taken';

  async function submit(event: FormEvent) {
    event.preventDefault();
    setTried(true);
    if (busy || !isEmail(email) || !enough) return;
    setBusy(true);
    setFailure(null);
    try {
      // The sign-up page moves on by itself once there is a user.
      await signUp(email, password);
    } catch (error) {
      setFailure(error);
      setBusy(false);
    }
  }

  let emailError = null;
  if (taken) {
    emailError = (
      <>
        This email already has an account. <Link to="/login" state={state}>Log in instead</Link>
      </>
    );
  } else if (tried && !isEmail(email)) {
    emailError = email ? 'That email looks incomplete. Try name@example.com.' : 'Enter your email.';
  }

  return (
    <form onSubmit={(event) => void submit(event)} noValidate className={styles.form}>
      {failure !== null && !taken && (
        <p role="alert" className={styles.problem}>
          {authMessage(failure)}
        </p>
      )}
      <TextField
        label="Email"
        type="email"
        autoComplete="email"
        value={email}
        onChange={(value) => {
          setEmail(value);
          setFailure(null);
        }}
        error={emailError}
      />
      <PasswordField
        label="Password"
        autoComplete="new-password"
        value={password}
        onChange={setPassword}
        invalid={tried && !enough}
        hint={<PasswordRule length={password.length} failed={tried && !enough} />}
      />
      <div>
        <Button type="submit" wide disabled={busy}>
          {busy ? 'Creating your account…' : 'Create account'}
        </Button>
        <p className={styles.small}>
          We use your email only to log you in. See how we handle <Link to="/guide#privacy">your data</Link>.
        </p>
      </div>
    </form>
  );
}

/** The ring fills as the password gets long enough. */
function PasswordRule({ length, failed }: { length: number; failed: boolean }) {
  const { minPasswordLength } = config;
  const enough = length >= minPasswordLength;
  const tone = enough ? 'var(--kept)' : failed ? 'var(--broken)' : 'var(--blue)';
  const share = Math.min(100, Math.round((length / minPasswordLength) * 100));
  let text = `${minPasswordLength} or more characters. Random words work well.`;
  if (enough) text = 'Long enough.';
  else if (failed && length) text = `Use at least ${minPasswordLength} characters. You have ${length}.`;

  return (
    <p className={styles.rule} data-state={enough ? 'enough' : failed ? 'failed' : 'open'}>
      <span
        aria-hidden="true"
        className={styles.ring}
        style={{ borderColor: tone, background: `conic-gradient(${tone} ${share}%, #fff ${share}%)` }}
      />
      {text}
    </p>
  );
}
