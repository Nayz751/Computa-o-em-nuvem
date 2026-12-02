import type { ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import type { UserRole } from '../api';
import { useAuth } from '../context/AuthContext';
import { Spinner } from '../components/common/Feedback';
import { ForbiddenPage } from '../pages/NotFoundPage';

interface AuthState { from?: string }

/** Bloqueia visitantes e perfis sem permissão. A API valida as mesmas regras em cada rota. */
export function ProtectedRoute({ role, children }: { role?: UserRole; children: ReactNode }) {
  const { currentUser, restoring } = useAuth();
  const location = useLocation();
  if (restoring) return <Spinner label="Carregando sua sessão…" />;
  if (!currentUser) {
    return <Navigate to="/entrar" replace state={{ from: `${location.pathname}${location.search}` } satisfies AuthState} />;
  }
  if (role && currentUser.role !== role) return <ForbiddenPage />;
  return <>{children}</>;
}

/** Login/cadastro: quem já está logado volta para a página de origem ou para a sua área. */
export function GuestRoute({ children }: { children: ReactNode }) {
  const { currentUser, restoring } = useAuth();
  const location = useLocation();
  if (restoring) return <Spinner label="Carregando sua sessão…" />;
  if (currentUser) {
    const { from } = (location.state ?? {}) as AuthState;
    const fallback = currentUser.role === 'FOTOGRAFO' ? '/admin/fotos' : '/';
    return <Navigate to={from ?? fallback} replace />;
  }
  return <>{children}</>;
}
