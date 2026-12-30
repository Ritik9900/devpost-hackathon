/** The system diagram. Boxes sit on a fixed grid, and the arrows are drawn between them. */
import styles from './Architecture.module.css';

const BOX = { width: 216, height: 92 };

const BOXES = [
  { name: 'You', detail: 'Twilio Voice in the browser', x: 0, y: 0, look: 'caller' },
  { name: 'The company', detail: 'A second, scripted voice', x: 0, y: 340, look: 'caller' },
  { name: 'AI witness', detail: 'Conversation Relay', x: 688, y: 0, look: 'witness' },
  { name: 'Live session', detail: 'Listens for the wake phrase and objections', x: 1032, y: 0, look: 'server' },
  { name: 'Find and check', detail: 'AI finds promises, code checks each fact', x: 1032, y: 170, look: 'server' },
  { name: 'Promises', detail: 'PostgreSQL, no audio or captions', x: 1032, y: 340, look: 'server' },
  { name: 'Follow-up worker', detail: 'Checks consent, hours and limits', x: 688, y: 340, look: 'witness' },
];

const ARROWS = [
  'M216 46H338', 'M216 386H338', 'M560 46H682', 'M904 46H1026',
  'M1140 92V164', 'M1140 262V334', 'M1032 386H910', 'M688 386H566',
];

/** The same system in words: read aloud on every screen, and shown where the diagram doesn't fit. */
const FLOW = [
  'You and the company join one Twilio conference.',
  'The conference passes the call to the AI witness, which talks to a live session over a WebSocket.',
  'The session finds promises, checks each fact, and saves them.',
  'A follow-up worker reads them and rings you through Twilio.',
];

export function Architecture() {
  return (
    <div className={styles.scroller} role="group" aria-label="System diagram">
      <ol className={styles.flow}>
        {FLOW.map((step) => (
          <li key={step}>{step}</li>
        ))}
      </ol>
      <div className={styles.diagram} aria-hidden="true">
        <svg width="1248" height="432" viewBox="0 0 1248 432">
          <defs>
            <marker id="arrow-head" orient="auto" markerWidth="5" markerHeight="5" refX="1" refY="2">
              <path d="M0 0 4 2 0 4Z" />
            </marker>
          </defs>
          {ARROWS.map((path) => (
            <path key={path} d={path} markerEnd="url(#arrow-head)" />
          ))}
          {ARROWS.map((path, index) => (
            <path key={path} d={path} className={styles.pulse} style={{ animationDelay: `${index * 0.45}s` }} />
          ))}
        </svg>
        <div className={styles.conference}>
          <span>
            <b>Twilio conference</b>
            Mixes everyone together and tells the page who is speaking.
          </span>
        </div>
        {BOXES.map(({ name, detail, x, y, look }) => (
          <div key={name} className={styles.box} data-look={look} style={{ left: x, top: y, ...BOX }}>
            <span>
              <b>{name}</b>
              {detail}
            </span>
          </div>
        ))}
        <span className={styles.label} style={{ left: 918, top: 60, width: 100 }}>
          WebSocket
        </span>
        <span className={styles.label} style={{ left: 584, top: 354, width: 80 }}>
          rings you
        </span>
      </div>
    </div>
  );
}
