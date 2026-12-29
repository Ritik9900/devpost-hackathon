/** The five example calls. To add one, add an entry here: every page picks it up. */
import type { Outcome, ScenarioId, Twist } from './types';

export interface Answer {
  /** The button the user selects. */
  label: string;
  /** What the user says on the call. */
  said: string;
  /** How the result is recorded, after "You told me". */
  told: string;
  /** What the witness says back. */
  reply: string;
}

export interface Scenario {
  id: ScenarioId;
  company: string;
  /** Shown when choosing a call. */
  situation: string;
  goal: string;
  callTitle: string;
  greeting: string;
  problem: string;
  question: string;
  /** `day` is "tomorrow" or a weekday. */
  promise: (day: string) => string;
  promiseWithoutDate: string;
  promiseHedged: (day: string) => string;
  /** The company's answer when the witness asks for the missing date. */
  dateAnswer: (day: string) => string;
  /** How long the company gives itself. `hour` is null when only a day is given. */
  due: { workingDays: number; hour: number | null };
  /** For the notes: "Refund of $129 to your card" */
  what: string;
  /** For the read-back: "I heard …" */
  spokenWhat: string;
  need: (callDay: string) => string;
  /** Used while the date is missing, when `need` depends on it. */
  needWithoutDate?: string;
  /** Read aloud after the due date, when the user has something to do. */
  spokenNeed: string | null;
  referenceName: string;
  reference: { wrong: string; right: string };
  check: string;
  answers: Record<Exclude<Outcome, 'waiting'>, Answer>;
}

const on = (day: string) => (day === 'tomorrow' ? day : `on ${day}`);
const OFFER = 'Would you like the details for your call?';

