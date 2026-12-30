import type { RingStatus } from '../../components/status';
import { StatusRing } from '../../components/StatusRing';
import styles from './ResultCard.module.css';

export type ResultCardState = 'hidden' | 'unchecked' | 'kept' | 'partial' | 'broken' | 'again' | 'off';

const CARDS: Record<ResultCardState, { ring: RingStatus; title: string; text: string }> = {
  hidden: { ring: 'neutral', title: 'Details hidden', text: 'They appear once you confirm it’s you.' },
  unchecked: { ring: 'neutral', title: 'Not checked yet', text: 'Nothing is marked until you answer.' },
  kept: { ring: 'kept', title: 'Kept', text: 'This promise is closed.' },
  partial: {
    ring: 'partial',
    title: 'Partly kept',
    text: 'The missing part stays open, and you have what you need to chase it.',
  },
  broken: {
    ring: 'broken',
    title: 'Not kept',
    text: 'The promise stays open, and you have what you need to chase it.',
  },
  again: {
    ring: 'neutral',
    title: 'It will call again',
    text: 'In this test, it rings this tab again in one minute.',
  },
  off: { ring: 'neutral', title: 'Follow-up calls off', text: 'The witness won’t ring this number again.' },
};

interface ResultCardProps {
  state: ResultCardState;
  heard: string;
  told: string | null;
  reference: string;
  requirement?: string;
}

export function ResultCard({ state, heard, told, reference, requirement }: ResultCardProps) {
  const { ring, title, text } = CARDS[state];
  const open = state === 'unchecked' || state === 'kept' || state === 'partial' || state === 'broken';
  return (
    <section className={styles.card} aria-label="The promise" aria-live="polite">
      <div className={styles.top} data-state={state}>
        <h2>
          <StatusRing status={ring} size={34} />
          {title}
        </h2>
        <p>{text}</p>
      </div>
      {open && (
        <dl className={styles.facts}>
          <div>
            <dt>I heard</dt>
            <dd>{heard}</dd>
          </div>
          {told && (
            <div>
              <dt>You told me</dt>
              <dd>{told}</dd>
            </div>
          )}
          <div>
            <dt>Reference</dt>
            <dd className={styles.reference}>{reference}</dd>
          </div>
          {requirement && requirement !== 'Nothing' && (
            <div>
              <dt>What you need to do</dt>
              <dd>{requirement}</dd>
            </div>
          )}
        </dl>
      )}
    </section>
  );
}
