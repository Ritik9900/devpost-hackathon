/**
 * Promises for people who used the witness by phone (F13). The code is read out on a call to the
 * number, because caller ID can be faked but a ring-back reaches the real line.
 */
import { useState, type FormEvent } from 'react';
import { Button } from '../../components/Button';
import { Page } from '../../components/Page';
import { Badge, type Tone } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
import { CodeInput } from '../../components/ui/CodeInput';
import { EmptyState } from '../../components/ui/EmptyState';
import { Icon } from '../../components/ui/Icon';
import { PageHeader } from '../../components/ui/PageHeader';
import { formatDue } from '../../domain/dates';
import { ApiError } from '../../services/api';
import {
  fetchPhonePromises,
  leavePhonePromises,
  requestCode,
  verifyCode,
  type PhonePromise,
} from '../../services/serverData';
import styles from './ByPhone.module.css';

type Step = 'number' | 'code' | 'promises';

const STEPS: { id: Step; label: string }[] = [
  { id: 'number', label: 'Your number' },
  { id: 'code', label: 'Code' },
  { id: 'promises', label: 'Promises' },
];

const KIND_WORDS: Record<PhonePromise['kind'], string> = {
  commitment: 'They will',
  requirement: 'You need to',
  accepted_task: 'You said you would',
};

const STATUS: Record<string, { label: string; tone: Tone }> = {
  heard: { label: 'Heard', tone: 'neutral' },
  read_back: { label: 'Read back', tone: 'info' },
  due: { label: 'Waiting', tone: 'witness' },
  kept: { label: 'Kept', tone: 'success' },
  partial: { label: 'Partly kept', tone: 'warning' },
  broken: { label: 'Not kept', tone: 'danger' },
  unreached: { label: 'Couldn’t reach you', tone: 'danger' },
};

function problem(error: unknown): string {
  const code = error instanceof ApiError ? error.code : '';
  if (code === 'too-many-attempts') return 'Too many tries. Wait a while, then try again.';
  if (code === 'bad-number') return 'That doesn’t look like a phone number. Include the country code.';
  if (code === 'wrong-code') return 'That code didn’t work. Check it, or ask for a new one.';
  return 'Something went wrong. Please try again.';
}

function money(minor: number, currency: string | null): string {
  return new Intl.NumberFormat('en', { style: 'currency', currency: currency ?? 'USD' }).format(minor / 100);
}

