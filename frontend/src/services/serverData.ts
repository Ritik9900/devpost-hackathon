/** Typed calls to the backend for promises, follow-ups, the by-phone page and the dashboard. */
import { SCENARIOS } from '../domain/scenarios';
import type { DueDate, PromiseRecord, ScenarioId } from '../domain/types';
import { request } from './api';

// ---- an account's promises ---------------------------------------------------------------------

type ServerPromise = Omit<PromiseRecord, 'company'> & { company?: string };

/** The backend leaves out what depends on the scenario's wording, such as `told`. */
function fromServer(record: ServerPromise): PromiseRecord | null {
  const scenario = SCENARIOS[record.scenarioId];
  if (!scenario) return null;
  const told = record.status === 'waiting' ? null : scenario.answers[record.status].told;
  return { ...record, company: scenario.company, told };
}

export async function fetchPromises(): Promise<PromiseRecord[]> {
  const { promises } = await request<{ promises: ServerPromise[] }>('/promises');
  return promises.map(fromServer).filter((item): item is PromiseRecord => item !== null);
}

export const deletePromise = (id: string) => request<void>(`/promises/${id}`, { method: 'DELETE' });
export const deleteAllPromises = () => request<void>('/promises', { method: 'DELETE' });
export const cancelFollowUp = (id: string) => request<void>(`/promises/${id}/cancel-followup`, { method: 'POST' });
export const stopFollowUps = () => request<void>('/followups/stop', { method: 'POST' });

export async function fetchCallsLeft(): Promise<{ ready: boolean; callsLeft: number }> {
  return request('/calls/limits');
}

// ---- the follow-up call ringing this browser ----------------------------------------------------

export interface ActiveFollowUp {
  sessionId: string;
  promiseId: string | null;
  scenarioId: ScenarioId | null;
}

export async function fetchActiveFollowUp(): Promise<ActiveFollowUp | null> {
  return (await request<{ followUp: ActiveFollowUp | null }>('/followups/active')).followUp;
}

export const answerFollowUp = (sessionId: string, text: string) =>
  request<void>(`/followups/${sessionId}/say`, { method: 'POST', body: { text } });

// ---- by phone (F13): a one-time code read out on a call -----------------------------------------

export interface PhonePromise {
  id: string;
  kind: 'commitment' | 'requirement' | 'accepted_task';
  party: 'company' | 'user' | 'unclear';
  what: string;
  company: string | null;
  conditions: string | null;
  amountMinor: number | null;
  currency: string | null;
  due: DueDate | null;
  reference: string | null;
  status: string;
  hedged: boolean;
}

export const requestCode = (phone: string) =>
  request<{ status: string }>('/access/request', { method: 'POST', body: { phone } });
export const verifyCode = (phone: string, code: string) =>
  request<{ ok: boolean }>('/access/verify', { method: 'POST', body: { phone, code } });
export async function fetchPhonePromises(): Promise<PhonePromise[]> {
  return (await request<{ promises: PhonePromise[] }>('/access/promises')).promises;
}
export const leavePhonePromises = () => request<void>('/access/logout', { method: 'POST' });

// ---- the admin dashboard: metadata only ---------------------------------------------------------

export interface Overview {
  liveSessions: number;
  testCallLive: boolean;
  callsToday: number;
  testCallsToday: number;
  followUpsScheduled: number;
  followUpsDialledToday: number;
  unreachedToday: number;
}

export interface AdminCall {
  id: string;
  kind: string;
  state: string;
  test: boolean;
  announced: boolean;
  promises: number;
  createdAt: string;
  endedAt: string | null;
  endReason: string | null;
}

export interface AdminJob {
  id: string;
  kind: string;
  status: string;
  attempt: number;
  runAt: string;
  dialledAt: string | null;
  lastError: string | null;
}

export interface AdminTestCall {
  id: string;
  mode: string;
  scenario: string;
  twist: string;
  status: string;
  createdAt: string;
  endedAt: string | null;
  endReason: string | null;
}

export const fetchOverview = () =>
  request<{ overview: Overview; simulationReady: boolean }>('/admin/overview');
export const fetchAdminCalls = () => request<{ calls: AdminCall[] }>('/admin/calls?limit=50');
export const fetchAdminJobs = () => request<{ jobs: AdminJob[] }>('/admin/jobs?limit=50');
export const fetchAdminTestCalls = () => request<{ testCalls: AdminTestCall[] }>('/admin/test-calls?limit=20');
export const endTestCall = (id: string) => request<void>(`/admin/test-calls/${id}/end`, { method: 'POST' });

// ---- follow up now ------------------------------------------------------------------------------

/** Why a follow-up call cannot be placed now, in words. */
export const FOLLOW_UP_REFUSALS: Record<string, string> = {
  outside_hours: 'The witness only calls between 9 am and 8 pm in your time zone.',
  no_consent: 'This person hasn’t agreed to follow-up calls.',
  callbacks_disabled: 'Follow-up calls are paused on the server right now.',
  already_calling: 'A follow-up call is already under way.',
  closed: 'This promise already has a result.',
  not_checkable: 'Only what the company promised can be checked by phone.',
  number_daily_cap: 'This number has had today’s follow-up call already.',
  daily_cap: 'Today’s follow-up calls are used up.',
  too_many_attempts: 'Too many tries. Wait a few minutes, then try again.',
  no_time_zone: 'The time zone isn’t known, so the witness can’t pick a polite time.',
  country_not_allowed: 'The witness doesn’t call numbers in this country.',
  not_found: 'This promise no longer exists.',
};

export interface FollowUpStarted {
  jobId: string;
  at: string | null;
}

export const followUpNow = (testCallId: string) =>
  request<FollowUpStarted>(`/promises/${testCallId}/follow-up-now`, { method: 'POST' });

// ---- the dashboard's follow-ups, per person ----------------------------------------------------

export interface PersonFollowUps {
  user: { id: string; kind: 'browser' | 'phone' | 'simulated'; label: string; timeZone: string | null };
  promises: AdminPromise[];
}

export interface AdminPromise {
  id: string;
  kind: 'commitment' | 'requirement' | 'accepted_task';
  party: 'company' | 'user' | 'unclear';
  what: string;
  conditions: string | null;
  company: string | null;
  due: DueDate | null;
  reference: string | null;
  status: string;
  hedged: boolean;
  test: boolean;
  checkable: boolean;
  nextCheck: { jobId: string; runAt: string; status: string; attempt: number } | null;
  lastCall: { status: string; at: string; note: string | null } | null;
}

export async function fetchAdminFollowUps(): Promise<PersonFollowUps[]> {
  return (await request<{ people: PersonFollowUps[] }>('/admin/followups')).people;
}

export const adminFollowUpNow = (promiseId: string) =>
  request<FollowUpStarted>(`/admin/promises/${promiseId}/follow-up-now`, { method: 'POST' });
export const adminCancelFollowUp = (promiseId: string) =>
  request<void>(`/admin/promises/${promiseId}/cancel-followup`, { method: 'POST' });
