import { AuthError, type AuthErrorCode } from '../../services/auth';

const MESSAGES: Record<AuthErrorCode, string> = {
  // Never say which of the two was wrong: that would reveal who has an account.
  'wrong-details': 'That email and password don’t match. Check both and try again.',
  'email-taken': 'This email already has an account.',
  'insecure-page': 'Accounts need a secure page. Open this site over HTTPS or on localhost.',
  unavailable: 'Your browser won’t let this site save anything. Leave private browsing and try again.',
};

export function authMessage(error: unknown): string {
  return error instanceof AuthError ? MESSAGES[error.code] : 'Something went wrong. Please try again.';
}
