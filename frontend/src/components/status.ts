import type { Outcome } from '../domain/types';

/** neutral is for messages that are not a result, such as "Follow-up calls off". */
export type RingStatus = Outcome | 'neutral';

const TONES: Record<RingStatus, string> = {
  waiting: 'var(--blue)',
  kept: 'var(--kept)',
  partial: 'var(--partial)',
  broken: 'var(--broken)',
  neutral: '#5c6688',
};

export const STATUS_WORDS: Record<Outcome, string> = {
  waiting: 'Waiting',
  kept: 'Kept',
  partial: 'Partly kept',
  broken: 'Not kept',
};

export const statusTone = (status: RingStatus): string => TONES[status];
