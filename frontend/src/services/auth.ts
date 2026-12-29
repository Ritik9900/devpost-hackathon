/** What the app needs from an account service. Swap the implementation in `services/index.ts`. */
export interface User {
  id: string;
  email: string;
  /** Admins see the dashboard. Only the backend sets this. */
  isAdmin?: boolean;
}

export type AuthErrorCode = 'email-taken' | 'wrong-details' | 'insecure-page' | 'unavailable';

export class AuthError extends Error {
  readonly code: AuthErrorCode;

  constructor(code: AuthErrorCode) {
    super(code);
    this.name = 'AuthError';
    this.code = code;
  }
}

export interface AuthService {
  currentUser(): Promise<User | null>;
  signUp(email: string, password: string): Promise<User>;
  logIn(email: string, password: string): Promise<User>;
  logOut(): Promise<void>;
}

export function isEmail(value: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value.trim());
}
