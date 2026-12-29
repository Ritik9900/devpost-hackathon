/** Every promise from the last day, with its history and the next useful action. */
import { useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Button, ButtonLink } from '../../components/Button';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { Page } from '../../components/Page';
import { SCENARIO_ICONS } from '../../components/scenarioIcons';
import { STATUS_WORDS, statusTone } from '../../components/status';
import { StatusRing } from '../../components/StatusRing';
import { config } from '../../config';
import { formatDue, formatShortDay, formatTime } from '../../domain/dates';
import type { HistoryEntry, PromiseRecord } from '../../domain/types';
import { isLive } from '../../services';
import { Card } from '../../components/ui/Card';
import { EmptyState } from '../../components/ui/EmptyState';
import { Icon, type IconName } from '../../components/ui/Icon';
import { PageHeader } from '../../components/ui/PageHeader';
import { dateTime, relativeTime } from '../../components/ui/time';
import { Toast } from '../../components/ui/Toast';
import { useToast } from '../../components/ui/useToast';
import { useWorkspace } from '../../state/workspaceContext';
import styles from './Promises.module.css';

const GROUPS: { id: string; name: string; icon: IconName; holds: (promise: PromiseRecord) => boolean }[] = [
  { id: 'attention', name: 'Needs attention', icon: 'alert', holds: ({ status }) => status === 'partial' || status === 'broken' },
  { id: 'waiting', name: 'Waiting', icon: 'clock', holds: ({ status }) => status === 'waiting' },
  { id: 'kept', name: 'Kept', icon: 'check', holds: ({ status }) => status === 'kept' },
];

const dueAt = (promise: PromiseRecord) => promise.notes.due?.at ?? '';

export function Promises() {
  const { promises, removePromise } = useWorkspace();
  const [query, setQuery] = useSearchParams();
  const filter = GROUPS.find(({ id }) => id === query.get('status'))?.id ?? null;
  const totals = GROUPS.map(({ holds, ...group }) => ({
    ...group,
    items: promises.filter(holds).sort((a, b) => group.id === 'kept' ? 0
      : (dueAt(a) || '\uffff').localeCompare(dueAt(b) || '\uffff')),
  }));
  const groups = totals.filter(({ id, items }) => items.length > 0 && (!filter || filter === id));
  const visible = groups.flatMap(({ items }) => items);
  const opened = visible.find(({ id }) => id === query.get('show'));
  const picked = opened ?? visible[0];

  function choose(id: string | null) {
    const next = new URLSearchParams(query);
    if (id) next.set('show', id);
    else next.delete('show');
    setQuery(next, { replace: true });
  }

  return (
    <Page title="Promises">
      <PageHeader
        title="My promises"
        description="What companies told you they would do, and whether it happened."
      />

      {promises.length > 0 && (
        <div className={styles.tiles} role="group" aria-label="Filter by outcome" data-detail={Boolean(opened)}>
          <Button size="small" look={filter ? 'darkOutline' : 'primary'} aria-pressed={!filter} onClick={() => setQuery({})}>
            All promises
          </Button>
          {totals.map(({ id, name, icon, items }) => (
            <Button
              key={id}
              size="small"
              look={filter === id ? 'primary' : 'darkOutline'}
              aria-pressed={filter === id}
              onClick={() => setQuery({ status: id })}
            >
              <Icon name={icon} size={16} /> {name} ({items.length})
            </Button>
          ))}
        </div>
      )}

      {picked ? (
        <div className={styles.columns} data-detail={Boolean(opened)}>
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
                        onPick={() => choose(promise.id)}
                      />
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
          <div className={styles.detailPane}>
            <Button className={styles.backToList} look="text" onClick={() => choose(null)}>Back to promises</Button>
            <Details key={picked.id} promise={picked} onDelete={() => removePromise(picked.id)} />
          </div>
        </div>
      ) : (
        <Card>
          <EmptyState
            icon="note"
            title={filter ? 'No promises with this status' : 'Nothing promised yet'}
            action={
              filter ? <Button onClick={() => setQuery({})}>See all promises</Button> : <ButtonLink to="/call/new">
                <Icon name="phone" size={18} />
                Start a test call
              </ButtonLink>
            }
          >
            {filter ? 'Choose another status to see more promises.' : 'Make a test call to see the promises here.'}
          </EmptyState>
        </Card>
      )}

      <p className={styles.retention}>
        <Icon name="lock" size={16} />
        Promises from test calls are deleted after {config.testDataHours} hours.
      </p>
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
      <span className={styles.rowIcon}>
        <Icon name={SCENARIO_ICONS[promise.scenarioId]} size={20} />
      </span>
      <span className={styles.rowMain}>
        <b>{notes.what}</b>
        <span>{company}</span>
      </span>
      <span className={styles.rowEnd}>
        <b style={{ color: statusTone(status) }}>
          <StatusRing status={status} size={14} />
          {STATUS_WORDS[status]}
        </b>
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
  const [deleting, setDeleting] = useState(false);
  const { notes, status, company, history, id } = promise;
  const waiting = status === 'waiting';
  // A preview keeps the time of the check it has already made, which is not a next one.
  const checkAt = waiting || isLive ? promise.checkAt : null;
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
              <Icon name="phone" size={18} />
              Call them again with this promise
            </ButtonLink>
          )}
          {waiting && checkAt && (
            <Button look="darkOutline" onClick={() => followUps.cancel(id)}>
              Cancel the follow-up
            </Button>
          )}
          <Button look="text" className={styles.remove} onClick={() => setDeleting(true)}>
            <Icon name="trash" size={18} />
            Delete this promise
          </Button>
        </div>
      </div>
      {deleting && (
        <ConfirmDialog
          title="Delete this promise?"
          confirm="Delete promise"
          cancel="Keep it"
          onClose={() => setDeleting(false)}
          onConfirm={onDelete}
        >
          This removes the notes and cancels any follow-up call about it. You can’t undo it.
        </ConfirmDialog>
      )}
      <Toast message={toast} onClose={clearToast} />
    </article>
  );
}

function historyTime({ at, hasTime }: HistoryEntry): string {
  const date = new Date(at);
  return hasTime ? `${formatShortDay(date)}, ${formatTime(date)}` : formatShortDay(date);
}
