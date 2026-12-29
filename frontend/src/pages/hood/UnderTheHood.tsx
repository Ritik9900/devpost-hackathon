import { ButtonLink } from '../../components/Button';
import { Page } from '../../components/Page';
import { Badge } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
import { DataTable, type Column } from '../../components/ui/DataTable';
import { FeatureList, type Feature } from '../../components/ui/FeatureList';
import { Icon } from '../../components/ui/Icon';
import { PageHeader } from '../../components/ui/PageHeader';
import { isPreview } from '../../services';
import { Architecture } from './Architecture';
import { MEASUREMENTS, type Measurement } from './measurements';
import styles from './UnderTheHood.module.css';

const HONESTY: Feature[] = [
  {
    icon: 'search',
    title: 'It can’t invent a detail',
    text: 'An amount, date or reference is dropped unless the words were said on the call.',
  },
  {
    icon: 'message',
    title: 'No AI in the spoken replies',
    text: 'Read-backs come from fixed templates, so they are quick and predictable.',
  },
  {
    icon: 'lock',
    title: 'The AI has no tools',
    text: 'Telling it to ignore its instructions gets you nowhere. It can only fill in a form.',
  },
  {
    icon: 'calendar',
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

const COLUMNS: Column<Measurement>[] = [
  { key: 'name', header: 'What we measure', cell: ({ name }) => <b>{name}</b> },
  { key: 'target', header: 'Target', cell: ({ target }) => target },
  {
    key: 'result',
    header: 'Result',
    cell: ({ result }) => (result ? <b>{result}</b> : <Badge>Not measured yet</Badge>),
  },
  { key: 'method', header: 'How', cell: ({ method }) => method },
];

export function UnderTheHood() {
  return (
    <Page title="Technology">
      <PageHeader
        title="How the witness works"
        description="Twilio connects the voices in a test call. The witness reads back what it heard, then uses those notes to check the outcome on an opted-in follow-up."
        actions={<ButtonLink to="/#demo" look="outline">Try the scripted demo</ButtonLink>}
      />
      <div className={styles.sections}>
        <section aria-label="Architecture">
          {isPreview && (
            <p className={styles.preview}>
              <Icon name="code" size={20} />
              <span>
                <b>You’re viewing the browser preview.</b> The guest demos are scripted. The diagram shows how the
                separate Twilio voice mode is connected.
              </span>
            </p>
          )}
          <Architecture />
        </section>

        <section>
          <h2>How it stays honest</h2>
          <FeatureList items={HONESTY} />
        </section>

        <section>
          <h2>What it can’t do</h2>
          <ul className={styles.limits}>
            {LIMITS.map((limit) => (
              <li key={limit}>
                <Icon name="close" size={20} />
                {limit}
              </li>
            ))}
          </ul>
        </section>

        <section>
          <h2>Measured results</h2>
          <p className={styles.quiet}>We publish what we measure, including misses. Targets are not results.</p>
          <Card padding="flush" className={styles.results}>
            <DataTable
              caption="Measured results"
              columns={COLUMNS}
              rows={MEASUREMENTS}
              rowKey={({ name }) => name}
              empty={{ title: 'Nothing measured yet' }}
            />
          </Card>
        </section>
      </div>
    </Page>
  );
}
