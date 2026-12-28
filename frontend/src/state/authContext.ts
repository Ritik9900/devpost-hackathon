import { createContext, use } from 'react';
import type { User } from '../services/auth';

export interface AuthState {
  /** undefined while the session is being checked. */
  user: User | null | undefined;
  signUp: (email: string, password: string) => Promise<void>;
  logIn: (email: string, password: string) => Promise<void>;
  logOut: () => Promise<void>;
}

export const AuthContext = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const value = use(AuthContext);
  if (!value) throw new Error('useAuth needs an AuthProvider above it');
  return value;
}