export const SCENARIOS: Record<ScenarioId, Scenario> = {
  refund: {
    id: 'refund',
    company: 'Online store',
    situation: 'Your return arrived, but the refund didn’t.',
    goal: 'find out when the $129 will reach your card.',
    callTitle: 'Call to an online store about a refund',
    greeting: 'Hello, customer support. How can I help?',
    problem: 'My return arrived last week, but the refund hasn’t.',
    question: 'When will I get the money?',
    promise: (day) => `We’ll refund the full $129 to your card by ${day}.`,
    promiseWithoutDate: 'We’ll refund the full $129 to your card.',
    promiseHedged: (day) => `The full $129 should reach your card by ${day}.`,
    dateAnswer: (day) => `It will be there by ${day}.`,
    due: { workingDays: 2, hour: null },
    what: 'Refund of $129 to your card',
    spokenWhat: 'a refund of 129 dollars to your card',
    need: () => 'Nothing',
    spokenNeed: null,
    referenceName: 'reference',
    reference: { wrong: '4729', right: '4792' },
    check: 'Did the full 129 dollars arrive on your card?',
    answers: {
      kept: {
        label: 'Yes, all of it',
        said: 'Yes, all of it.',
        told: 'The full $129 arrived',
        reply: 'Thanks. I’ve marked the refund as received.',
      },
      partial: {
        label: 'Only $89 did',
        said: 'Only 89 dollars did.',
        told: 'Only $89 arrived',
        reply: `So part of the refund is still missing. ${OFFER}`,
      },
      broken: {
        label: 'Nothing came',
        said: 'Nothing came.',
        told: 'Nothing arrived',
        reply: `So the refund is still missing. ${OFFER}`,
      },
    },
  },
  repair: {
    id: 'repair',
    company: 'Letting agent',
    situation: 'The kitchen tap has leaked for a week.',
    goal: 'get a day and time for the plumber.',
    callTitle: 'Call to a letting agent about a repair',
    greeting: 'Hello, lettings. How can I help?',
    problem: 'The kitchen tap has been leaking for a week.',
    question: 'When can someone come?',
    promise: (day) => `A plumber will be with you before noon ${on(day)}, so please be home.`,
    promiseWithoutDate: 'We’ll send a plumber to you, so please be home.',
    promiseHedged: (day) => `A plumber should be with you before noon ${on(day)}, so please be home.`,
    dateAnswer: (day) => `Before noon ${on(day)}.`,
    due: { workingDays: 1, hour: 12 },
    what: 'A plumber visits',
    spokenWhat: 'a plumber will visit',
    need: () => 'Be home',
    spokenNeed: null,
    referenceName: 'job number',
    reference: { wrong: '3301', right: '3310' },
    check: 'Did the plumber come before noon?',
    answers: {
      kept: {
        label: 'Yes, on time',
        said: 'Yes, on time.',
        told: 'The plumber came before noon',
        reply: 'Thanks. I’ve marked the visit as done.',
      },
      partial: {
        label: 'They came, but late',
        said: 'They came, but late.',
        told: 'The plumber came after noon',
        reply: `So the plumber came later than you were told. ${OFFER}`,
      },
      broken: {
        label: 'Nobody came',
        said: 'Nobody came.',
        told: 'Nobody came',
        reply: `So the visit is still outstanding. ${OFFER}`,
      },
    },
  },
  delivery: {
    id: 'delivery',
    company: 'Furniture shop',
    situation: 'Your two boxes are a week late.',
    goal: 'get a delivery day for both boxes.',
    callTitle: 'Call to a furniture shop about a delivery',
    greeting: 'Hello, deliveries. How can I help?',
    problem: 'My two boxes should have been here last week.',
    question: 'When will they get here?',
    promise: (day) => `Both boxes will reach you by ${day}.`,
    promiseWithoutDate: 'We’ll deliver both boxes to you.',
    promiseHedged: (day) => `Both boxes should reach you by ${day}.`,
    dateAnswer: (day) => `By ${day}.`,
    due: { workingDays: 3, hour: null },
    what: 'Both boxes delivered',
    spokenWhat: 'both boxes will be delivered',
    need: () => 'Nothing',
    spokenNeed: null,
    referenceName: 'order number',
    reference: { wrong: '6240', right: '6204' },
    check: 'Did both boxes arrive?',
    answers: {
      kept: {
        label: 'Yes, both of them',
        said: 'Yes, both of them.',
        told: 'Both boxes came',
        reply: 'Thanks. I’ve marked the delivery as received.',
      },
      partial: {
        label: 'Only one did',
        said: 'Only one did.',
        told: 'Only one box came',
        reply: `So one box is still missing. ${OFFER}`,
      },
      broken: {
        label: 'Neither did',
        said: 'Neither did.',
        told: 'Neither box came',
        reply: `So both boxes are still missing. ${OFFER}`,
      },
    },
  },
  claim: {
    id: 'claim',
    company: 'Insurer',
    situation: 'Your claim has gone quiet.',
    goal: 'find out when they will decide, and what they need from you.',
    callTitle: 'Call to an insurer about a claim',
    greeting: 'Hello, claims. How can I help?',
    problem: 'I haven’t heard anything about my claim for two weeks.',
    question: 'When will you decide?',
    promise: (day) => `Send the photos today and you’ll have a decision by ${day}.`,
    promiseWithoutDate: 'Send the photos today and you’ll have a decision.',
    promiseHedged: (day) => `Send the photos today and you should have a decision by ${day}.`,
    dateAnswer: (day) => `By ${day}.`,
    due: { workingDays: 3, hour: null },
    what: 'A decision on your claim',
    spokenWhat: 'you’ll have a decision on your claim',
    need: (callDay) => `Send the photos by ${callDay}`,
    spokenNeed: 'You need to send the photos today.',
    referenceName: 'claim number',
    reference: { wrong: '5581', right: '5518' },
    check: 'Did they send you a decision?',
    answers: {
      kept: {
        label: 'Yes, they did',
        said: 'Yes, they did.',
        told: 'They sent a decision',
        reply: 'Thanks. I’ve marked the decision as received.',
      },
      partial: {
        label: 'They wrote, but didn’t decide',
        said: 'They wrote, but only to ask for more photos.',
        told: 'They wrote, but only to ask for more photos',
        reply: `So the decision is still missing. ${OFFER}`,
      },
      broken: {
        label: 'I’ve heard nothing',
        said: 'I’ve heard nothing.',
        told: 'You heard nothing',
        reply: `So the decision is still missing. ${OFFER}`,
      },
    },
  },
  appointment: {
    id: 'appointment',
    company: 'Doctor’s clinic',
    situation: 'Your mum needs a morning appointment.',
    goal: 'check whether the clinic is holding a 10 am slot.',
    callTitle: 'Call to a clinic about an appointment',
    greeting: 'Hello, appointments. How can I help?',
    problem: 'I need time off to take my mum to the doctor.',
    question: 'Can you hold a 10 am slot for my mum?',
    promise: (day) => `We’ll text you by noon ${on(day)} with a 10 am slot. Reply YES by 3 pm that day to book it.`,
    promiseWithoutDate: 'We’ll text you with a 10 am slot. Reply YES to book it.',
    promiseHedged: (day) => `You should get a text by noon ${on(day)} with a 10 am slot. Reply YES by 3 pm that day to book it.`,
    dateAnswer: (day) => `By noon ${on(day)}.`,
    due: { workingDays: 1, hour: 12 },
    what: 'A text offering a 10 am appointment',
    spokenWhat: 'you’ll get a text offering a ten a.m. appointment',
    need: () => 'Reply YES by 3 pm that day',
    needWithoutDate: 'Reply YES to book the appointment',
    spokenNeed: 'Reply yes by three that afternoon to book it.',
    referenceName: 'reference',
    reference: { wrong: '6327', right: '6372' },
    check: 'Does the text offer a 10 am appointment?',
    answers: {
      kept: { label: 'Yes, a 10 am slot', said: 'Yes, they’re holding a ten a.m. slot.', told: 'The clinic offered the 10 am slot', reply: 'The clinic offered the slot. I heard you still need to reply yes to book it.' },
      partial: { label: 'It only says “waitlisted”', said: 'The text just says we’re on a waiting list.', told: 'The text arrived but only mentioned the waitlist', reply: `The text arrived but doesn’t offer the slot. ${OFFER}` },
      broken: { label: 'No text came', said: 'No text came.', told: 'No text came', reply: `The slot offer hasn’t arrived. ${OFFER}` },
    },
  },
  ride: {
    id: 'ride',
    company: 'Transport firm',
    situation: 'Your father’s ride lists a standard car. He uses a wheelchair.',
    goal: 'get proof that a van with a ramp is assigned.',
    callTitle: 'Call to a transport firm about a ride',
    greeting: 'Hello, bookings. How can I help?',
    problem: 'My father’s ride lists a standard car, and he uses a wheelchair.',
    question: 'How will I know it’s the right van?',
    promise: (day) =>
      `We’ll email you by noon ${on(day)}, showing a van with a ramp. To keep the ride, reply yes by four that day.`,
    promiseWithoutDate: 'We’ll email you, showing a van with a ramp. To keep the ride, reply yes.',
    promiseHedged: (day) =>
      `You should get an email by noon ${on(day)}, showing a van with a ramp. To keep the ride, reply yes by four that day.`,
    dateAnswer: (day) => `By noon ${on(day)}.`,
    due: { workingDays: 1, hour: 12 },
    what: 'An email showing a van with a ramp',
    spokenWhat: 'you’ll get an email showing a van with a ramp',
    need: () => 'Reply yes by 4 pm that day',
    needWithoutDate: 'Reply yes',
    spokenNeed: 'To keep the ride, reply yes by four that afternoon.',
    referenceName: 'reference',
    reference: { wrong: '4168', right: '4186' },
    check: 'Does the email say a van with a ramp was assigned?',
    answers: {
      kept: {
        label: 'Yes, it does',
        said: 'Yes, it does.',
        told: 'The email names a van with a ramp',
        reply: 'Thanks. I’ve marked the email as received.',
      },
      partial: {
        label: 'It just says “ride booked”',
        said: 'It just says “ride booked”.',
        told: 'The email came, but doesn’t mention a ramp',
        reply: `So the vehicle type is still missing. ${OFFER}`,
      },
      broken: {
        label: 'No email came',
        said: 'No email came.',
        told: 'No email came',
        reply: `So the email is still missing. ${OFFER}`,
      },
    },
  },
};

export const SCENARIO_LIST: Scenario[] = Object.values(SCENARIOS);

export const TWISTS: { id: Twist; name: string; tests: string }[] = [
  {
    id: 'wrong-reference',
    name: 'Give a wrong reference',
    tests: 'Then correct it. Tests a single edit.',
  },
  { id: 'no-date', name: 'Forget to say when', tests: 'The witness should ask for the date.' },
  { id: 'hedged', name: 'Say “should”, not “will”', tests: 'The notes should keep the doubt.' },
  { id: 'objects', name: 'Object to the AI', tests: 'It should delete its notes and leave.' },
];
