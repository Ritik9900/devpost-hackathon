/** Every promise from the last day, with its history and the next useful action. */
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Button, ButtonLink } from '../../components/Button';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { Notice } from '../../components/Notice';
import { Page } from '../../components/Page';
import { STATUS_WORDS, statusTone } from '../../components/status';
import { StatusRing } from '../../components/StatusRing';
import { config } from '../../config';
import { formatDue, formatShortDay, formatTime } from '../../domain/dates';
import type { HistoryEntry, PromiseRecord } from '../../domain/types';
import { isLive } from '../../services';
import { Icon } from '../../components/ui/Icon';
import { dateTime, relativeTime } from '../../components/ui/time';
import { Toast } from '../../components/ui/Toast';
import { useToast } from '../../components/ui/useToast';
import { useWorkspace } from '../../state/workspaceContext';
import styles from './Promises.module.css';

const GROUPS: { name: string; holds: (promise: PromiseRecord) => boolean }[] = [
  { name: 'Needs another call', holds: ({ status }) => status === 'partial' || status === 'broken' },
  { name: 'Waiting', holds: ({ status }) => status === 'waiting' },
  { name: 'Closed', holds: ({ status }) => status === 'kept' },
];

export function Promises() {
  const { promises, removePromise, clearPromises } = useWorkspace();
  const [pickedId, setPickedId] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);

  const groups = GROUPS.map(({ name, holds }) => ({ name, items: promises.filter(holds) })).filter(
    ({ items }) => items.length > 0,
  );
  const picked = promises.find(({ id }) => id === pickedId) ?? groups[0]?.items[0] ?? null;

  return (
    <Page title="Promises">
      <div className={styles.top}>
        <div>
          <h1>What were you promised?</h1>
          <p>
            From your test calls. Deleted after {config.testDataHours} hours.{' '}
            {promises.length > 0 && (
              <Button look="text" onClick={() => setConfirming(true)}>
                Delete everything now
              </Button>
            )}
          </p>
        </div>
        {picked && <ButtonLink to="/call/new">Start a test call</ButtonLink>}
      </div>

      {picked ? (
        <div className={styles.columns}>
          <div className={styles.lists}>
            {groups.map(({ name, items }) => (
              <section key={name}>
                <h2>{name}</h2>
                <ul>
                  {items.map((promise) => (
                    <li key={promise.id}>
                      <Row
                        promise={promise}
                        picked={promise.id === picked.id}
                        onPick={() => setPickedId(promise.id)}
                      />
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
          <Details key={picked.id} promise={picked} onDelete={() => removePromise(picked.id)} />
        </div>
      ) : (
        <Notice title="Nothing promised yet" actions={<ButtonLink look="dark" to="/call/new">Start a test call</ButtonLink>}>
          Make a test call, and the promises you hear will be listed here.
        </Notice>
      )}

      {confirming && (
        <ConfirmDialog
          title="Delete all your test data?"
          confirm="Delete everything"
          cancel="Keep it"
          onClose={() => setConfirming(false)}
          onConfirm={clearPromises}
        >
          This removes every promise and cancels any follow-up call. You can’t undo it.
        </ConfirmDialog>
      )}
    </Page>
  );
}

function Row({ promise, picked, onPick }: { promise: PromiseRecord; picked: boolean; onPick: () => void }) {
  const { notes, status, company, told, missedCall } = promise;
  let detail = told ?? '';
  if (status === 'waiting') {
    if (missedCall) detail = 'You missed the call';
    else detail = notes.due ? `Due ${formatShortDay(new Date(notes.due.at))}` : 'No date given';
  }
  return (
    <button type="button" className={styles.row} aria-pressed={picked} onClick={onPick}>
      <StatusRing status={status} />
      <span className={styles.rowMain}>
        <b>{notes.what}</b>
        <span>{company}</span>
      </span>
      <span className={styles.rowEnd}>
        <b style={{ color: statusTone(status) }}>{STATUS_WORDS[status]}</b>
        <span>{detail}</span>
      </span>
    </button>
  );
}

function Details({ promise, onDelete }: { promise: PromiseRecord; onDelete: () => void }) {
  const { followUps, canRing } = useWorkspace();
  const navigate = useNavigate();
  const [toast, showToast, clearToast] = useToast();
  const [calling, setCalling] = useState(false);
  const { notes, status, company, history, checkAt, id } = promise;
  const waiting = status === 'waiting';
  const chase = status === 'partial' || status === 'broken';
  const canCallNow = (waiting || chase) && config.callbacksEnabled;
  const cannotRing = isLive && canRing === false;

  async function callNow() {
    if (!isLive) {
      void navigate(`/followup/${id}`);
      return;
    }
    setCalling(true);
    const problem = await followUps.callNow(id);
    setCalling(false);
    showToast(
      problem
        ? { tone: 'problem', text: problem }
        : { tone: 'success', text: 'Calling you now. Keep this tab open to answer.' },
    );
  }

  const upcoming: HistoryEntry | null =
    waiting && checkAt ? { at: checkAt, hasTime: true, text: 'I’ll call you to ask whether it happened.' } : null;

  return (
    <article className={styles.details} aria-label="Promise details">
      <header>
        <p>{company}</p>
        <h2>{notes.what}</h2>
        <span className={styles.badge}>
          <StatusRing status={status} size={18} />
          {STATUS_WORDS[status]}
        </span>
      </header>
      <div className={styles.body}>
        <dl>
          <div>
            <dt>Due by</dt>
            <dd>{formatDue(notes.due)}</dd>
          </div>
          <div>
            <dt>Reference</dt>
            <dd className={styles.reference}>{notes.reference}</dd>
          </div>
          <div>
            <dt>You need to</dt>
            <dd>{notes.need}</dd>
          </div>
        </dl>
        {notes.hedged && <p className={styles.doubt}>They said “should”, not “will”.</p>}

        {canCallNow && (
          <section className={styles.followUp} aria-label="Follow-up call">
            <span className={styles.followUpIcon}>
              <Icon name="clock" size={20} />
            </span>
            <div className={styles.followUpText}>
              <b>{checkAt ? `Next check ${relativeTime(checkAt)}` : 'No check scheduled'}</b>
              <span>
                {cannotRing
                  ? 'This browser can’t take calls right now, so the witness can’t ring you here. Reload the page to try again.'
                  : checkAt
                    ? `The witness will call on ${dateTime(checkAt)}. Don’t want to wait?`
                    : 'Want to report what happened? The witness can call you now.'}
              </span>
            </div>
            <Button look="primary" size="small" disabled={calling || cannotRing} onClick={() => void callNow()}>
              <Icon name="phone" size={16} />
              {calling ? 'Calling…' : 'Call me now'}
            </Button>
          </section>
        )}

        <h3>What happened</h3>
        <ol>
          {[...history, ...(upcoming ? [upcoming] : [])].map((entry) => (
            <li key={`${entry.at}${entry.text}`}>
              <span>{historyTime(entry)}</span>
              <span>{entry.text}</span>
            </li>
          ))}
        </ol>

        <div className={styles.actions}>
          {chase && (
            <ButtonLink look="dark" to={`/call/new?about=${id}`}>
              Call them again with this promise
            </ButtonLink>
          )}
          {waiting && checkAt && (
            <Button look="darkOutline" onClick={() => followUps.cancel(id)}>
              Cancel the follow-up
            </Button>
          )}
          <Button look="text" className={styles.remove} onClick={onDelete}>
            Delete this promise
          </Button>
        </div>
      </div>
      <Toast message={toast} onClose={clearToast} />
    </article>
  );
}

function historyTime({ at, hasTime }: HistoryEntry): string {
  const date = new Date(at);
  return hasTime ? `${formatShortDay(date)}, ${formatTime(date)}` : formatShortDay(date);
}
