import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { auth } from '../services';
import type { User } from '../services/auth';
import { AuthContext, type AuthState } from './authContext';

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null | undefined>(undefined);

  useEffect(() => {
    let current = true;
    auth
      .currentUser()
      .catch(() => null)
      .then((found) => {
        if (current) setUser(found);
      });
    return () => {
      current = false;
    };
  }, []);

  const value = useMemo<AuthState>(
    () => ({
      user,
      signUp: async (email, password) => setUser(await auth.signUp(email, password)),
      logIn: async (email, password) => setUser(await auth.logIn(email, password)),
      logOut: async () => {
        await auth.logOut();
        setUser(null);
      },
    }),
    [user],
  );

  return <AuthContext value={value}>{children}</AuthContext>;
}