export function ByPhone() {
  const [step, setStep] = useState<Step>('number');
  const [phone, setPhone] = useState('');
  const [code, setCode] = useState('');
  const [promises, setPromises] = useState<PhonePromise[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (failure) {
      setError(problem(failure));
    } finally {
      setBusy(false);
    }
  }

  const ask = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      await requestCode(phone);
      setCode('');
      setStep('code');
    });
  };

  const check = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      await verifyCode(phone, code);
      setPromises(await fetchPhonePromises());
      setStep('promises');
    });
  };

  const finish = () =>
    void leavePhonePromises().finally(() => {
      setPromises([]);
      setCode('');
      setStep('number');
    });

  const current = STEPS.findIndex((item) => item.id === step);

  return (
    <Page title="Your promises by phone">
      <PageHeader
        title="Your promises by phone"
        description="Used the witness on a phone call? See what you were promised, and whether it happened."
      />
      <div className={styles.layout}>
        <aside className={styles.explain} aria-label="How it works">
          <ol className={styles.how}>
            <li>
              <span className={styles.howIcon}>
                <Icon name="phone" size={18} />
              </span>
              <div>
                <b>Enter the number you called from</b>
                <p>We only call numbers that agreed to calls, between 9 am and 8 pm their time.</p>
              </div>
            </li>
            <li>
              <span className={styles.howIcon}>
                <Icon name="lock" size={18} />
              </span>
              <div>
                <b>We call it and read a six-digit code</b>
                <p>A call reaches the real line, so nobody else can see your promises.</p>
              </div>
            </li>
            <li>
              <span className={styles.howIcon}>
                <Icon name="list" size={18} />
              </span>
              <div>
                <b>See your promises for 30 minutes</b>
                <p>The page only shows them. It changes nothing.</p>
              </div>
            </li>
          </ol>
        </aside>

        <Card className={styles.card}>
          <ol className={styles.steps} aria-label="Progress">
            {STEPS.map((item, index) => (
              <li
                key={item.id}
                className={styles.step}
                data-state={index < current ? 'done' : index === current ? 'current' : 'todo'}
                aria-current={index === current ? 'step' : undefined}
              >
                <span className={styles.stepNumber}>{index < current ? <Icon name="check" size={14} /> : index + 1}</span>
                {item.label}
              </li>
            ))}
          </ol>

          {error && (
            <p className={styles.error} role="alert">
              <Icon name="alert" size={18} />
              {error}
            </p>
          )}

          {step === 'number' && (
            <form className={styles.form} onSubmit={ask}>
              <label htmlFor="phone" className={styles.label}>
                Phone number
              </label>
              <input
                id="phone"
                className={styles.input}
                type="tel"
                autoComplete="tel"
                required
                placeholder="+1 212 555 0100"
                value={phone}
                onChange={(event) => setPhone(event.target.value)}
              />
              <p className={styles.hint}>Include the country code if it isn’t a US number.</p>
              <Button type="submit" disabled={busy || phone.trim().length < 4}>
                {busy ? 'Calling…' : 'Call me with a code'}
              </Button>
            </form>
          )}

          {step === 'code' && (
            <form className={styles.form} onSubmit={check}>
              <p>
                If <b className="mono">{phone}</b> uses the service, it’s ringing now. Enter the code you hear.
              </p>
              <CodeInput label="Six-digit code" value={code} onChange={setCode} disabled={busy} />
              <div className={styles.row}>
                <Button type="submit" disabled={busy || code.length !== 6}>
                  {busy ? 'Checking…' : 'Show my promises'}
                </Button>
                <Button type="button" look="text" onClick={() => setStep('number')}>
                  Use another number
                </Button>
              </div>
            </form>
          )}

          {step === 'promises' && (
            <div className={styles.results}>
              {promises.length === 0 ? (
                <EmptyState icon="list" title="No promises for this number">
                  Promises appear here after the witness hears them on a call.
                </EmptyState>
              ) : (
                <ul className={styles.list}>
                  {promises.map((promise) => {
                    const status = STATUS[promise.status] ?? { label: promise.status, tone: 'neutral' as Tone };
                    return (
                      <li key={promise.id} className={styles.promise}>
                        <div className={styles.promiseTop}>
                          <span className={styles.kind}>{KIND_WORDS[promise.kind]}</span>
                          <Badge tone={status.tone}>{status.label}</Badge>
                        </div>
                        <p className={styles.what}>
                          {promise.what}
                          {promise.amountMinor !== null && ` (${money(promise.amountMinor, promise.currency)})`}
                          {promise.conditions && <span className={styles.soft}>, {promise.conditions}</span>}
                        </p>
                        <dl className={styles.facts}>
                          <div>
                            <dt>Due</dt>
                            <dd>{promise.due ? formatDue(promise.due) : 'No date given'}</dd>
                          </div>
                          {promise.reference && (
                            <div>
                              <dt>Reference</dt>
                              <dd className="mono">{promise.reference}</dd>
                            </div>
                          )}
                          {promise.company && (
                            <div>
                              <dt>Company</dt>
                              <dd>{promise.company}</dd>
                            </div>
                          )}
                        </dl>
                        {promise.hedged && <p className={styles.soft}>They said “should”, not “will”.</p>}
                      </li>
                    );
                  })}
                </ul>
              )}
              <Button look="darkOutline" onClick={finish}>
                Done
              </Button>
            </div>
          )}
        </Card>
      </div>
    </Page>
  );
}
