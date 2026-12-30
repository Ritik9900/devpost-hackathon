import type { ScenarioId, Twist } from '../domain/types';
import type { IconName } from './ui/Icon';

export const SCENARIO_ICONS: Record<ScenarioId, IconName> = {
  refund: 'card',
  repair: 'home',
  delivery: 'box',
  claim: 'shield',
  ride: 'van',
  appointment: 'calendar',
};

export const TWIST_ICONS: Record<Twist, IconName> = {
  'wrong-reference': 'edit',
  'no-date': 'calendar',
  hedged: 'message',
  objects: 'ban',
};
