import { useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { Button, ButtonLink } from '../components/Button';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { Notice } from '../components/Notice';
import { Page } from '../components/Page';
import { PageHeader } from '../components/ui/PageHeader';
import { Toast } from '../components/ui/Toast';
import { useToast } from '../components/ui/useToast';
import { useMicrophone, type Microphone } from '../hooks/useMicrophone';
import { isPreview, speaker } from '../services';
import { useWorkspace } from '../state/workspaceContext';
import styles from './Start.module.css';

export function Start() {
  const { preferences, setPreferences, promises, clearPromises, followUps } = useWorkspace();
  const [checking, setChecking] = useState(false);
  const [confirming, setConfirming] = useState<'calls' | 'data' | null>(null);
  const [saving, setSaving] = useState(false);
  const [toast, showToast, clearToast] = useToast();
  const { state } = useLocation();
  const returnTo = (state as { returnTo?: string } | null)?.returnTo;
  const microphone = useMicrophone({ enabled: checking, deviceId: preferences.microphoneId });

  async function apply(action: 'calls' | 'data') {
    setSaving(true);
    try {
      if (action === 'calls') await followUps.stopAll();
      else await clearPromises();
      showToast({ tone: 'success', text: action === 'calls' ? 'Follow-up calls stopped.' : 'Test data deleted.' });
    } catch {
      showToast({ tone: 'problem', text: 'Couldn’t save that change. Try again.' });
    } finally {
      setSaving(false);
    }
  }

  return (
    <Page title="Settings">
      <PageHeader title="Sound and follow-ups" actions={returnTo && <ButtonLink look="outline" to={returnTo}>Back to call setup</ButtonLink>} />
      <div className={styles.settings}>
        <section>
          <h2>Sound and microphone</h2>
          <p>{isPreview ? 'Preview uses the microphone only to detect speech, not to recognise words.' : 'Test your microphone here before joining a voice call.'}</p>
          <label className={styles.actions}><input type="checkbox" checked={preferences.sound} onChange={(event) => setPreferences({ sound: event.target.checked })} /> Play call audio</label>
          <SpeakerCheck />
          <Button look="outline" onClick={() => setChecking(!checking)}>{checking ? 'Stop microphone check' : 'Check microphone'}</Button>
          {checking && (
            <MicrophoneCheck
              microphone={microphone}
              deviceId={preferences.microphoneId}
              onPick={(microphoneId) => setPreferences({ microphoneId })}
              onTapInstead={() => { setChecking(false); setPreferences({ mode: 'tap' }); }}
            />
          )}
        </section>
        <section>
          <h2>Follow-ups</h2>
          <p>Stop future follow-up calls without deleting your notes.</p>
          <Button look="outline" disabled={saving} onClick={() => setConfirming('calls')}>Stop follow-up calls</Button>
        </section>
        {promises.length > 0 && (
          <section>
            <h2>Test data</h2>
            <p>Delete your saved promises and cancel their follow-ups.</p>
            <Button look="danger" disabled={saving} onClick={() => setConfirming('data')}>Delete test data</Button>
          </section>
        )}
      </div>
      {confirming && <ConfirmDialog
        title={confirming === 'calls' ? 'Stop all follow-up calls?' : 'Delete all your test data?'}
        confirm={confirming === 'calls' ? 'Stop follow-ups' : 'Delete everything'}
        cancel="Go back"
        onClose={() => setConfirming(null)}
        onConfirm={() => void apply(confirming)}
      >
        {confirming === 'calls' ? 'Your notes will stay in My promises.' : 'This removes every promise and cancels its follow-up. You can’t undo it.'}
      </ConfirmDialog>}
      <Toast message={toast} onClose={clearToast} />
    </Page>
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
        <MicLevel readLevel={readLevel} />
      </div>
    </div>
  );
}

function MicLevel({ readLevel }: { readLevel: Microphone['readLevel'] }) {
  const meter = useRef<HTMLMeterElement>(null);
  useEffect(() => {
    const timer = window.setInterval(() => {
      if (meter.current) meter.current.value = Math.min(1, readLevel() * 7);
    }, 100);
    return () => window.clearInterval(timer);
  }, [readLevel]);
  return <meter aria-label="Microphone level" ref={meter} value={0} />;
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
