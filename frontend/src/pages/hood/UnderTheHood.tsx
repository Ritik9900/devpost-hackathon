import { Page } from '../../components/Page';
import { isPreview } from '../../services';
import { Architecture } from './Architecture';
import { MEASUREMENTS } from './measurements';
import styles from './UnderTheHood.module.css';

const HONESTY = [
  {
    title: 'It can’t invent a detail',
    text: 'An amount, date or reference is dropped unless the words were said on the call.',
  },
  {
    title: 'No AI in the spoken replies',
    text: 'Read-backs come from fixed templates, so they are quick and predictable.',
  },
  {
    title: 'The AI has no tools',
    text: 'Telling it to ignore its instructions gets you nowhere. It can only fill in a form.',
  },
  {
    title: 'Dates are worked out in code',
    text: '“By Friday” becomes a real date and time. If it’s unclear, the witness asks.',
  },
];

const LIMITS = [
  'Prove who spoke. Both voices reach it as one stream.',
  'Know what happened by itself. It relies on what you tell it in the follow-up.',
  'Replace consent. Telling people about the AI is not the same as legal permission.',
  'Call a real company from this site. The representative is always simulated.',
];

export function UnderTheHood() {
  return (
    <Page title="Under the hood">
      <div className={styles.sections}>
        <section>
          <h1>Three voices, one Twilio call</h1>
          <p className={styles.intro}>
            You, the company and the witness each join the same conference on their own number. What the witness hears
            becomes a short list of checked facts, and those facts trigger the follow-up.
          </p>
          {isPreview && (
            <p className={styles.preview}>
              <b>This is the design we are building.</b> The calls in this preview are scripted and run entirely in your
              browser.
            </p>
          )}
          <Architecture />
        </section>

        <section className={styles.sides}>
          <h2>How it stays honest</h2>
          <ul className={styles.points}>
            {HONESTY.map(({ title, text }) => (
              <li key={title}>
                <b>{title}</b>
                {text}
              </li>
            ))}
          </ul>
        </section>

        <section>
          <h2>Measured results</h2>
          <p className={styles.quiet}>We publish what we measure, including misses. Targets are not results.</p>
          <div className={styles.scroller} tabIndex={0} role="group" aria-label="Measured results">
            <table>
              <thead>
                <tr>
                  <th scope="col">What we measure</th>
                  <th scope="col">Target</th>
                  <th scope="col">Result</th>
                  <th scope="col">How</th>
                </tr>
              </thead>
              <tbody>
                {MEASUREMENTS.map(({ name, target, result, method }) => (
                  <tr key={name}>
                    <th scope="row">{name}</th>
                    <td>{target}</td>
                    <td>{result ?? 'Not measured yet'}</td>
                    <td>{method}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className={styles.sides}>
          <h2>What it can’t do</h2>
          <ul className={styles.limits}>
            {LIMITS.map((limit) => (
              <li key={limit}>{limit}</li>
            ))}
          </ul>
        </section>
      </div>
    </Page>
  );
}
