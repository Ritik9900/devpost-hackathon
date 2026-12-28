/**
 * Fill in `result` only with something you measured, with its sample size, and include misses.
 * null shows "Not measured yet". Never copy a target into a result (AGENTS.md section 11).
 */
export interface Measurement {
  name: string;
  target: string;
  result: string | null;
  method: string;
}

export const MEASUREMENTS: Measurement[] = [
  { name: 'Promises captured correctly', target: 'At least 90%', result: null, method: '20 scripted calls' },
  { name: 'Invented details', target: '0', result: null, method: 'Every spoken fact compared with the script' },
  { name: 'Spoke when it shouldn’t', target: '0', result: null, method: 'Replays and live tests' },
  { name: 'Corrections that change one field', target: 'At least 95%', result: null, method: 'Before and after each edit' },
  { name: 'Objections handled', target: '100%', result: null, method: 'Notes deleted and call left' },
  { name: 'Wake phrase to speech', target: 'Under 1.5 seconds', result: null, method: 'Median, from consented recordings' },
  { name: 'Testers who finish unaided', target: 'At least 90%', result: null, method: 'First-time users, through the follow-up' },
];
