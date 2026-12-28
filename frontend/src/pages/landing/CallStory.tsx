/** One call drawn as three voice lines, from the promise to the result. */
import { useState } from 'react';
import { STATUS_WORDS } from '../../components/status';
import { StatusRing } from '../../components/StatusRing';
import { Wave } from '../../components/Wave';
import { EXAMPLES } from './examples';
import styles from './CallStory.module.css';

export function CallStory() {
  const [picked, setPicked] = useState(0);
  const story = EXAMPLES[picked]!;
  const seed = picked * 1.9 + 1;

  return (
    <section className={styles.band} aria-label="One call, from promise to result">
      <div className="wrap">
        <div className={styles.top}>
          <div className={styles.tabs}>
            {EXAMPLES.map((example, index) => (
              <button
                key={example.tab}
                type="button"
                aria-pressed={index === picked}
                onClick={() => setPicked(index)}
              >
                {example.tab}
              </button>
            ))}
          </div>
          <p>Example calls. The companies are made up.</p>
        </div>

        {/* Focusable, so the picture can be scrolled with a keyboard on narrow screens. */}
        <div className={styles.scroller} tabIndex={0} role="group" aria-label="The call as a timeline">
          <div className={styles.score}>
            <h2 className={styles.callDay}>{story.callDay}, the call</h2>
            <h2 className={styles.checkDay}>{story.checkDay}, the witness calls back</h2>

            <div className={styles.you}>
              <b>You</b>
              <span>Talking</span>
            </div>
            <div className={styles.them}>
              <b>{story.company}</b>
              <span>Making a promise</span>
            </div>
            <div className={styles.witness}>
              <b>AI witness</b>
              <span>Quiet until asked</span>
            </div>

            <div className={styles.callTrack} aria-hidden="true">
              <span className={styles.link} />
              <span className={styles.playhead} />
            </div>
            <div className={styles.checkTrack} aria-hidden="true">
              <span className={styles.playhead} />
            </div>

            <div className={styles.youWave}>
              <Wave color="var(--you)" bars={84} seed={seed} talking={[[0.02, 0.1], [0.24, 0.44], [0.81, 0.86]]} />
            </div>
            <div className={styles.themWave}>
              <Wave
                color="var(--company)"
                bars={84}
                seed={seed + 2}
                talking={[[0.11, 0.15], [0.45, 0.79]]}
                noted={[[0.5, 0.79]]}
              />
            </div>
            <div className={styles.witnessWave}>
              <Wave color="var(--witness)" bars={84} seed={seed + 4} talking={[[0.16, 0.23], [0.87, 0.98]]} />
            </div>

            <p className={styles.gap}>{story.gap}</p>

            <div className={styles.youLater}>
              <Wave color="var(--you)" bars={44} seed={seed + 1} talking={[[0.2, 0.28], [0.62, 0.92]]} />
            </div>
            <p className={styles.absent}>The company is not on this call.</p>
            <div className={styles.witnessLater}>
              <Wave color="var(--witness)" bars={44} seed={seed + 3} talking={[[0.02, 0.18], [0.3, 0.58]]} />
            </div>

            <div className={styles.said}>
              <p>“{story.quote}”</p>
              <div className={styles.note}>
                <b>{story.what}</b>
                <dl>
                  <dt>Due</dt>
                  <dd>{story.due}</dd>
                  <dt>Reference</dt>
                  <dd className="mono">{story.reference}</dd>
                  <dt>You need to</dt>
                  <dd>{story.need}</dd>
                </dl>
              </div>
            </div>

            <div className={styles.result}>
              <p className={styles.question}>“{story.question}”</p>
              <p>“{story.answer}”</p>
              <span className={styles.badge}>
                <StatusRing status={story.outcome} size={16} />
                {STATUS_WORDS[story.outcome]}
              </span>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
