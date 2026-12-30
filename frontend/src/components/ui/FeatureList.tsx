import { Icon, type IconName } from './Icon';
import styles from './FeatureList.module.css';

export interface Feature {
  icon: IconName;
  title: string;
  text: string;
}

/** Short points, each with an icon, in a grid that fits the space. */
export function FeatureList({ items }: { items: Feature[] }) {
  return (
    <ul className={styles.features}>
      {items.map(({ icon, title, text }) => (
        <li key={title}>
          <span className={styles.icon}>
            <Icon name={icon} size={22} />
          </span>
          <div>
            <h3>{title}</h3>
            <p>{text}</p>
          </div>
        </li>
      ))}
    </ul>
  );
}
