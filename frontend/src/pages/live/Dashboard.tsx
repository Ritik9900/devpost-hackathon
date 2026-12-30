/**
 * For admins: who is waiting for a follow-up, what about and when, and what the service is doing.
 * Phone numbers are masked and real callers' references shortened; calls, jobs and live events
 * carry no words from any call.
 */
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Button } from '../../components/Button';
import { Notice } from '../../components/Notice';
import { Page } from '../../components/Page';
import { Badge, type Tone } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
import { DataTable, type Column } from '../../components/ui/DataTable';
import { EmptyState } from '../../components/ui/EmptyState';
import { Icon, type IconName } from '../../components/ui/Icon';
import { PageHeader } from '../../components/ui/PageHeader';
import { StatTile } from '../../components/ui/StatTile';
import { Tabs } from '../../components/ui/Tabs';
import { clockTime, dateTime, relativeTime } from '../../components/ui/time';
import { Toast } from '../../components/ui/Toast';
import { useToast } from '../../components/ui/useToast';
import { formatShortDue } from '../../domain/dates';
import { ApiError, listen, type ServerEvent } from '../../services/api';
import {
  adminCancelFollowUp,
  adminFollowUpNow,
  endTestCall,
  fetchAdminCalls,
  fetchAdminFollowUps,
  fetchAdminJobs,
  fetchAdminTestCalls,
  fetchOverview,
  FOLLOW_UP_REFUSALS,
  type AdminCall,
  type AdminJob,
  type AdminPromise,
  type AdminTestCall,
  type Overview,
  type PersonFollowUps,
} from '../../services/serverData';
import { useAuth } from '../../state/authContext';
import styles from './Dashboard.module.css';

const REFRESH_MS = 10_000;
const FEED_LENGTH = 50;

type TabId = 'followups' | 'calls' | 'tests' | 'jobs' | 'activity';

const PROMISE_STATUS: Record<string, { label: string; tone: Tone }> = {
  heard: { label: 'Heard', tone: 'neutral' },
  read_back: { label: 'Read back', tone: 'info' },
  due: { label: 'Check due', tone: 'witness' },
  kept: { label: 'Kept', tone: 'success' },
  partial: { label: 'Partly kept', tone: 'warning' },
  broken: { label: 'Not kept', tone: 'danger' },
  unreached: { label: 'Unreached', tone: 'danger' },
  cancelled: { label: 'Cancelled', tone: 'neutral' },
};

const JOB_STATUS: Record<string, Tone> = {
  scheduled: 'info',
  dialing: 'witness',
  in_progress: 'witness',
  done: 'success',
  failed: 'warning',
  unreached: 'danger',
  cancelled: 'neutral',
};

const PERSON_ICON: Record<PersonFollowUps['user']['kind'], IconName> = {
  browser: 'globe',
  phone: 'phone',
  simulated: 'bot',
};

const KIND_WORDS: Record<AdminPromise['kind'], string> = {
  commitment: 'Company will',
  requirement: 'Caller must',
  accepted_task: 'Caller will',
};

const words = (value: string) => value.replaceAll('_', ' ');

export function Dashboard() {
  const { user } = useAuth();
  if (!user?.isAdmin) {
    return (
      <Page title="Dashboard">
        <Notice heading="h1" tone="problem" title="Admins only">
          Ask the owner to add your email to ADMIN_EMAILS on the server.
        </Notice>
      </Page>
    );
  }
  return <AdminDashboard />;
}

