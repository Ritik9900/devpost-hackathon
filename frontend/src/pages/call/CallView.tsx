/** The live call screen. It only draws what it is given, so the guide can show it too. */
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Button } from '../../components/Button';
import { Notice } from '../../components/Notice';
import { LiveWave, Wave } from '../../components/Wave';
import { config } from '../../config';
import { checkTime, formatDay, formatDue, formatTime } from '../../domain/dates';
import type { CaptionLine, Notes, Party } from '../../domain/types';
import type { CallCommand, CallState } from '../../services/calls';
import styles from './CallView.module.css';

export interface CallControls {
  command: (command: CallCommand) => void;
  say: (text: string, to: 'company' | 'witness') => void;
  skip: () => void;
  hangUp: () => void;
  toggleMute: () => void;
  toggleSound: () => void;
}

interface CallViewProps {
  title: string;
  company: string;
  scripted: boolean;
  state: CallState;
  controls: CallControls;
  /** null when the user taps replies instead of speaking. */
  microphone: { on: boolean; muted: boolean; readLevel: () => number } | null;
  sound: boolean;
  followUps: boolean;
  /** Shown in place of the buttons once the call is over. */
  ending?: ReactNode;
  /** True when it is a picture inside another page, which already has a main heading. */
  embedded?: boolean;
}

const LINE_NAMES: Record<Party, string> = { you: 'You', company: 'Company', witness: 'Witness' };

export function CallView(props: CallViewProps) {
  const { title, scripted, state, embedded = false, ending } = props;
  const Heading = embedded ? 'h3' : 'h1';
  const Main = embedded ? 'div' : 'main';
  const [warningSeen, setWarningSeen] = useState(false);
  const live = state.phase === 'live';

  return (
    <div className={styles.screen}>
      <header className={styles.stage}>
        <div className={styles.inner}>
          <div className={styles.titleRow}>
            <Heading>{title}</Heading>
            <span>
              {scripted
                ? 'Scripted preview. Nobody is dialled.'
                : 'Simulated call. No real company is on the line.'}
            </span>
          </div>
          <Lanes {...props} />
        </div>
      </header>

      <Main id={embedded ? undefined : 'main'} className={`${styles.inner} ${styles.middle}`}>
        {live && !state.online && (
          <Notice
            urgent
            tone="problem"
            title="The line dropped"
            actions={
              <Button look="darkOutline" onClick={props.controls.hangUp}>
                End the call
              </Button>
            }
          >
            We’re reconnecting you. The witness’s notes are saved, and nothing is noted while you’re away.
          </Notice>
        )}
        {live && state.nearlyOver && !warningSeen && (
          <Notice
            urgent
            tone="witness"
            title={`${config.warnBeforeEndMinutes === 2 ? 'Two' : config.warnBeforeEndMinutes} minutes left`}
            actions={
              <Button look="darkOutline" onClick={() => setWarningSeen(true)}>
                Okay
              </Button>
            }
          >
            Calls end after {config.maxCallMinutes} minutes. The witness will save its notes and say goodbye before then.
          </Notice>
        )}
        <div className={styles.columns}>
          <Captions lines={state.lines} live={live} />
          <NotesCard {...props} />
        </div>
      </Main>

      <div className={styles.bar}>
        <div className={styles.inner}>{live ? <Commands {...props} /> : ending}</div>
      </div>
    </div>
  );
}

