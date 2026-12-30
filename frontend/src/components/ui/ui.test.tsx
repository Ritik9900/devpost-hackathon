import { useState } from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { formatShortDue } from '../../domain/dates';
import { AuthContext, type AuthState } from '../../state/authContext';
import { Header } from '../Header';
import { CodeInput } from './CodeInput';
import { Tabs } from './Tabs';
import { dateTime, relativeTime } from './time';

describe('time words', () => {
  const now = new Date(2027, 0, 7, 13, 0);

  it('says how far away a time is', () => {
    expect(relativeTime(new Date(2027, 0, 7, 13, 0, 20).toISOString(), now)).toBe('now');
    expect(relativeTime(new Date(2027, 0, 7, 12, 59, 40).toISOString(), now)).toBe('just now');
    expect(relativeTime(new Date(2027, 0, 7, 13, 4).toISOString(), now)).toBe('in 4 min.');
    expect(relativeTime(new Date(2027, 0, 7, 10, 0).toISOString(), now)).toBe('3 hr. ago');
    expect(relativeTime(new Date(2027, 0, 9, 13, 0).toISOString(), now)).toBe('in 2 days');
  });

  it('writes dates the same way as the rest of the site', () => {
    expect(dateTime(new Date(2027, 0, 8, 13, 0).toISOString())).toBe('Fri 8 Jan, 1 pm');
    expect(dateTime(new Date(2027, 0, 8, 12, 0).toISOString())).toBe('Fri 8 Jan, noon');
    expect(formatShortDue({ at: new Date(2027, 0, 8, 16, 30).toISOString(), hasTime: true })).toBe('Fri 8 Jan, 4.30 pm');
    expect(formatShortDue({ at: new Date(2027, 0, 8).toISOString(), hasTime: false })).toBe('Fri 8 Jan');
  });
});

function Code() {
  const [value, setValue] = useState('');
  return (
    <>
      <CodeInput label="Code" value={value} onChange={setValue} />
      <output>{value}</output>
    </>
  );
}

describe('CodeInput', () => {
  const box = (n: number) => screen.getByLabelText(`Digit ${n} of 6`);

  it('moves forward as you type and back with Backspace', async () => {
    const user = userEvent.setup();
    render(<Code />);
    await user.click(box(1));
    await user.keyboard('123');
    expect(screen.getByRole('status')).toHaveTextContent('123');
    expect(box(4)).toHaveFocus();
    await user.keyboard('{Backspace}');
    expect(screen.getByRole('status')).toHaveTextContent(/^12$/);
    expect(box(3)).toHaveFocus();
  });

  it('fills every box from a paste, ignoring spaces', async () => {
    const user = userEvent.setup();
    render(<Code />);
    await user.click(box(1));
    await user.paste('482 913');
    expect(screen.getByRole('status')).toHaveTextContent('482913');
  });

  it('never shifts later digits into new boxes', async () => {
    const user = userEvent.setup();
    render(<Code />);
    await user.click(box(1));
    await user.paste('482913');
    fireEvent.change(box(3), { target: { value: '' } });
    expect(screen.getByRole('status')).toHaveTextContent(/^48$/);
    // A digit typed into a later box lands in the first empty one.
    await user.click(box(6));
    await user.keyboard('7');
    expect(screen.getByRole('status')).toHaveTextContent(/^487$/);
  });
});

describe('Tabs', () => {
  const items = [
    { id: 'a', label: 'First' },
    { id: 'b', label: 'Second', count: 3 },
    { id: 'c', label: 'Third' },
  ] as const;

  it('moves with the arrow keys and wraps around', async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    render(<Tabs label="Views" items={[...items]} selected="a" onSelect={onSelect} idPrefix="t" />);
    const first = screen.getByRole('tab', { name: 'First' });
    expect(first).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('tab', { name: /Second/ })).toHaveAttribute('tabindex', '-1');
    first.focus();
    await user.keyboard('{ArrowLeft}');
    expect(onSelect).toHaveBeenLastCalledWith('c');
    await user.keyboard('{Home}');
    expect(onSelect).toHaveBeenLastCalledWith('a');
  });
});

describe('Header menu', () => {
  const auth: AuthState = { user: null, signUp: vi.fn(), logIn: vi.fn(), logOut: vi.fn() };

  function renderAt(path: string, state: AuthState = auth) {
    render(
      <MemoryRouter initialEntries={[path]}>
        <AuthContext value={state}>
          <Header />
        </AuthContext>
      </MemoryRouter>,
    );
  }

  it('opens the menu, and closes it once a link is followed', async () => {
    const user = userEvent.setup();
    renderAt('/guide');
    const menu = screen.getByRole('button', { name: 'Menu' });
    const nav = screen.getByRole('navigation', { name: 'Main' });
    expect(menu).toHaveAttribute('aria-expanded', 'false');
    await user.click(menu);
    expect(menu).toHaveAttribute('aria-expanded', 'true');
    expect(nav).toHaveAttribute('data-open', 'true');
    await user.click(screen.getByRole('link', { name: 'Technology' }));
    expect(menu).toHaveAttribute('aria-expanded', 'false');
    expect(nav).toHaveAttribute('data-open', 'false');
  });

  it('shows visitors no links that need an account', () => {
    renderAt('/guide');
    expect(screen.queryByRole('link', { name: 'My promises' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Account' })).not.toBeInTheDocument();
  });

  it('keeps log out in the account menu, which Escape closes', async () => {
    const user = userEvent.setup();
    const logOut = vi.fn();
    renderAt('/guide', { ...auth, user: { id: '1', email: 'sam@example.com' }, logOut });
    const account = screen.getByRole('button', { name: 'Account' });
    expect(screen.queryByRole('button', { name: 'Log out' })).not.toBeInTheDocument();
    await user.click(account);
    await user.keyboard('{Escape}');
    expect(account).toHaveAttribute('aria-expanded', 'false');
    expect(account).toHaveFocus();
    await user.click(account);
    await user.click(screen.getByRole('button', { name: 'Log out' }));
    expect(logOut).toHaveBeenCalledOnce();
  });
});
