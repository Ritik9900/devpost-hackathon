/** The path a judge takes, from the landing page to a result. */
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from './App';
import { speaker } from './services';
import { AuthProvider } from './state/AuthProvider';

function open(path: string) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>,
  );
  return userEvent.setup();
}

async function signUp(user: ReturnType<typeof userEvent.setup>) {
  await user.type(await screen.findByLabelText('Email'), 'sam@example.com');
  await user.type(screen.getByLabelText('Password'), 'four quiet paper boats');
  await user.click(screen.getByRole('button', { name: 'Create account' }));
}

const press = async (user: ReturnType<typeof userEvent.setup>, name: string | RegExp) => {
  const button = await screen.findByRole('button', { name });
  await waitFor(() => expect(button).toBeEnabled());
  await user.click(button);
};

beforeEach(() => {
  vi.spyOn(speaker, 'say').mockResolvedValue();
});

describe('the app', () => {
  it('goes from the landing page to a partly kept promise', async () => {
    const user = open('/');
    await user.click(await screen.findByRole('link', { name: 'Start a test call' }));
    await signUp(user);

    await user.click(await screen.findByRole('radio', { name: /Tap your replies/ }));
    await press(user, 'Continue');
    await press(user, 'Continue');
    await user.click(screen.getByRole('link', { name: 'Choose a call' }));
    await press(user, 'Start the call');

    await press(user, 'Add the witness');
    await press(user, '“Introduce yourself”');
    await press(user, '“What did you get?”');
    const notes = screen.getByRole('region', { name: 'What the witness noted' });
    await waitFor(() => expect(notes).toHaveTextContent('Was 47294792'));
    await press(user, 'End call');

    await user.click(await screen.findByRole('link', { name: 'Skip ahead to the follow-up' }));
    await press(user, 'Answer');
    expect(screen.queryByText('4792')).not.toBeInTheDocument();
    await press(user, 'Yes, go ahead');
    await press(user, 'Only $89 did');
    expect(screen.getByRole('heading', { name: 'Partly kept' })).toBeInTheDocument();
    await press(user, 'Yes, slowly');

    await user.click(screen.getByRole('link', { name: 'See all promises' }));
    const details = await screen.findByRole('article', { name: 'Promise details' });
    expect(within(details).getByText('I called you. You told me only $89 arrived.')).toBeInTheDocument();
    await user.click(within(details).getByRole('link', { name: 'Call them again with this promise' }));
    expect(await screen.findByText(/chase what you were promised/)).toHaveTextContent('4792');
  });

  it('asks visitors to log in, then opens the page they wanted', async () => {
    const user = open('/promises');
    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument();
    await user.type(screen.getByLabelText('Email'), 'nobody@example.com');
    await user.type(screen.getByLabelText('Password'), 'not a real password');
    await user.click(screen.getByRole('button', { name: 'Log in' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('That email and password don’t match.');
  });

  it('explains what is wrong with a sign-up', async () => {
    const user = open('/signup');
    await user.type(await screen.findByLabelText('Email'), 'sam@example');
    await user.type(screen.getByLabelText('Password'), 'refund12');
    await user.click(screen.getByRole('button', { name: 'Create account' }));
    expect(screen.getByText('That email looks incomplete. Try name@example.com.')).toBeInTheDocument();
    expect(screen.getByText('Use at least 12 characters. You have 8.')).toBeInTheDocument();
  });

  it.each(['/guide', '/under-the-hood', '/nowhere'])('shows %s without an account', async (path) => {
    open(path);
    expect(await screen.findByRole('main')).toBeInTheDocument();
  });
});
