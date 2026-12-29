import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Button, ButtonLink } from '../components/Button';
import { ChoiceCard } from '../components/ChoiceCard';
import { Notice } from '../components/Notice';
import { Page } from '../components/Page';
import { SCENARIO_ICONS } from '../components/scenarioIcons';
import { PageHeader } from '../components/ui/PageHeader';
import { config } from '../config';
import { SCENARIO_LIST, SCENARIOS, TWISTS } from '../domain/scenarios';
import type { ScenarioId, Twist } from '../domain/types';
import { isLive } from '../services';
import { useWorkspace } from '../state/workspaceContext';
import { selectedStory, stories } from './landing/stories';
import styles from './Setup.module.css';

export function Setup() {
  const { preferences, setPreferences, promises, callsLeft, startCall } = useWorkspace();
  const navigate = useNavigate();
  const [query] = useSearchParams();
  const earlier = promises.find(({ id }) => id === query.get('about')) ?? null;
  const [scenarioId, setScenarioId] = useState<ScenarioId>(
    SCENARIO_LIST.find(({ id }) => id === query.get('scenario'))?.id ?? earlier?.scenarioId ?? selectedStory(query.get('story')).scenarioId,
  );
  const [twist, setTwist] = useState<Twist>('wrong-reference');
  const [simulatedCaller, setSimulatedCaller] = useState(false);
  const [allowFollowUp, setAllowFollowUp] = useState(false);
  const [startProblem, setStartProblem] = useState(false);

  const scenario = SCENARIOS[scenarioId];
  const previous = earlier?.scenarioId === scenarioId ? earlier : null;
  const scriptedOnly = isLive && scenarioId === 'appointment';
  const repeat = previous ? `Use the earlier reference ${previous.notes.reference}.` : '';
  const otherScenarios = SCENARIO_LIST.filter(({ id }) => !stories.some((story) => story.scenarioId === id));
  const returnQuery = new URLSearchParams(query);
  returnQuery.set('scenario', scenarioId);

  function start(sample: boolean) {
    const id = startCall({
      scenario, twist, previous, sample,
      allowFollowUp,
      ...(isLive && !sample ? { mode: simulatedCaller ? 'ai' : 'you' } : {}),
    });
    if (id) void navigate(`/call/${id}`);
    else setStartProblem(true);
  }

  return (
    <Page title="New call">
      <PageHeader title="Start a test call" description="Choose a fictional scenario. No real company is called." />
      <div className={styles.columns}>
        <div className={styles.choices}>
          <fieldset>
            <legend>Choose a scenario</legend>
            <div className={styles.grid}>
              {stories.map(({ id, scenarioId: key, label, caller }) => (
                <ChoiceCard
                  key={id}
                  look="small"
                  icon={SCENARIO_ICONS[key]}
                  name="scenario"
                  title={label}
                  checked={key === scenarioId}
                  onChoose={() => setScenarioId(key)}
                >
                  {caller}{isLive && key === 'appointment' ? ' · Scripted demo only' : ''}
                </ChoiceCard>
              ))}
            </div>
          </fieldset>

          {!isLive && (
            <fieldset>
              <legend>How will you reply?</legend>
              <div className={styles.inline}>
                <label><input type="radio" name="participation" checked={preferences.mode === 'tap'} onChange={() => setPreferences({ mode: 'tap' })} /> Tap replies</label>
                <label><input type="radio" name="participation" checked={preferences.mode === 'speak'} onChange={() => setPreferences({ mode: 'speak' })} /> Cue replies by speaking</label>
              </div>
              <p className={styles.hint}>In preview, the microphone detects when you speak, not what you say.</p>
            </fieldset>
          )}

          {!isLive && config.callbacksEnabled && (
            <label className={styles.consent}>
              <input type="checkbox" checked={allowFollowUp} onChange={(event) => setAllowFollowUp(event.target.checked)} />
              Allow a simulated follow-up in this browser
            </label>
          )}

          <details className={styles.advanced}>
            <summary>Advanced options</summary>
            <div>
              <label>
                Other scenarios
                <select
                  value={otherScenarios.some(({ id }) => id === scenarioId) ? scenarioId : ''}
                  onChange={(event) => {
                    const match = otherScenarios.find(({ id }) => id === event.target.value);
                    if (match) setScenarioId(match.id);
                  }}
                >
                  <option value="" disabled>Choose another scenario</option>
                  {otherScenarios.map(({ id, company }) => <option key={id} value={id}>{company}</option>)}
                </select>
              </label>
              <label>
                Representative behaviour
                <select value={twist} onChange={(event) => {
                  const match = TWISTS.find(({ id }) => id === event.target.value);
                  if (match) setTwist(match.id);
                }}>
                  {TWISTS.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
                </select>
              </label>
              {isLive && <label><input type="checkbox" checked={simulatedCaller} onChange={(event) => setSimulatedCaller(event.target.checked)} /> Let a simulated caller speak</label>}
              <Link to="/start" state={{ returnTo: `/call/new?${returnQuery}` }}>Sound and microphone settings</Link>
            </div>
          </details>
        </div>

        <section className={styles.lines} aria-labelledby="call-summary">
          <h2 id="call-summary">Your call</h2>
          <p className={styles.quiet}>
            {scriptedOnly ? 'The clinic is available as a scripted demo.' : isLive ? 'Voice test through Twilio.' : 'Scripted preview. Nobody is dialled.'}
          </p>
          <p className={styles.goal}><b>{scenario.company}:</b> {scenario.goal} {repeat}</p>
          {isLive && !scriptedOnly && !simulatedCaller && <p className={styles.hint}>This test uses your microphone. Give or decline callback permission when the witness asks.</p>}
          {isLive && !scriptedOnly && simulatedCaller && <p className={styles.hint}>A simulated caller speaks; you listen.</p>}
          {scriptedOnly ? (
            <ButtonLink look="witness" wide to="/?story=appointment#demo">Open the clinic demo</ButtonLink>
          ) : callsLeft > 0 ? (
            <Button look="witness" wide onClick={() => start(false)}>Start the call</Button>
          ) : (
            <Notice tone="problem" title="No test calls available" actions={
              isLive
                ? <ButtonLink to="/#demo">Open the guest demo</ButtonLink>
                : <Button look="dark" onClick={() => start(true)}>Open the sample call</Button>
            }>
              You can still try a scripted walkthrough.
            </Notice>
          )}
          {startProblem && <p role="alert">Couldn’t start a test call. Refresh and try again, or <Link to="/#demo">open the guest demo</Link>.</p>}
          {!config.callbacksEnabled && !scriptedOnly && <p className={styles.hint}>Follow-up calls are paused.</p>}
        </section>
      </div>
    </Page>
  );
}
