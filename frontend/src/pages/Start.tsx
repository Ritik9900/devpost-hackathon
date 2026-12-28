/** Three quick steps before a first call: how to talk, sound, and permission to ring back. */
import { useEffect, useRef, useState } from 'react';
import { Button, ButtonLink } from '../components/Button';
import { ChoiceCard } from '../components/ChoiceCard';
import { Notice } from '../components/Notice';
import { PageTitle } from '../components/Page';
import { SplitLayout } from '../components/SplitLayout';
import { LiveWave, Wave } from '../components/Wave';
import { config } from '../config';
import { useMicrophone, type Microphone } from '../hooks/useMicrophone';
import { isPreview, speaker } from '../services';
import { useWorkspace } from '../state/workspaceContext';
import styles from './Start.module.css';

type Step = 1 | 2 | 3;

export function Start() {
  const { preferences, setPreferences } = useWorkspace();
  const [step, setStep] = useState<Step>(1);
  const heading = useRef<HTMLHeadingElement>(null);
  const arrived = useRef(false);

  const speaking = preferences.mode === 'speak';
  const microphone = useMicrophone({ enabled: step === 2 && speaking, deviceId: preferences.microphoneId });
  const heard = step === 2 && microphone.status === 'on';

  // Move focus to the new heading, so the change is announced. Not on the first visit.
  useEffect(() => {
    if (arrived.current) heading.current?.focus();
    arrived.current = true;
  }, [step]);

  const title = {
    1: 'How do you want to talk?',
    2: 'Check your sound',
    3: 'May the witness call you back?',
  }[step];

  return (
    <SplitLayout
      corner={`Step ${step} of 3`}
      asideLabel="Who will be on the call"
      aside={
        <>
          <h2 className={styles.asideTitle}>Who will be on the call</h2>
          <Line name="You" number={config.numbers.from} note={youNote(speaking, heard)}>
            {heard ? (
              <LiveWave color="var(--you)" readLevel={microphone.readLevel} bars={48} />
            ) : (
              <Wave color="var(--you)" bars={48} />
            )}
          </Line>
          <Line name="The company" number={config.numbers.to} note="A second voice plays the representative">
            <Wave color="var(--company)" bars={48} />
          </Line>
          <Line name="AI witness" number={config.numbers.witness} note={witnessNote(step, preferences.followUps)} witness>
            <Wave color="var(--witness)" bars={48} />
          </Line>
        </>
      }
    >
      <PageTitle>Get ready for a test call</PageTitle>
      <h1 ref={heading} tabIndex={-1}>
        {title}
      </h1>

      {step === 1 && (
        <>
          <p className={styles.intro}>
            You are the customer on this call. Both ways run the same test, and you can switch at any time.
          </p>
          <div className={styles.choices}>
            <ChoiceCard
              name="mode"
              title="Speak out loud"
              checked={speaking}
              onChoose={() => setPreferences({ mode: 'speak' })}
            >
              Uses your microphone. Headphones help stop echo.
            </ChoiceCard>
            <ChoiceCard
              name="mode"
              title="Tap your replies"
              checked={!speaking}
              onChoose={() => setPreferences({ mode: 'tap' })}
            >
              No microphone. Good for a shared office or a quick look.
            </ChoiceCard>
          </div>
        </>
      )}

      {step === 2 && (
        <>
          <p className={styles.intro}>
            {speaking
              ? 'Your browser will ask to use the microphone. Choose Allow, then say a few words.'
              : 'You chose to tap your replies, so you only need to hear the other voices.'}
          </p>
          {speaking && (
            <MicrophoneCheck
              microphone={microphone}
              deviceId={preferences.microphoneId}
              onPick={(microphoneId) => setPreferences({ microphoneId })}
              onTapInstead={() => setPreferences({ mode: 'tap' })}
            />
          )}
          <SpeakerCheck />
        </>
      )}

      {step === 3 && (
        <>
          <p className={styles.intro}>
            The follow-up is half of the idea. In this test it rings in this browser tab one minute after your call. It
            never dials your phone.
          </p>
          <div className={styles.choices}>
            <ChoiceCard
              name="follow-ups"
              title="Yes, ring me here"
              checked={preferences.followUps}
              onChoose={() => setPreferences({ followUps: true })}
            >
              Say “stop calling me” at any time to cancel.
            </ChoiceCard>
            <ChoiceCard
              name="follow-ups"
              title="No follow-up call"
              checked={!preferences.followUps}
              onChoose={() => setPreferences({ followUps: false })}
            >
              You can still read the notes when the call ends.
            </ChoiceCard>
          </div>
          <p className={styles.small}>
            {isPreview
              ? 'In this preview the app notices when you speak, not what you say. No audio leaves your browser.'
              : 'Your speech becomes text during the call and is dropped when it ends.'}{' '}
            Please don’t share real personal details.
          </p>
        </>
      )}

      <div className={styles.actions}>
        {step === 3 ? (
          <ButtonLink to="/call/new">Choose a call</ButtonLink>
        ) : (
          <Button onClick={() => setStep((step + 1) as Step)}>Continue</Button>
        )}
        {step > 1 && (
          <Button look="text" onClick={() => setStep((step - 1) as Step)}>
            Back
          </Button>
        )}
      </div>
    </SplitLayout>
  );
}