function Lanes({ company, state, microphone }: CallViewProps) {
  const { speaking, witness, phase } = state;
  const live = phase === 'live';
  const away = witness === 'off' || witness === 'left';

  const witnessText = {
    off: 'Not on the call',
    waiting: 'Waiting to be introduced',
    listening: 'Listening quietly',
    left: 'Left the call',
  }[witness];

  let youText = 'Tapping replies';
  if (microphone) {
    youText = microphone.muted ? 'Muted' : microphone.on ? 'Microphone on' : 'Microphone off';
  }

  const lanes = [
    {
      party: 'you' as const,
      name: 'You',
      role: 'From',
      number: config.numbers.from,
      color: 'var(--you)',
      text: youText,
      faded: microphone?.muted ?? false,
    },
    {
      party: 'company' as const,
      name: company,
      role: 'To',
      number: config.numbers.to,
      color: 'var(--company)',
      text: 'On the call',
      faded: false,
    },
    {
      party: 'witness' as const,
      name: 'AI witness',
      role: 'Witness',
      number: config.numbers.witness,
      color: 'var(--witness)',
      text: witnessText,
      faded: away,
    },
  ];

  return lanes.map(({ party, name, role, number, color, text, faded }, index) => {
    const talking = live && speaking === party;
    const useMicrophone = party === 'you' && live && !talking && microphone?.on && !microphone.muted;
    return (
      <div key={party} className={styles.lane} data-party={party} data-away={party === 'witness' && away}>
        <div className={styles.who}>
          <b>{name}</b>
          <span>
            {role} <span className={styles.number}>{number}</span>
          </span>
        </div>
        <div className={styles.wave}>
          {useMicrophone ? (
            <LiveWave color={color} readLevel={microphone.readLevel} bars={90} height={52} />
          ) : (
            <Wave
              color={color}
              bars={90}
              height={52}
              seed={1 + index * 3}
              talking={talking ? [[0, 1]] : []}
              moving
              faded={faded}
            />
          )}
        </div>
        <div className={styles.state} data-talking={talking}>
          {live ? (talking ? 'Speaking' : text) : 'Call ended'}
        </div>
      </div>
    );
  });
}

function Captions({ lines, live }: { lines: CaptionLine[]; live: boolean }) {
  const log = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [lines]);

  return (
    <section className={styles.captions} aria-label="Captions">
      <div className={styles.captionsTop}>
        <h2>Captions</h2>
        <span>Gone when the call ends</span>
      </div>
      <div ref={log} className={styles.log} role="log" aria-label="What was just said" tabIndex={0}>
        {lines.map((line) => (
          <p key={line.id} className={styles.caption} data-who={line.who ?? 'event'}>
            <b>{line.who && LINE_NAMES[line.who]}</b>
            <span>
              <Highlighted text={line.text} part={line.highlight} />
            </span>
          </p>
        ))}
        {!live && <p className={styles.gone}>The call is over, so its captions are gone.</p>}
      </div>
    </section>
  );
}

function Highlighted({ text, part }: { text: string; part: string | undefined }) {
  const at = part ? text.indexOf(part) : -1;
  if (!part || at < 0) return text;
  return (
    <>
      {text.slice(0, at)}
      <mark>{part}</mark>
      {text.slice(at + part.length)}
    </>
  );
}

function NotesCard({ state, followUps }: CallViewProps) {
  const { notes, witness, phase } = state;
  const empty = {
    off: phase === 'live' ? 'Nothing yet. The witness isn’t on the call.' : 'Nothing. The witness wasn’t on the call.',
    waiting: 'Nothing yet. It starts after it has introduced itself.',
    listening: 'Listening. No promises so far.',
    left: 'The notes from this call are deleted.',
  }[witness];

  return (
    <section className={styles.notes} data-empty={!notes} aria-label="What the witness noted" aria-live="polite">
      <h2>What the witness noted</h2>
      {notes ? <NoteDetails notes={notes} followUps={followUps} /> : <p className={styles.emptyNote}>{empty}</p>}
    </section>
  );
}

function NoteDetails({ notes, followUps }: { notes: Notes; followUps: boolean }) {
  return (
    <>
      <b className={styles.what}>{notes.what}</b>
      <dl className={styles.facts}>
        <div>
          <dt>Due by</dt>
          <dd>{formatDue(notes.due)}</dd>
        </div>
        <div>
          <dt>You need to</dt>
          <dd>{notes.need}</dd>
        </div>
        <div className={styles.reference}>
          <dt>Reference</dt>
          <dd>
            {notes.previousReference && (
              <del>
                <span className="srOnly">Was </span>
                {notes.previousReference}
              </del>
            )}
            {notes.reference}
          </dd>
        </div>
      </dl>
      {notes.hedged && <p className={styles.doubt}>They said “should”, not “will”.</p>}
      <p className={styles.check}>
        <CheckText notes={notes} followUps={followUps} />
      </p>
    </>
  );
}

