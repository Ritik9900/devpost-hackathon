import type { ButtonHTMLAttributes } from 'react';
import { Link, type LinkProps } from 'react-router-dom';
import styles from './Button.module.css';

type Look = 'primary' | 'outline' | 'dark' | 'darkOutline' | 'danger' | 'witness' | 'text';

interface Shared {
  look?: Look;
  wide?: boolean;
}

function classes(look: Look, wide: boolean, extra?: string): string {
  return [styles.button, styles[look], wide && styles.wide, extra].filter(Boolean).join(' ');
}

export function Button({
  look = 'primary', wide = false, className, type = 'button', ...rest
}: Shared & ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button type={type} className={classes(look, wide, className)} {...rest} />;
}

export function ButtonLink({ look = 'primary', wide = false, className, ...rest }: Shared & LinkProps) {
  return <Link className={classes(look, wide, typeof className === 'string' ? className : undefined)} {...rest} />;
}