function AdminDashboard() {
  const [tab, setTab] = useState<TabId>('followups');
  const [overview, setOverview] = useState<Overview | null>(null);
  const [simulationReady, setSimulationReady] = useState(true);
  const [people, setPeople] = useState<PersonFollowUps[]>([]);
  const [calls, setCalls] = useState<AdminCall[]>([]);
  const [jobs, setJobs] = useState<AdminJob[]>([]);
  const [tests, setTests] = useState<AdminTestCall[]>([]);
  const [feed, setFeed] = useState<ServerEvent[]>([]);
  const [failed, setFailed] = useState(false);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [toast, showToast, clearToast] = useToast();

  const load = useCallback(async () => {
    try {
      const [summary, followUps, recent, queue, testCalls] = await Promise.all([
        fetchOverview(),
        fetchAdminFollowUps(),
        fetchAdminCalls(),
        fetchAdminJobs(),
        fetchAdminTestCalls(),
      ]);
      setOverview(summary.overview);
      setSimulationReady(summary.simulationReady);
      setPeople(followUps);
      setCalls(recent.calls);
      setJobs(queue.jobs);
      setTests(testCalls.testCalls);
      setFailed(false);
      setUpdatedAt(new Date());
    } catch {
      setFailed(true);
    }
  }, []);

  useEffect(() => {
    const first = setTimeout(() => void load(), 0);
    const timer = setInterval(() => void load(), REFRESH_MS);
    const stop = listen('/admin/events', (event) => {
      setFeed((all) => [event, ...all].slice(0, FEED_LENGTH));
      if (event.type === 'testCall' || event.type === 'sessionEnded') void load();
    });
    return () => {
      clearTimeout(first);
      clearInterval(timer);
      stop();
    };
  }, [load]);

  async function act(key: string, work: () => Promise<unknown>, done: string) {
    setBusy(key);
    try {
      await work();
      showToast({ tone: 'success', text: done });
      await load();
    } catch (error) {
      const code = error instanceof ApiError ? error.code : '';
      showToast({ tone: 'problem', text: FOLLOW_UP_REFUSALS[code] ?? 'That didn’t work. Please try again.' });
    } finally {
      setBusy(null);
    }
  }

  const promiseCount = useMemo(() => people.reduce((sum, person) => sum + person.promises.length, 0), [people]);
  const liveTests = tests.filter((test) => test.status !== 'ended').length;

  return (
    <Page title="Dashboard">
      <PageHeader
        eyebrow={
          failed ? (
            <Badge tone="danger" dot>
              Can’t reach the server
            </Badge>
          ) : (
            <Badge tone="success" dot pulse>
              Live
            </Badge>
          )
        }
        title="Dashboard"
        description="Who is waiting for a follow-up, what about and when, and what the service is doing now."
        actions={
          <>
            {updatedAt && <span className={styles.updated}>Updated {clockTime(updatedAt.toISOString())}</span>}
            <Button look="darkOutline" size="small" onClick={() => void load()}>
              <Icon name="refresh" size={16} />
              Refresh
            </Button>
          </>
        }
      />

      {!simulationReady && (
        <div className={styles.notice}>
          <Notice title="Test calls are switched off">
            Set GEMINI_API_KEY, GEMINI_LIVE_MODEL and the two simulated numbers on the server to turn them on.
          </Notice>
        </div>
      )}

      <div className={styles.tiles}>
        <StatTile label="Live calls" icon="phone" value={overview?.liveSessions ?? '–'} />
        <StatTile
          label="Follow-ups waiting"
          icon="clock"
          value={overview?.followUpsScheduled ?? '–'}
          tone={overview && overview.followUpsScheduled > 0 ? 'attention' : 'default'}
        />
        <StatTile label="Follow-ups today" icon="activity" value={overview?.followUpsDialledToday ?? '–'} />
        <StatTile label="Unreached today" icon="alert" value={overview?.unreachedToday ?? '–'} />
        <StatTile
          label="Calls today"
          icon="user"
          value={overview?.callsToday ?? '–'}
          hint={overview ? `${overview.testCallsToday} test calls` : undefined}
        />
      </div>

      <Tabs
        label="Dashboard sections"
        idPrefix="dash"
        selected={tab}
        onSelect={setTab}
        items={[
          { id: 'followups', label: 'Follow-ups', count: promiseCount },
          { id: 'calls', label: 'Calls', count: calls.length },
          { id: 'tests', label: 'Test calls', count: liveTests },
          { id: 'jobs', label: 'Jobs', count: jobs.length },
          { id: 'activity', label: 'Activity' },
        ]}
      />

      <div role="tabpanel" id={`dash-panel-${tab}`} aria-labelledby={`dash-tab-${tab}`}>
        {tab === 'followups' && (
          <FollowUps
            people={people}
            busy={busy}
            onNow={(promise) =>
              void act(`now:${promise.id}`, () => adminFollowUpNow(promise.id), 'Calling now. The worker dials within seconds.')
            }
            onCancel={(promise) =>
              void act(`cancel:${promise.id}`, () => adminCancelFollowUp(promise.id), 'Follow-up cancelled.')
            }
          />
        )}
        {tab === 'calls' && <CallsTable calls={calls} />}
        {tab === 'tests' && (
          <TestCallsTable
            tests={tests}
            busy={busy}
            onEnd={(test) => void act(`end:${test.id}`, () => endTestCall(test.id), 'Test call ended.')}
          />
        )}
        {tab === 'jobs' && <JobsTable jobs={jobs} />}
        {tab === 'activity' && <Activity feed={feed} />}
      </div>

      <Toast message={toast} onClose={clearToast} />
    </Page>
  );
}

// ---- follow-ups, per person ------------------------------------------------------------------

interface FollowUpsProps {
  people: PersonFollowUps[];
  busy: string | null;
  onNow: (promise: AdminPromise) => void;
  onCancel: (promise: AdminPromise) => void;
}

