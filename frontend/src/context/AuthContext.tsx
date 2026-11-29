/** Sessão do usuário: token JWT (localStorage) + usuário restaurado por GET /auth/me ao abrir o app. */
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { authApi, session, usersApi, type RegisterRequest, type UpdateProfileRequest, type User } from '../api';

interface AuthContextValue {
  currentUser: User | null;
  token: string | null;
  /** true enquanto a sessão salva está sendo restaurada (evita piscar a tela de login). */
  restoring: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (input: RegisterRequest) => Promise<User>;
  logout: () => void;
  updateProfile: (input: UpdateProfileRequest) => Promise<User>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [currentUser, setCurrentUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(session.token);
  const [restoring, setRestoring] = useState(Boolean(session.token));

  const logout = useCallback(() => {
    session.set(null);
    setToken(null);
    setCurrentUser(null);
  }, []);

  // token expirado ou inválido em qualquer chamada → encerra a sessão
  useEffect(() => {
    session.onUnauthorized(logout);
    return () => session.onUnauthorized(null);
  }, [logout]);

  useEffect(() => {
    if (!session.token) return;
    authApi
      .me()
      .then(setCurrentUser)
      .catch(() => logout())
      .finally(() => setRestoring(false));
  }, [logout]);

  const start = useCallback((auth: { token: string; user: User }) => {
    session.set(auth.token);
    setToken(auth.token);
    setCurrentUser(auth.user);
    return auth.user;
  }, []);

  const login = useCallback(async (email: string, password: string) => start(await authApi.login({ email, password })), [start]);
  const register = useCallback(async (input: RegisterRequest) => start(await authApi.register(input)), [start]);
  const updateProfile = useCallback(async (input: UpdateProfileRequest) => {
    const user = await usersApi.updateMe(input);
    setCurrentUser(user);
    return user;
  }, []);

  const value = useMemo(
    () => ({ currentUser, token, restoring, login, register, logout, updateProfile }),
    [currentUser, token, restoring, login, register, logout, updateProfile],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth deve ser usado dentro de <AuthProvider>.');
  return ctx;
}