function CheckText({ notes, followUps }: { notes: Notes; followUps: boolean }) {
  if (!followUps) return 'Follow-up calls are off, so the witness won’t ring you.';
  if (!notes.due) return 'It needs a date before it can check. Ask what it got.';
  const at = checkTime(notes.due);
  return (
    <>
      <b>
        Will check on {formatDay(at)} at {formatTime(at)}.
      </b>{' '}
      In this test, that’s one minute after you hang up.
    </>
  );
}

function Commands({ state, controls, microphone, sound }: CallViewProps) {
  const { busy, next, witness, notes } = state;
  const listening = witness === 'listening';

  const tip = {
    add: 'the company agreed, so add the witness.',
    introduce: 'ask it to introduce itself. It notes nothing before that.',
    recap: 'ask what it got, or see what happens when someone objects.',
    end: witness === 'left' ? 'end the call. Nothing was kept.' : 'if the notes are right, end the call.',
  }[next];

  const buttons: { command: CallCommand; label: string; ready: boolean }[] = [
    { command: 'add', label: 'Add the witness', ready: witness === 'off' },
    { command: 'introduce', label: '“Introduce yourself”', ready: witness === 'waiting' },
    { command: 'recap', label: '“What did you get?”', ready: listening },
    { command: 'object', label: 'Have the company object', ready: listening && notes !== null },
  ];

  return (
    <div className={styles.controls}>
      <div className={styles.commands}>
        <p className={styles.tip} aria-live="polite">
          {busy ? (
            <>
              Listening to the call…{' '}
              <Button look="text" className={styles.skip} onClick={controls.skip}>
                Skip ahead
              </Button>
            </>
          ) : (
            <>
              <b>Next:</b> {tip}
              {microphone?.on && !microphone.muted && next !== 'end' && ' Say it out loud, or select it.'}
            </>
          )}
        </p>
        <div className={styles.buttons}>
          {buttons.map(({ command, label, ready }) => (
            <Button
              key={command}
              look={command === next ? 'primary' : 'outline'}
              disabled={busy || !ready}
              onClick={() => controls.command(command)}
            >
              {label}
            </Button>
          ))}
        </div>
        <SayBox busy={busy} witnessHere={listening || witness === 'waiting'} onSay={controls.say} />
      </div>
      <div className={styles.buttons}>
        {microphone && (
          <Button look="darkOutline" aria-pressed={microphone.muted} onClick={controls.toggleMute}>
            {microphone.muted ? 'Unmute' : 'Mute'}
          </Button>
        )}
        <Button look="darkOutline" aria-pressed={!sound} onClick={controls.toggleSound}>
          {sound ? 'Sound off' : 'Sound on'}
        </Button>
        <Button look="danger" onClick={controls.hangUp}>
          End call
        </Button>
      </div>
    </div>
  );
}

interface SayBoxProps {
  busy: boolean;
  witnessHere: boolean;
  onSay: CallControls['say'];
}

/** Lets someone go off script, which is the quickest way to test that the witness stays quiet. */
function SayBox({ busy, witnessHere, onSay }: SayBoxProps) {
  const [text, setText] = useState('');
  const ready = !busy && text.trim() !== '';

  function send(to: 'company' | 'witness') {
    if (!ready) return;
    onSay(text, to);
    setText('');
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    send('company');
  }

  return (
    <form className={styles.say} onSubmit={submit}>
      <input
        type="text"
        value={text}
        maxLength={200}
        autoComplete="off"
        aria-label="Say something else"
        placeholder="Say something else"
        onChange={(event) => setText(event.target.value)}
      />
      <Button type="submit" look="outline" disabled={!ready}>
        To the company
      </Button>
      <Button look="outline" disabled={!ready || !witnessHere} onClick={() => send('witness')}>
        To the witness
      </Button>
    </form>
  );
}