function youNote(speaking: boolean, heard: boolean): string {
  if (heard) return 'Your microphone is on';
  return speaking ? 'Speaking through this browser' : 'Tapping replies in this browser';
}

function witnessNote(step: Step, followUps: boolean): string {
  if (step < 3) return 'Quiet until someone asks';
  return followUps ? 'Will ring this tab one minute after the call' : 'Will not call you back';
}

interface LineProps {
  name: string;
  number: string;
  note: string;
  witness?: boolean;
  children: React.ReactNode;
}

function Line({ name, number, note, witness = false, children }: LineProps) {
  return (
    <div className={styles.line}>
      <div className={styles.lineTop}>
        <b className={witness ? styles.witness : undefined}>{name}</b>
        <span className="mono">{number}</span>
      </div>
      {children}
      <span className={styles.lineNote}>{note}</span>
    </div>
  );
}

interface MicrophoneCheckProps {
  microphone: Microphone;
  deviceId: string;
  onPick: (deviceId: string) => void;
  onTapInstead: () => void;
}

function MicrophoneCheck({ microphone, deviceId, onPick, onTapInstead }: MicrophoneCheckProps) {
  const { status, devices, readLevel, retry } = microphone;

  if (status === 'blocked' || status === 'missing') {
    return (
      <Notice
        urgent
        tone="problem"
        title={status === 'blocked' ? 'Your microphone is blocked' : 'No microphone found'}
        actions={
          <>
            <Button look="dark" onClick={retry}>
              Try again
            </Button>
            <Button look="darkOutline" onClick={onTapInstead}>
              Tap my replies
            </Button>
          </>
        }
      >
        {status === 'blocked'
          ? 'Allow it from the address bar, then try again. Or tap your replies and carry on without it.'
          : 'Plug one in, then try again. Or tap your replies and carry on without it.'}
      </Notice>
    );
  }

  return (
    <div className={styles.check}>
      <div className={styles.device}>
        <label htmlFor="microphone">Microphone</label>
        <select
          id="microphone"
          value={deviceId}
          disabled={status !== 'on'}
          onChange={(event) => onPick(event.target.value)}
        >
          <option value="">{status === 'on' ? 'Default microphone' : 'Waiting for permission…'}</option>
          {devices
            .filter((device) => device.deviceId && device.deviceId !== 'default')
            .map((device) => (
              <option key={device.deviceId} value={device.deviceId}>
                {device.label || 'Unnamed microphone'}
              </option>
            ))}
        </select>
      </div>
      <div className={styles.meter}>
        <b>Say hello</b>
        <LiveWave color="var(--blue)" readLevel={readLevel} bars={22} height={48} />
      </div>
    </div>
  );
}

function SpeakerCheck() {
  const [silent, setSilent] = useState(false);
  return (
    <div className={`${styles.check} ${styles.speakers}`}>
      <div>
        <b>Speakers</b>
        <span className={styles.detail}>
          {silent
            ? 'This browser has no English voice installed, so you’ll read captions instead.'
            : 'You should hear the witness say “I’m ready.”'}
        </span>
      </div>
      <Button
        look="outline"
        onClick={() => {
          setSilent(!speaker.available);
          speaker.setEnabled(true);
          void speaker.say('I’m ready.', 'witness');
        }}
      >
        Play a sample
      </Button>
    </div>
  );
}
