import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import { api, clearCsrfToken, getCsrfToken } from '../api/client';

export type Role = 'DONOR' | 'HOSPITAL' | 'ADMIN';

export type User = {
  id: string;
  email: string;
  role: Role;
  status: string;
  created_at: string | null;
  last_login_at: string | null;
};

type AuthContextValue = {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (input: {
    email: string;
    password: string;
    role: 'donor' | 'hospital';
  }) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const response = await api.get<{ user: User }>('/api/auth/me');
      setUser(response.data.user);
    } catch {
      // 401 simply means "not logged in". Any other failure is treated the
      // same way here; the page shows a login form and the action will
      // surface a real error message.
      setUser(null);
    }
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const response = await api.get<{ user: User }>('/api/auth/me');
        if (active) setUser(response.data.user);
      } catch {
        if (active) setUser(null);
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const response = await api.post<{ user: User }>('/api/auth/login', {
      email,
      password,
    });
    // The session changed, so the old CSRF token is no longer valid.
    clearCsrfToken();
    await getCsrfToken(true);
    setUser(response.data.user);
    return response.data.user;
  }, []);

  const register = useCallback(
    async (input: { email: string; password: string; role: 'donor' | 'hospital' }) => {
      await api.post('/api/auth/register', input);
    },
    [],
  );

  const logout = useCallback(async () => {
    try {
      await api.post('/api/auth/logout');
    } finally {
      clearCsrfToken();
      setUser(null);
    }
  }, []);

  const value = useMemo(
    () => ({ user, loading, login, register, logout, refresh }),
    [user, loading, login, register, logout, refresh],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used inside an AuthProvider.');
  }
  return context;
}
