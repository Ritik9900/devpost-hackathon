/** Accounts on the backend: Argon2id hashes, an HttpOnly session cookie and rate limits. */
import { ApiError, request } from './api';
import { AuthError, type AuthService, type User } from './auth';

interface UserReply {
  user: User;
}

function toAuthError(error: unknown): AuthError {
  if (error instanceof ApiError && (error.code === 'email-taken' || error.code === 'wrong-details')) {
    return new AuthError(error.code);
  }
  return new AuthError('unavailable');
}

export class ServerAuth implements AuthService {
  async currentUser(): Promise<User | null> {
    try {
      return (await request<UserReply>('/auth/me')).user;
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) return null;
      throw error;
    }
  }

  async signUp(email: string, password: string): Promise<User> {
    try {
      return (await request<UserReply>('/auth/signup', { method: 'POST', body: { email, password } })).user;
    } catch (error) {
      throw toAuthError(error);
    }
  }

  async logIn(email: string, password: string): Promise<User> {
    try {
      return (await request<UserReply>('/auth/login', { method: 'POST', body: { email, password } })).user;
    } catch (error) {
      throw toAuthError(error);
    }
  }

  async logOut(): Promise<void> {
    await request<void>('/auth/logout', { method: 'POST' });
  }
}
