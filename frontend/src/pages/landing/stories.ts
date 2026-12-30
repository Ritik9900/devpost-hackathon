import { SCENARIOS, type Answer } from '../../domain/scenarios';
import type { ScenarioId } from '../../domain/types';

type Milestone = [when: string, what: string];

export interface Story {
  id: string;
  scenarioId: ScenarioId;
  label: string;
  caller: string;
  representative: string;
  title: string;
  intro: string;
  question: string;
  correctReference?: boolean;
  day: string;
  beforeCheck: Milestone[];
  callback: { day: string; time: string; context?: string };
  afterCheck?: Milestone[];
  promise: string;
  recap: string;
  note: string;
  requirement?: string;
  reference: { wrong: string; right: string };
  check: string;
  resultLabel: string;
  answers: Record<'partial' | 'kept', Pick<Answer, 'label' | 'said' | 'reply'>>;
}

const { ride, claim, refund } = SCENARIOS;

const wedding: Story = {
  id: 'wedding',
  scenarioId: 'ride',
  label: 'Wedding ride',
  caller: 'Asha',
  representative: 'Company',
  title: 'Asha gets married on Saturday',
  intro: 'Her dad uses a wheelchair. His booking says “standard car”, but he needs a ramp.',
  question: ride.question,
  correctReference: true,
  day: 'Thursday',
  beforeCheck: [['Fri, noon', 'Email due']],
  callback: { day: 'Friday', time: '1 pm' },
  afterCheck: [['Fri, 4 pm', 'Reply by'], ['Saturday', 'Wedding']],
  promise: ride.promise('tomorrow'),
  recap: `${ride.spokenWhat} by noon Friday. ${ride.spokenNeed}`,
  note: `${ride.what} by noon Friday.`,
  requirement: 'Reply yes by 4 pm Friday to keep the ride.',
  reference: ride.reference,
  check: ride.check,
  resultLabel: 'Email',
  answers: {
    partial: {
      ...ride.answers.partial,
      reply: 'The email doesn’t mention a ramp. You have three hours before the 4 pm reply deadline.',
    },
    kept: {
      ...ride.answers.kept,
      reply: 'Thanks. I’ve marked the email as received. I heard you need to reply yes by 4 pm.',
    },
  },
};

export const stories: Story[] = [
  wedding,
  {
    id: 'insurance',
    scenarioId: 'claim',
    label: 'Insurance claim',
    caller: 'Daniel',
    representative: 'Insurer',
    title: 'Daniel’s roof repair is on hold',
    intro: 'The roofer is ready. Daniel has waited two weeks for a decision on his insurance claim.',
    question: claim.question,
    day: 'Monday',
    beforeCheck: [['Monday', 'Photos due'], ['Thursday', 'Decision due']],
    callback: { day: 'Friday', time: '10 am', context: 'Daniel sent the photos on Monday.' },
    promise: claim.promise('Thursday'),
    recap: `${claim.spokenWhat} by Thursday if you send the photos on Monday.`,
    note: `${claim.what} by Thursday.`,
    requirement: 'Send the photos on Monday for that deadline to apply.',
    reference: claim.reference,
    check: claim.check,
    resultLabel: 'Claim response',
    answers: {
      partial: { ...claim.answers.partial, reply: 'They asked for more photos, but the decision is still missing.' },
      kept: claim.answers.kept,
    },
  },
  {
    id: 'appointment',
    scenarioId: 'appointment',
    label: 'Doctor’s visit',
    caller: 'Maya',
    representative: 'Clinic',
    title: 'Maya calls the clinic',
    intro: 'She needs time off to take her mum to the doctor. Can the clinic hold a morning slot?',
    question: 'Can you hold Thursday at 10 am for my mum?',
    day: 'Monday',
    beforeCheck: [['Tue, noon', 'Text due']],
    callback: { day: 'Tuesday', time: '1 pm' },
    afterCheck: [['Tue, 3 pm', 'Reply by'], ['Thursday', 'Requested visit']],
    promise: 'We’ll text you by noon tomorrow to hold Thursday at 10 am. Reply YES by 3 pm tomorrow to book it.',
    recap: 'you’ll get a text by noon Tuesday holding Thursday at 10 am. Reply YES by 3 pm Tuesday to book it.',
    note: 'A text by noon Tuesday holding Thursday at 10 am.',
    requirement: 'Reply YES by 3 pm Tuesday to book the appointment.',
    reference: SCENARIOS.appointment.reference,
    check: 'Does the text say the clinic is holding Thursday at 10 am?',
    resultLabel: 'Slot offer',
    answers: {
      partial: {
        label: 'It only says “waitlisted”',
        said: 'The text just says we’re on a waiting list.',
        reply: 'The text arrived, but it only says waitlisted. There’s no slot to confirm.',
      },
      kept: {
        label: 'Yes, Thursday at 10 am',
        said: 'Yes, they’re holding Thursday at 10 am.',
        reply: 'The clinic offered the slot. I heard you still need to reply YES by 3 pm to book it.',
      },
    },
  },
  {
    id: 'refund',
    scenarioId: 'refund',
    label: 'Store refund',
    caller: 'Leo',
    representative: 'Store',
    title: 'Leo is waiting for a $129 refund',
    intro: 'The store got his textbooks back last week. His card still shows the full charge.',
    question: refund.question,
    day: 'Wednesday',
    beforeCheck: [['Friday', 'Refund due']],
    callback: { day: 'Saturday', time: '10 am' },
    promise: refund.promise('Friday'),
    recap: `${refund.spokenWhat} by Friday.`,
    note: `${refund.what} by Friday.`,
    reference: refund.reference,
    check: refund.check,
    resultLabel: 'Refund',
    answers: {
      partial: { ...refund.answers.partial, reply: 'You told me $89 arrived. That’s $40 short of the $129 I heard.' },
      kept: refund.answers.kept,
    },
  },
];

export function selectedStory(id: string | null) {
  return stories.find((story) => story.id === id) ?? wedding;
}

