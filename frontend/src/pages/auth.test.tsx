import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import type { RegisterRequest } from '../api/types';
import { FakeApi } from '../mocks/fakeApi';
import { renderApp } from '../test/renderApp';

// Test-only values for the in-memory fake; they exist nowhere else.
const PASSWORD = 'test-only-password-1';

describe('register and log in', () => {
  it('sends a visitor without a session to the log-in screen', async () => {
    renderApp('/', new FakeApi({ signedIn: false }));

    expect(await screen.findByRole('heading', { level: 1, name: 'Log in' })).toBeInTheDocument();
  });

  it('checks the form before sending, then registers with the phone time zone', async () => {
    const { user, fake } = renderApp('/register', new FakeApi({ signedIn: false }));

    await user.click(await screen.findByRole('button', { name: 'Create account' }));
    expect(screen.getByText('Enter the name your teammates will see.')).toBeInTheDocument();
    expect(screen.getByText('Enter a valid email address.')).toBeInTheDocument();
    expect(screen.getByText('Use at least 10 characters.')).toBeInTheDocument();
    expect(screen.getByLabelText('Your name')).toHaveFocus();
    expect(fake.log.some((request) => request.path === '/v1/auth/register')).toBe(false);

    await user.type(screen.getByLabelText('Your name'), 'Riley');
    await user.type(screen.getByLabelText('Email'), 'riley@example.test');
    await user.type(screen.getByLabelText('Password'), PASSWORD);
    await user.click(screen.getByRole('button', { name: 'Create account' }));

    // A new account has no team yet.
    expect(await screen.findByRole('heading', { name: 'Start your team' })).toBeInTheDocument();
    const sent = fake.log.find((request) => request.path === '/v1/auth/register')!
      .json as RegisterRequest;
    expect(sent).toEqual({
      displayName: 'Riley',
      email: 'riley@example.test',
      password: PASSWORD,
      timeZone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    });
  });

  it('shows the API message when the email is already registered (409)', async () => {
    const fake = new FakeApi({ signedIn: false });
    const { user } = renderApp('/register', fake);

    await user.type(await screen.findByLabelText('Your name'), 'Someone');
    await user.type(screen.getByLabelText('Email'), 'alex@example.test');
    await user.type(screen.getByLabelText('Password'), PASSWORD);
    await user.click(screen.getByRole('button', { name: 'Create account' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'An account with this email already exists.',
    );
  });

  it('gives one message for a wrong password, then logs in with the right one', async () => {
    const fake = new FakeApi({ signedIn: false });
    fake.addUser({ email: 'riley@example.test', displayName: 'Riley', password: PASSWORD });
    const { user } = renderApp('/login', fake);

    await user.type(await screen.findByLabelText('Email'), 'riley@example.test');
    await user.type(screen.getByLabelText('Password'), 'not-the-password');
    await user.click(screen.getByRole('button', { name: 'Log in' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Email or password is incorrect.');

    await user.clear(screen.getByLabelText('Password'));
    await user.type(screen.getByLabelText('Password'), PASSWORD);
    await user.click(screen.getByRole('button', { name: 'Log in' }));

    expect(await screen.findByRole('heading', { name: 'Start your team' })).toBeInTheDocument();
  });

  it('creates a team from the start screen', async () => {
    const fake = new FakeApi({ signedIn: false });
    const riley = fake.addUser({ email: 'riley@example.test', displayName: 'Riley' });
    fake.sessionUserId = riley.id;
    const { user } = renderApp('/', fake);

    await user.click(await screen.findByRole('button', { name: 'Create team' }));
    expect(screen.getByText('Give the team a name.')).toBeInTheDocument();

    await user.type(screen.getByLabelText('Team name'), 'Morning Crew');
    await user.click(screen.getByRole('button', { name: 'Create team' }));

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Morning Crew' }),
    ).toBeInTheDocument();
  });
});