function FollowUps({ people, busy, onNow, onCancel }: FollowUpsProps) {
  if (people.length === 0) {
    return (
      <Card>
        <EmptyState icon="clock" title="Nobody is waiting for a follow-up">
          When the witness hears a promise, the person and the time of the check appear here.
        </EmptyState>
      </Card>
    );
  }
  return (
    <div className={styles.people}>
      <p className={styles.privacy}>
        <Icon name="lock" size={16} />
        Phone numbers are masked and real callers’ references shortened. Each view is recorded in the logs.
      </p>
      {people.map((person) => (
        <Card
          key={person.user.id}
          padding="flush"
          as="article"
          title={
            <span className={styles.person}>
              <span className={styles.avatar}>
                <Icon name={PERSON_ICON[person.user.kind]} size={18} />
              </span>
              <span className={styles.personName}>{person.user.label}</span>
            </span>
          }
          description={
            <>
              {person.user.kind === 'browser' ? 'Website account' : person.user.kind === 'simulated' ? 'Test caller' : 'Phone caller'}
              {person.user.timeZone ? ` · ${person.user.timeZone.replace('_', ' ')}` : ' · Time zone unknown'}
            </>
          }
          actions={<Badge tone="neutral">{person.promises.length === 1 ? '1 promise' : `${person.promises.length} promises`}</Badge>}
        >
          <ul className={styles.promises}>
            {person.promises.map((promise) => (
              <PromiseRow
                key={promise.id}
                promise={promise}
                busy={busy}
                onNow={() => onNow(promise)}
                onCancel={() => onCancel(promise)}
              />
            ))}
          </ul>
        </Card>
      ))}
    </div>
  );
}

function PromiseRow({
  promise,
  busy,
  onNow,
  onCancel,
}: {
  promise: AdminPromise;
  busy: string | null;
  onNow: () => void;
  onCancel: () => void;
}) {
  const status = PROMISE_STATUS[promise.status] ?? { label: words(promise.status), tone: 'neutral' as Tone };
  const next = promise.nextCheck;
  const calling = next !== null && (next.status === 'dialing' || next.status === 'in_progress');
  return (
    <li className={styles.promise}>
      <div className={styles.what}>
        <span className={styles.kind}>{KIND_WORDS[promise.kind]}</span>
        <p className={styles.whatText}>
          {promise.what}
          {promise.conditions && <span className={styles.soft}>, {promise.conditions}</span>}
        </p>
        <div className={styles.meta}>
          <Badge tone={status.tone}>{status.label}</Badge>
          {promise.hedged && <Badge tone="warning">Said “should”</Badge>}
          {promise.test && <Badge tone="info">Test call</Badge>}
          <span>
            <Icon name="calendar" size={14} /> {promise.due ? `Due ${formatShortDue(promise.due)}` : 'No date given'}
          </span>
          {promise.reference && <span className="mono">Ref {promise.reference}</span>}
        </div>
      </div>

      <div className={styles.when}>
        <span className={styles.whenLabel}>Next check</span>
        {next ? (
          <>
            <span className={styles.whenValue}>{calling ? 'Calling now' : relativeTime(next.runAt)}</span>
            <span className={styles.soft}>
              {dateTime(next.runAt)}
              {next.attempt > 1 ? ` · try ${next.attempt}` : ''}
            </span>
          </>
        ) : (
          <span className={styles.soft}>Not scheduled</span>
        )}
        {promise.lastCall && (
          <span className={styles.last}>
            Last call: <Badge tone={JOB_STATUS[promise.lastCall.status] ?? 'neutral'}>{words(promise.lastCall.status)}</Badge>
          </span>
        )}
      </div>

      <div className={styles.rowActions}>
        {promise.checkable && (
          <Button size="small" look="primary" disabled={busy !== null || calling} onClick={onNow}>
            <Icon name="phone" size={16} />
            {calling ? 'Calling…' : 'Follow up now'}
          </Button>
        )}
        {next && next.status === 'scheduled' && (
          <Button size="small" look="darkOutline" disabled={busy !== null} onClick={onCancel}>
            Cancel check
          </Button>
        )}
      </div>
    </li>
  );
}

// ---- the other tabs ------------------------------------------------------------------------

