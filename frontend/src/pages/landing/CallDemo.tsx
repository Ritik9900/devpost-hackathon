import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Button, ButtonLink } from '../../components/Button';
import { STATUS_WORDS } from '../../components/status';
import { StatusRing } from '../../components/StatusRing';
import { Tabs } from '../../components/ui/Tabs';
import { spokenDigits } from '../../domain/dates';
import { ANNOUNCEMENT, GOODBYE } from '../../domain/script';
import type { Party } from '../../domain/types';
import { isLive, speaker } from '../../services';
import { useAuth } from '../../state/authContext';
import { selectedStory, stories, type Story } from './stories';
import styles from './CallDemo.module.css';

type Scene = 'ready' | 'permission' | 'promise' | 'ended' | 'recap' | 'left' | 'check' | 'partial' | 'kept'
  | 'review' | 'offer' | 'join' | 'booked' | 'declined';

interface Moment {
  lines: [who: Party | null, text: string][];
  choices: [label: string, next: Scene][];
}

function script(story: Story): Record<Scene, Moment> {
  const { caller, reference, answers, callback } = story;
  const company = story.representative.toLowerCase();
  const clinic = story.scenarioId === 'appointment';
  const firstRef = story.correctReference ? reference.wrong : reference.right;
  const correction: Moment['lines'] = story.correctReference ? [
    ['company', `Sorry, that should be ${reference.right}.`],
  ] : [];
  return {
    ready: {
      lines: [[null, `Choose ${caller}’s replies in this simulated call.`]],
      choices: [['Start the call', 'permission']],
    },
    permission: {
      lines: [
        ['you', `${story.question} Can I add an AI to note what’s promised?`],
        ['company', 'Of course. Go ahead.'],
      ],
      choices: [['Add the witness', 'promise']],
    },
    promise: {
      lines: [
        ['witness', ANNOUNCEMENT],
        ['company', `${story.promise} Your reference is ${firstRef}.`],
        ...correction,
      ],
      choices: [['End the call', 'ended'], [`Have the ${company} object`, 'left']],
    },
    ended: {
      lines: [[null, 'The call ended. Review the commitments privately.']],
      choices: [['Show private recap', 'recap']],
    },
    left: {
      lines: [
        ['company', 'Actually, I’d rather not have an AI on this call.'],
        ['witness', GOODBYE],
        [null, `${caller} and the ${company} stay on the line.`],
      ],
      choices: [['Start again', 'ready']],
    },
    recap: {
      lines: [
        ['witness', `I heard ${story.recap} Reference ${reference.right}.`],
      ],
      choices: [[clinic ? 'Check the clinic’s text' : `Simulate ${callback.day}’s follow-up`, 'check']],
    },
    check: {
      lines: [
        [null, clinic
          ? 'Tuesday, 1 pm. Maya opens the text from the clinic.'
          : `${callback.context ?? `It’s ${callback.time}.`} ${caller} opts into the simulated callback, answers and says it’s a good time to talk.`],
        ['witness', story.check],
      ],
      choices: [[answers.partial.label, 'partial'], [answers.kept.label, 'kept']],
    },
    partial: {
      lines: [
        ['you', answers.partial.said],
        ['witness', answers.partial.reply],
        ['witness', `On ${story.day}, I heard ${story.recap} Reference ${reference.right}.`],
      ],
      choices: clinic ? [['Review clinic follow-up', 'review'], ['Try the other answer', 'kept']] : [['Try the other answer', 'kept']],
    },
    kept: {
      lines: [['you', answers.kept.said], ['witness', answers.kept.reply]],
      choices: [['Try the other answer', 'partial']],
    },
    review: {
      lines: [[null, `Simulated follow-up: ask the clinic about Thursday morning using reference ${reference.right}. The witness won’t book or share any medical information.`]],
      choices: [['Authorize availability check', 'offer'], ['Not now', 'declined']],
    },
    offer: {
      lines: [
        ['witness', 'I’m an AI assistant calling with Maya’s permission to check availability for Thursday morning.'],
        ['company', 'Thursday at 11:30 am is open. Can Maya join to confirm?'],
        [null, 'The slot is available but not booked.'],
      ],
      choices: [['Join the call as Maya', 'join'], ['Decline the slot', 'declined']],
    },
    join: {
      lines: [
        [null, 'Maya joins the simulated call.'],
        ['company', 'Maya, would you like the Thursday 11:30 am appointment?'],
      ],
      choices: [['Confirm as Maya', 'booked'], ['Decline the slot', 'declined']],
    },
    booked: {
      lines: [
        ['you', 'Yes, please book Thursday at 11:30 am.'],
        ['company', `That’s booked. Your reference is ${reference.right}.`],
      ],
      choices: [],
    },
    declined: {
      lines: [[null, 'No appointment was booked.']],
      choices: [['Review clinic follow-up', 'review']],
    },
  };
}

export function CallDemo() {
  const [query] = useSearchParams();
  const navigate = useNavigate();
  const selected = selectedStory(query.get('story'));

  function select(id: string) {
    if (selected.id === id) return;
    const next = new URLSearchParams(query);
    next.set('story', id);
    void navigate({ search: next.toString(), hash: '#demo' }, { replace: true });
  }

  return (
    <section className={styles.demo} aria-label="Interactive demo">
      <div className="wrap">
        <div id="demo" className={styles.selector}>
          <Tabs label="Choose a story" items={stories} selected={selected.id} onSelect={select} idPrefix="story" />
        </div>
        {stories.map((story) => (
          <div
            key={story.id}
            role="tabpanel"
            id={`story-panel-${story.id}`}
            aria-labelledby={`story-tab-${story.id}`}
            hidden={selected !== story}
          >
            {selected === story && <Walkthrough story={story} />}
          </div>
        ))}
      </div>
    </section>
  );
}

