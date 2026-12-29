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

async function signUp(user: ReturnType<typeof userEvent.setup>, email = 'sam@example.com') {
  await user.type(await screen.findByLabelText('Email'), email);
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
  it('lets a guest check the wedding email, try both outcomes and restart', async () => {
    const user = open('/');
    expect(await screen.findByRole('link', { name: 'Try the demo' })).toHaveAttribute('href', '/#demo');
    const notes = screen.getByRole('complementary', { name: 'Witness notes' });
    await press(user, 'Start the call');
    expect(notes).not.toHaveTextContent('4168');
    await press(user, 'Add the witness');
    expect(notes).toHaveTextContent('4168');
    await press(user, 'End the call');
    await press(user, 'Show private recap');
    expect(within(notes).getByText('4168').tagName).toBe('DEL');
    expect(notes).toHaveTextContent('4186');
    await press(user, 'Simulate Friday’s follow-up');
    await press(user, 'It just says “ride booked”');
    expect(notes).toHaveTextContent('Email: Partly kept');
    expect(notes).toHaveTextContent('4 pm Friday');
    expect(notes).toHaveTextContent('4186');
    await press(user, 'Try the other answer');
    expect(notes).toHaveTextContent('Email: Kept');
    await press(user, 'Restart');
    expect(notes).not.toHaveTextContent('4186');
    expect(screen.getByRole('button', { name: 'Start the call' })).toBeEnabled();
  });

  it('clears the guest notes and offers no callback if the company objects', async () => {
    const user = open('/');
    await press(user, 'Start the call');
    await press(user, 'Add the witness');
    await press(user, 'Have the company object');
    expect(screen.getByRole('complementary')).toHaveTextContent('deleted its notes');
    expect(screen.queryByText(/4168/)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /follow-up/ })).not.toBeInTheDocument();
  });

  it('switches stories without carrying over notes or a pending follow-up', async () => {
    const user = open('/');
    await press(user, 'Start the call');
    await press(user, 'Add the witness');
    await press(user, 'End the call');
    await press(user, 'Show private recap');
    await user.click(screen.getByRole('tab', { name: 'Insurance claim' }));
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Daniel');
    expect(screen.getByRole('complementary')).toHaveTextContent('Not on the call yet');
    expect(screen.queryByText('4186')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /follow-up/ })).not.toBeInTheDocument();
    await user.keyboard('{ArrowRight}');
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Maya');
    await user.keyboard('{Home}');
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Asha');
    expect(screen.getByRole('button', { name: 'Start the call' })).toBeEnabled();
  });

  it.each([
    ['insurance', 'Insurance claim', '5518', 'photos on Monday', 'They wrote, but didn’t decide', 'Claim response'],
    ['appointment', 'Doctor’s visit', '6372', 'Thursday at 10 am', 'It only says “waitlisted”', 'Slot offer'],
    ['refund', 'Store refund', '4792', '$129 to your card', 'Only $89 did', 'Refund'],
  ])('opens the shared %s demo and checks the specific outcome', async (id, label, ref, note, reply, result) => {
    const user = open(`/?story=${id}#demo`);
    expect(await screen.findByRole('tab', { name: label, selected: true })).toBeVisible();
    await press(user, 'Start the call');
    await press(user, 'Add the witness');
    const notes = screen.getByRole('complementary', { name: 'Witness notes' });
    expect(notes).toHaveTextContent(note);
    await press(user, 'End the call');
    await press(user, 'Show private recap');
    expect(notes).toHaveTextContent(ref);
    await press(user, id === 'appointment' ? 'Check the clinic’s text' : /Simulate .* follow-up/);
    await press(user, reply);
    expect(notes).toHaveTextContent(`${result}: Partly kept`);
    await press(user, 'Try the other answer');
    expect(notes).toHaveTextContent(`${result}: Kept`);
    if (id === 'appointment') expect(notes).toHaveTextContent('Reply YES by 3 pm Tuesday');
  });

  it('only simulates contacting the clinic after authorization and books only after Maya confirms', async () => {
    const user = open('/?story=appointment#demo');
    for (const action of ['Start the call', 'Add the witness', 'End the call', 'Show private recap',
      'Check the clinic’s text', 'It only says “waitlisted”', 'Review clinic follow-up', 'Not now']) {
      await press(user, action);
    }
    expect(screen.getByText('No appointment was booked.')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Join the call as Maya' })).not.toBeInTheDocument();
    await press(user, 'Review clinic follow-up');
    await press(user, 'Authorize availability check');
    const notes = screen.getByRole('complementary', { name: 'Witness notes' });
    expect(notes).toHaveTextContent('Not booked');
    expect(screen.queryByRole('button', { name: 'Confirm as Maya' })).not.toBeInTheDocument();
    await press(user, 'Join the call as Maya');
    expect(notes).toHaveTextContent('Not booked');
    await press(user, 'Confirm as Maya');
    expect(notes).toHaveTextContent('Booked by Maya · Thursday, 11:30 am');
  });

  it('goes from the landing page to a partly kept promise', async () => {
    const user = open('/?story=refund#demo');
    await user.click(await screen.findByRole('link', { name: 'Start a test call' }));
    await signUp(user);

    expect(await screen.findByRole('radio', { name: /Store refund/ })).toBeChecked();
    const consent = screen.getByRole('checkbox', { name: /Allow a simulated follow-up/ });
    expect(consent).not.toBeChecked();
    await user.click(consent);
    await press(user, 'Start the call');

    await press(user, 'Add the witness');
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

    await user.click(screen.getByRole('link', { name: 'Review promise details' }));
    const details = await screen.findByRole('article', { name: 'Promise details' });
    expect(within(details).getByText('I called you. You told me only $89 arrived.')).toBeInTheDocument();

    await user.click(within(details).getByRole('button', { name: 'Delete this promise' }));
    await user.click(await screen.findByRole('button', { name: 'Keep it' }));
    expect(details).toBeInTheDocument();

    await press(user, 'Kept (0)');
    expect(screen.getByText('No promises with this status')).toBeVisible();
    await press(user, 'Needs attention (1)');
    expect(screen.getByRole('article', { name: 'Promise details' })).toHaveTextContent('only $89 arrived');
    await user.click(screen.getByRole('link', { name: 'Call them again with this promise' }));
    expect(await screen.findByText(/Use the earlier reference/)).toHaveTextContent('4792');
    expect(screen.getByRole('checkbox', { name: /Allow a simulated follow-up/ })).not.toBeChecked();
  });

  it('carries the clinic story into setup and saves a promise without scheduling a callback', async () => {
    const user = open('/?story=appointment#demo');
    await user.click(await screen.findByRole('link', { name: 'Start a test call' }));
    await signUp(user, 'clinic@example.com');
    expect(await screen.findByRole('radio', { name: /Doctor’s visit/ }, { timeout: 3000 })).toBeChecked();
    await press(user, 'Start the call');
    await press(user, 'Add the witness');
    await press(user, '“What did you get?”');
    expect(screen.getByRole('region', { name: 'What the witness noted' })).toHaveTextContent('6372');
    await press(user, 'End call');
    await press(user, 'Private recap');
    expect(screen.getByText(/I heard you’ll get a text/)).toBeVisible();
    expect(await screen.findByRole('link', { name: 'See saved promise' })).toBeVisible();
    expect(screen.queryByRole('link', { name: /Skip ahead to the follow-up/ })).not.toBeInTheDocument();
  });

  it('lands a returning user on My promises', async () => {
    const user = open('/signup');
    await signUp(user, 'returning@example.com');
    await screen.findByRole('heading', { name: 'Start a test call' }, { timeout: 3000 });
    await user.click(screen.getByRole('link', { name: 'AI call witness' }));
    await press(user, 'Account');
    await press(user, 'Log out');
    await user.click(await screen.findByRole('link', { name: 'Log in' }));
    await user.type(await screen.findByLabelText('Email'), 'returning@example.com');
    await user.type(screen.getByLabelText('Password'), 'four quiet paper boats');
    await press(user, 'Log in');
    expect(await screen.findByRole('heading', { name: 'My promises' }, { timeout: 3000 })).toBeVisible();
    expect(screen.getByRole('link', { name: 'New call' })).toHaveAttribute('href', '/call/new');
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
