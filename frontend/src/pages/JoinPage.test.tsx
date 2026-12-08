import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { FakeApi } from '../mocks/fakeApi';
import { renderApp } from '../test/renderApp';

const PASSWORD = 'test-only-password-1';

function fakeWithNewcomer(options: { signedIn: boolean }) {
  const fake = new FakeApi({ signedIn: false });
  const newcomer = fake.addUser({
    email: 'riley@example.test',
    displayName: 'Riley',
    password: PASSWORD,
  });
  if (options.signedIn) {
    fake.sessionUserId = newcomer.id;
  }
  return { fake, team: fake.personas!.team };
}

describe('join by invite link', () => {
  it('asks a visitor to log in first, comes back, and joins after one tap', async () => {
    const { fake, team } = fakeWithNewcomer({ signedIn: false });
    const invite = fake.addInvite(team.id);
    const { user } = renderApp(`/join/${invite.code}`, fake);

    expect(
      await screen.findByText("Log in or create an account to join your teammate's team."),
    ).toBeInTheDocument();
    await user.type(screen.getByLabelText('Email'), 'riley@example.test');
    await user.type(screen.getByLabelText('Password'), PASSWORD);
    await user.click(screen.getByRole('button', { name: 'Log in' }));

    await user.click(await screen.findByRole('button', { name: 'Join team' }));
    expect(await screen.findByText('You joined Weekly Movers.')).toBeInTheDocument();
    expect(team.members.size).toBe(4);

    await user.click(screen.getByRole('link', { name: 'Open the timeline' }));
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Weekly Movers' }),
    ).toBeInTheDocument();
  });

  it('explains an expired link (410) and does not offer to join again', async () => {
    const { fake, team } = fakeWithNewcomer({ signedIn: true });
    const expired = fake.addInvite(team.id, new Date(Date.now() - 1000));
    const { user } = renderApp(`/join/${expired.code}`, fake);

    await user.click(await screen.findByRole('button', { name: 'Join team' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'This invite has expired. Ask for a new link.',
    );
    expect(screen.queryByRole('button', { name: 'Join team' })).not.toBeInTheDocument();
  });

  it('says so when the team already has 8 members (409)', async () => {
    const { fake, team } = fakeWithNewcomer({ signedIn: true });
    for (const name of ['Ari', 'Bo', 'Cy', 'Dee', 'Eli']) {
      team.members.set(
        fake.addUser({ email: `${name}@example.test`, displayName: name }).id,
        'MEMBER',
      );
    }
    const invite = fake.addInvite(team.id);
    const { user } = renderApp(`/join/${invite.code}`, fake);

    await user.click(await screen.findByRole('button', { name: 'Join team' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('This team is full (8 members).');
  });

  it('tells a member who is already in the team, without using the link', async () => {
    const fake = new FakeApi(); // logged in as Alex, the owner
    const invite = fake.addInvite(fake.personas!.team.id);
    const { user } = renderApp(`/join/${invite.code}`, fake);

    await user.click(await screen.findByRole('button', { name: 'Join team' }));

    expect(
      await screen.findByText('You are already a member of Weekly Movers.'),
    ).toBeInTheDocument();
    expect(invite.usedBy).toBeNull();
  });
});
