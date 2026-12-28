/** The five calls shown on the landing page. The dates are part of the fiction, so they are fixed. */
import type { Outcome } from '../../domain/types';

export interface Example {
  tab: string;
  company: string;
  callDay: string;
  gap: string;
  checkDay: string;
  quote: string;
  what: string;
  due: string;
  reference: string;
  need: string;
  question: string;
  answer: string;
  outcome: Outcome;
}

export const EXAMPLES: Example[] = [
  {
    tab: 'Refund',
    company: 'Online store',
    callDay: 'Wednesday',
    gap: 'Three days pass',
    checkDay: 'Saturday',
    quote: 'We’ll refund the full $129 to your card by Friday. Your reference is 4792.',
    what: 'Refund of $129 to your card',
    due: 'Friday 8 January',
    reference: '4792',
    need: 'Nothing',
    question: 'Did the full $129 arrive?',
    answer: 'Only $89 did.',
    outcome: 'partial',
  },
  {
    tab: 'Repair visit',
    company: 'Letting agent',
    callDay: 'Monday',
    gap: 'One day passes',
    checkDay: 'Tuesday',
    quote: 'A plumber will be with you tomorrow before noon, so be home. Job number 3310.',
    what: 'A plumber visits',
    due: 'Tuesday 5 January, noon',
    reference: '3310',
    need: 'Be home',
    question: 'Did the plumber come before noon?',
    answer: 'Nobody came.',
    outcome: 'broken',
  },
  {
    tab: 'Delivery',
    company: 'Furniture shop',
    callDay: 'Monday',
    gap: 'Four days pass',
    checkDay: 'Friday',
    quote: 'Both boxes will reach you by Thursday. Your order number is 6204.',
    what: 'Both boxes delivered',
    due: 'Thursday 7 January',
    reference: '6204',
    need: 'Nothing',
    question: 'Did both boxes arrive?',
    answer: 'Yes, both of them.',
    outcome: 'kept',
  },
  {
    tab: 'Insurance claim',
    company: 'Insurer',
    callDay: 'Friday',
    gap: 'Six days pass',
    checkDay: 'Thursday',
    quote: 'Send the photos today and you’ll have a decision by Wednesday. Claim 5518.',
    what: 'A decision on your claim',
    due: 'Wednesday 13 January',
    reference: '5518',
    need: 'Send photos today',
    question: 'Did they send you a decision?',
    answer: 'They wrote, but only to ask for more photos.',
    outcome: 'partial',
  },
  {
    tab: 'Accessible ride',
    company: 'Transport firm',
    callDay: 'Thursday',
    gap: 'One day passes',
    checkDay: 'Friday',
    quote: 'We’ll email you by noon tomorrow, showing a van with a ramp. Reply yes by four. Reference 4186.',
    what: 'An email showing a van with a ramp',
    due: 'Friday 8 January, noon',
    reference: '4186',
    need: 'Reply yes by 4 pm',
    question: 'Does the email say a van with a ramp?',
    answer: 'It just says “ride booked”.',
    outcome: 'partial',
  },
];