function Walkthrough({ story }: { story: Story }) {
  const { user } = useAuth();
  const [scene, setScene] = useState<Scene>('ready');
  const [aloud, setAloud] = useState(false);
  const progress = useRef<HTMLOListElement>(null);
  const moments = useMemo(() => script(story), [story]);
  const { lines, choices } = moments[scene];
  const result = scene === 'partial' || scene === 'kept' ? scene : null;
  const clinicFollowUp = scene === 'review' || scene === 'offer' || scene === 'join' || scene === 'booked' || scene === 'declined';
  const followUp = scene === 'check' || result !== null || clinicFollowUp;
  const noted = scene === 'promise' || scene === 'recap' || followUp;
  const names = { you: story.caller, company: story.representative, witness: 'Witness' };
  const timeline = [
    [story.day, 'The call'],
    ...story.beforeCheck,
    [`${story.callback.day}, ${story.callback.time}`, 'Follow-up'],
    ...(story.afterCheck ?? []),
  ];
  const current = followUp ? story.beforeCheck.length + 1 : 0;
  const simulator = `/call/new?story=${isLive && story.scenarioId === 'appointment' ? 'wedding' : story.id}`;

  function show(next: Scene) {
    setScene(next);
    if (window.matchMedia?.('(width < 48rem)').matches) {
      progress.current?.scrollIntoView({ behavior: 'instant' });
    }
  }

  useEffect(() => {
    if (!aloud) return;
    let stopped = false;
    async function read() {
      for (const [who, words] of lines) {
        if (stopped) return;
        if (who === 'company' || who === 'witness') {
          const spoken = words.replace(/\d{4}/g, (digits) => spokenDigits(digits));
          await speaker.say(spoken, who);
        }
      }
    }
    void read();
    return () => {
      stopped = true;
      speaker.stop();
    };
  }, [lines, aloud]);

  return (
    <>
      <h2>{story.title}</h2>
      <p className={styles.intro}>{story.intro}</p>
      <ol ref={progress} className={styles.timeline} aria-label={`${story.caller}’s timeline`}>
        {timeline.map(([when, what], index) => (
          <li key={what} aria-current={index === current ? 'step' : undefined}>
            <b>{when}</b> {what}
          </li>
        ))}
      </ol>
      <div className={styles.panel}>
        <div className={styles.call}>
          <div className={styles.lines} aria-live="polite" aria-atomic="true">
            {lines.map(([who, words]) => (
              <p key={words}>{who && <b>{names[who]}</b>} {words}</p>
            ))}
          </div>
          <div className={styles.actions}>
            {choices.map(([label, next], index) => (
              <Button key={index} look={index === 0 ? 'primary' : 'text'} onClick={() => show(next)}>
                {label}
              </Button>
            ))}
            {scene !== 'ready' && scene !== 'left' && (
              <Button look="text" onClick={() => show('ready')}>Restart</Button>
            )}
            {(result || scene === 'booked') && (
              <ButtonLink
                look="outline"
                size="small"
                to={user ? simulator : '/signup'}
                state={user ? undefined : { from: simulator }}
              >
                {isLive ? 'Try a voice call' : 'Try the full simulator'}
              </ButtonLink>
            )}
            {result && <Link to={`/?story=${story.id}#demo`}>Try another story</Link>}
            {speaker.available && (
              <label>
                <input
                  type="checkbox"
                  checked={aloud}
                  onChange={(event) => {
                    if (event.target.checked) speaker.setEnabled(true);
                    setAloud(event.target.checked);
                  }}
                />
                Read replies aloud
              </label>
            )}
          </div>
        </div>
        <aside className={styles.notes} aria-label="Witness notes" aria-live="polite">
          <h3>Witness notes</h3>
          {scene === 'ready' && <p>Not on the call yet.</p>}
          {scene === 'permission' && <p>The witness hasn’t joined. Nothing noted yet.</p>}
          {scene === 'ended' && <p>Open the recap to see what the witness heard.</p>}
          {scene === 'left' && <p>The witness left and deleted its notes.</p>}
          {noted && (
            <>
              <p>{clinicFollowUp && <b>Original promise: </b>}{story.note}</p>
              {story.requirement && !clinicFollowUp && !(story.scenarioId === 'appointment' && scene === 'partial') && <p>{story.requirement}</p>}
              <p>
                Reference:{' '}
                {story.correctReference
                  ? <><del>{story.reference.wrong}</del> <b>{story.reference.right}</b></>
                  : story.reference.right}
              </p>
              {result && <strong><StatusRing status={result} /> {story.resultLabel}: {STATUS_WORDS[result]}</strong>}
              {scene === 'booked' && <strong>Booked by Maya · Thursday, 11:30 am</strong>}
              {(scene === 'offer' || scene === 'join') && <strong>Offered · Thursday, 11:30 am · Not booked</strong>}
              {scene === 'declined' && <strong>No appointment booked</strong>}
            </>
          )}
        </aside>
      </div>
    </>
  );
}
