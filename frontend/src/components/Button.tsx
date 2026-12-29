import type { ButtonHTMLAttributes } from 'react';
import { Link, type LinkProps } from 'react-router-dom';
import styles from './Button.module.css';

type Look = 'primary' | 'outline' | 'dark' | 'darkOutline' | 'danger' | 'witness' | 'text';

interface Shared {
  look?: Look;
  wide?: boolean;
  /** small: for dense places such as tables and toolbars. */
  size?: 'normal' | 'small';
}

function classes(look: Look, wide: boolean, size: Shared['size'], extra?: string): string {
  return [styles.button, styles[look], wide && styles.wide, size === 'small' && styles.small, extra]
    .filter(Boolean)
    .join(' ');
}

export function Button({
  look = 'primary', wide = false, size = 'normal', className, type = 'button', ...rest
}: Shared & ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button type={type} className={classes(look, wide, size, className)} {...rest} />;
}

export function ButtonLink({ look = 'primary', wide = false, size = 'normal', className, ...rest }: Shared & LinkProps) {
  const extra = typeof className === 'string' ? className : undefined;
  return <Link className={classes(look, wide, size, extra)} {...rest} />;
}
