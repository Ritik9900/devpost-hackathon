/** Times as people read them: "in 4 min", "3 hr. ago", "Fri 8 Jan, 1 pm". */
import { formatShortDay, formatTime } from '../../domain/dates';

const RELATIVE = new Intl.RelativeTimeFormat('en', { numeric: 'auto', style: 'short' });

export function relativeTime(iso: string, now: Date = new Date()): string {
  const seconds = Math.round((new Date(iso).getTime() - now.getTime()) / 1000);
  const abs = Math.abs(seconds);
  if (abs < 45) return seconds >= 0 ? 'now' : 'just now';
  if (abs < 3600) return RELATIVE.format(Math.round(seconds / 60), 'minute');
  if (abs < 86_400) return RELATIVE.format(Math.round(seconds / 3600), 'hour');
  return RELATIVE.format(Math.round(seconds / 86_400), 'day');
}

/** The same wording as the rest of the site, so a date reads alike on every page. */
export function dateTime(iso: string): string {
  const date = new Date(iso);
  return `${formatShortDay(date)}, ${formatTime(date)}`;
}

/** 2:13:25 pm: for "updated at" and the activity feed, where seconds matter. */
export function clockTime(iso: string): string {
  return new Date(iso)
    .toLocaleTimeString('en', { hour: 'numeric', minute: '2-digit', second: '2-digit' })
    .toLowerCase();
}
