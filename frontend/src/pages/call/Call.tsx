/** Connects the call screen to the current call, the microphone and the number keys. */
import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { useParams } from 'react-router-dom';
import { Button, ButtonLink } from '../../components/Button';
import { Notice } from '../../components/Notice';
import { Page, PageTitle } from '../../components/Page';
import { config } from '../../config';
import { recapText } from '../../domain/script';
import { useCountdown } from '../../hooks/useCountdown';
import { useMicrophone } from '../../hooks/useMicrophone';
import type { CallSession } from '../../services/calls';
import { LiveCall as VoiceCall } from '../../services/liveCall';
import { speaker } from '../../services';
import { useWorkspace } from '../../state/workspaceContext';
import styles from './Call.module.css';
import { CallView } from './CallView';

export function Call() {
  const { id } = useParams();
  const { call } = useWorkspace();

  if (!call || call.id !== id) {
    return (
      <Page title="This call is over">
        <Notice
          heading="h1"
          title="This call is over"
          actions={<ButtonLink to="/call/new">Start a test call</ButtonLink>}
        >
          Reloading the page or leaving it ends the call. If the witness noted a promise, it’s in your promises.
        </Notice>
      </Page>
    );
  }
  return <LiveCall key={call.id} session={call} />;
}

function LiveCall({ session }: { session: CallSession }) {
  const state = useSyncExternalStore(session.subscribe, session.getState);
  const { preferences, setPreferences } = useWorkspace();
  const [muted, setMuted] = useState(false);
  const live = state.phase === 'live';
  const speaking = preferences.mode === 'speak';
  const voiceCall = session instanceof VoiceCall ? session : null;

  const microphone = useMicrophone({
    enabled: live && session.scripted && speaking,
    deviceId: preferences.microphoneId,
    // Not while others talk, or the voices from the speakers would count as the user.
    muted: muted || state.busy,
    onSpoken: () => {
      if (session.scripted && state.next !== 'end') session.command(state.next);
    },
  });

  // Number keys work like a phone keypad: 1 introduces the witness, 9 asks it to leave.
  useEffect(() => {
    if (!live) return;
    function press(event: KeyboardEvent) {
      const typing = event.target instanceof HTMLElement && event.target.closest('input, select, textarea');
      if (typing || event.ctrlKey || event.metaKey || event.altKey || !/^\d$/.test(event.key)) return;
      const { busy, witness } = session.getState();
      if (busy) session.skip();
      else if (event.key === '1' && witness === 'waiting') session.command('introduce');
      else if (event.key === '9' && (witness === 'waiting' || witness === 'listening')) session.command('leave');
    }
    window.addEventListener('keydown', press);
    return () => window.removeEventListener('keydown', press);
  }, [session, live]);

  return (
    <>
      <PageTitle>{session.scenario.callTitle}</PageTitle>
      <CallView
        title={session.scenario.callTitle}
        company={session.scenario.company}
        scripted={session.scripted}
        state={state}
        microphone={(session.scripted && speaking) || voiceCall?.mode === 'you'
          ? { on: voiceCall ? state.online && !state.busy : microphone.status === 'on', muted }
          : null}
        sound={preferences.sound}
        followUps={preferences.followUps && config.callbacksEnabled}
        controls={{
          command: (command) => session.command(command),
          say: (text, to) => session.say(text, to),
          skip: () => session.skip(),
          hangUp: () => session.hangUp(),
          toggleMute: () => {
            voiceCall?.setMuted(!muted);
            setMuted(!muted);
          },
          toggleSound: () => {
            session.setSound(!preferences.sound);
            setPreferences({ sound: !preferences.sound });
          },
        }}
        ending={<Ending session={session} />}
      />
    </>
  );
}

function Ending({ session }: { session: CallSession }) {
  const { promises } = useWorkspace();
  const [recap, setRecap] = useState(false);
  const reading = useRef(false);
  const saved = promises.find((promise) => promise.id === session.id);
  const seconds = useCountdown(saved?.ringAt ?? null);
  const notes = session.getState().notes;
  const summary = notes ? recapText(session.scenario, notes, session.calledAt) : null;

  useEffect(() => () => {
    if (reading.current) speaker.stop();
  }, []);

  let title = 'Call ended';
  let text = 'The witness’s notes are in your promises. It won’t call you back.';
  if (!session.scripted && session.getState().notes) {
    text = 'Open My promises to see the saved notes and any scheduled follow-up.';
  } else if (!saved) {
    title = 'No promise on this call';
    text =
      session.getState().witness === 'left'
        ? 'The witness left and deleted its notes, so there’s nothing to follow up.'
        : 'The witness didn’t hear what they would do and by when, so there’s nothing to follow up.';
  } else if (seconds !== null) {
    text = `The witness will ring this tab in ${seconds} ${seconds === 1 ? 'second' : 'seconds'}.`;
  }

  return (
    <div className={styles.ending}>
      <div>
        <h2>{title}</h2>
        <p>{text}</p>
        {recap && <p aria-live="polite">{summary}</p>}
      </div>
      <div className={styles.actions}>
        {summary && <Button look="outline" aria-expanded={recap} onClick={() => {
          if (recap && reading.current) speaker.stop();
          setRecap(!recap);
        }}>Private recap</Button>}
        {recap && summary && speaker.available && (
          <Button look="text" onClick={() => {
            speaker.setEnabled(true);
            reading.current = true;
            void speaker.say(summary, 'witness');
          }}>Listen to recap</Button>
        )}
        {/* A real follow-up keeps its own time, so only a scripted one can be skipped to. */}
        {saved?.ringAt && session.scripted && (
          <ButtonLink to={`/followup/${saved.id}`}>Skip ahead to the follow-up</ButtonLink>
        )}
        {saved && <ButtonLink to={`/promises?show=${saved.id}`}>See saved promise</ButtonLink>}
        {!saved && !session.scripted && <ButtonLink to="/promises">See all promises</ButtonLink>}
        <ButtonLink look={saved ? 'outline' : 'primary'} to="/call/new">
          Call again
        </ButtonLink>
      </div>
    </div>
  );
}
