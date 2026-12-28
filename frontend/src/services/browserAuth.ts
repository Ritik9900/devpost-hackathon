/**
 * Accounts kept in this browser only, so the app can be tried before the backend has accounts.
 * It is not real security: anyone using this browser can read its storage. Passwords are still
 * hashed, so a reused password never sits here in plain text.
 */
import { AuthError, type AuthService, type User } from './auth';
import { newId, readStored, removeStored, writeStored } from './storage';

const ROUNDS = 600_000;
const ACCOUNTS = 'accounts';
const SESSION = 'session';

interface Account extends User {
  salt: string;
  hash: string;
}

const toHex = (bytes: Uint8Array) =>
  Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('');

const fromHex = (hex: string) =>
  Uint8Array.from(hex.match(/../g) ?? [], (pair) => Number.parseInt(pair, 16));

async function hashPassword(password: string, salt: string): Promise<string> {
  // Browsers offer this only over HTTPS and on localhost.
  if (!crypto.subtle) throw new AuthError('insecure-page');
  const key = await crypto.subtle.importKey(
    'raw',
    new TextEncoder().encode(password),
    'PBKDF2',
    false,
    ['deriveBits'],
  );
  const bits = await crypto.subtle.deriveBits(
    { name: 'PBKDF2', hash: 'SHA-256', salt: fromHex(salt), iterations: ROUNDS },
    key,
    256,
  );
  return toHex(new Uint8Array(bits));
}

function isAccount(value: unknown): value is Account {
  if (typeof value !== 'object' || value === null) return false;
  const account = value as Record<string, unknown>;
  return ['id', 'email', 'salt', 'hash'].every((key) => typeof account[key] === 'string');
}

function accounts(): Account[] {
  const stored = readStored(ACCOUNTS);
  return Array.isArray(stored) ? stored.filter(isAccount) : [];
}

const publicUser = ({ id, email }: Account): User => ({ id, email });
const normalise = (email: string) => email.trim().toLowerCase();

export class BrowserAuth implements AuthService {
  async currentUser(): Promise<User | null> {
    const id = readStored(SESSION);
    const account = accounts().find((item) => item.id === id);
    return account ? publicUser(account) : null;
  }

  async signUp(email: string, password: string): Promise<User> {
    const address = normalise(email);
    if (accounts().some((item) => item.email === address)) throw new AuthError('email-taken');
    const salt = toHex(crypto.getRandomValues(new Uint8Array(16)));
    const account: Account = {
      id: newId(),
      email: address,
      salt,
      hash: await hashPassword(password, salt),
    };
    if (!writeStored(ACCOUNTS, [...accounts(), account]) || !writeStored(SESSION, account.id)) {
      throw new AuthError('unavailable');
    }
    return publicUser(account);
  }

  async logIn(email: string, password: string): Promise<User> {
    const account = accounts().find((item) => item.email === normalise(email));
    // Hash even when the email is unknown, so both failures take the same time.
    const hash = await hashPassword(password, account?.salt ?? '00'.repeat(16));
    if (!account || hash !== account.hash) throw new AuthError('wrong-details');
    if (!writeStored(SESSION, account.id)) throw new AuthError('unavailable');
    return publicUser(account);
  }

  async logOut(): Promise<void> {
    removeStored(SESSION);
  }
}