function CallsTable({ calls }: { calls: AdminCall[] }) {
  const columns: Column<AdminCall>[] = [
    { key: 'started', header: 'Started', cell: (call) => dateTime(call.createdAt), numeric: true },
    { key: 'kind', header: 'Kind', cell: (call) => words(call.kind) },
    {
      key: 'state',
      header: 'State',
      cell: (call) =>
        call.endedAt ? (
          <Badge tone="neutral">Ended</Badge>
        ) : (
          <Badge tone="success" dot pulse>
            {words(call.state).toLowerCase()}
          </Badge>
        ),
    },
    { key: 'test', header: 'Source', cell: (call) => (call.test ? <Badge tone="info">Test</Badge> : 'Phone') },
    { key: 'promises', header: 'Promises', cell: (call) => call.promises, align: 'end', numeric: true },
    { key: 'ended', header: 'Ended', cell: (call) => (call.endedAt ? relativeTime(call.endedAt) : '—'), numeric: true },
    { key: 'reason', header: 'Why it ended', cell: (call) => (call.endReason ? words(call.endReason) : '—') },
  ];
  return (
    <Card padding="flush" title="Calls" description="The latest 50 witness, practice and follow-up calls.">
      <DataTable caption="Recent calls" columns={columns} rows={calls} rowKey={(call) => call.id} empty={{ title: 'No calls yet' }} />
    </Card>
  );
}

function TestCallsTable({
  tests,
  busy,
  onEnd,
}: {
  tests: AdminTestCall[];
  busy: string | null;
  onEnd: (test: AdminTestCall) => void;
}) {
  const columns: Column<AdminTestCall>[] = [
    { key: 'started', header: 'Started', cell: (test) => dateTime(test.createdAt), numeric: true },
    { key: 'mode', header: 'Caller', cell: (test) => (test.mode === 'ai' ? 'Simulated caller' : 'Browser') },
    { key: 'scenario', header: 'Scenario', cell: (test) => test.scenario },
    { key: 'twist', header: 'Twist', cell: (test) => words(test.twist) },
    {
      key: 'status',
      header: 'Status',
      cell: (test) =>
        test.status === 'ended' ? (
          <Badge tone="neutral">Ended{test.endReason ? ` · ${words(test.endReason)}` : ''}</Badge>
        ) : (
          <Badge tone="success" dot pulse>
            {test.status}
          </Badge>
        ),
    },
    {
      key: 'actions',
      header: '',
      align: 'end',
      cell: (test) =>
        test.status === 'ended' ? null : (
          <Button size="small" look="darkOutline" disabled={busy !== null} onClick={() => onEnd(test)}>
            End call
          </Button>
        ),
    },
  ];
  return (
    <Card padding="flush" title="Test calls" description="Fictional companies voiced by Gemini. One runs at a time.">
      <DataTable caption="Test calls" columns={columns} rows={tests} rowKey={(test) => test.id} empty={{ title: 'No test calls yet' }} />
    </Card>
  );
}

function JobsTable({ jobs }: { jobs: AdminJob[] }) {
  const columns: Column<AdminJob>[] = [
    { key: 'run', header: 'Runs', cell: (job) => dateTime(job.runAt), numeric: true },
    { key: 'when', header: '', cell: (job) => relativeTime(job.runAt), numeric: true },
    { key: 'kind', header: 'Kind', cell: (job) => words(job.kind) },
    { key: 'status', header: 'Status', cell: (job) => <Badge tone={JOB_STATUS[job.status] ?? 'neutral'}>{words(job.status)}</Badge> },
    { key: 'attempt', header: 'Try', cell: (job) => job.attempt, align: 'end', numeric: true },
    { key: 'note', header: 'Note', cell: (job) => (job.lastError ? words(job.lastError) : '—') },
  ];
  return (
    <Card padding="flush" title="Follow-up jobs" description="Every call the worker has placed or will place.">
      <DataTable caption="Follow-up jobs" columns={columns} rows={jobs} rowKey={(job) => job.id} empty={{ title: 'No follow-up jobs yet' }} />
    </Card>
  );
}

function Activity({ feed }: { feed: ServerEvent[] }) {
  return (
    <Card title="Live activity" description="State changes as they happen. No words from any call.">
      {feed.length === 0 ? (
        <EmptyState icon="activity" title="Waiting for activity">
          Start a test call, or call the witness number, to see events here.
        </EmptyState>
      ) : (
        <ol className={styles.feed} aria-live="polite">
          {feed.map((event, index) => (
            <li key={`${String(event.at)}-${index}`}>
              <span className="mono">{event.at ? clockTime(String(event.at)) : ''}</span>
              <span>{describe(event)}</span>
            </li>
          ))}
        </ol>
      )}
    </Card>
  );
}

function describe(event: ServerEvent): string {
  switch (event.type) {
    case 'session':
      return `${words(String(event.kind))} call is ${words(String(event.state)).toLowerCase()}${event.test ? ' (test)' : ''}`;
    case 'sessionEnded':
      return `${words(String(event.kind))} call ended: ${words(String(event.reason))}`;
    case 'testCall':
      return `Test call ${String(event.status)} (${event.mode === 'ai' ? 'simulated caller' : 'browser'}, ${String(event.scenario)})`;
    default:
      return words(event.type);
  }
}
