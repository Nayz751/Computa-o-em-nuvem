/**
 * Tempo real: mantém uma conexão com o WebSocket /ws (com o token, se houver sessão) e distribui as mensagens.
 *
 * Também guarda as notificações do fotógrafo nesta sessão (foto publicada / falha no processamento),
 * exibidas no sino do cabeçalho. Elas não ficam salvas na API: ao recarregar a página, a lista recomeça.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import type { RealtimeMessage } from '../api';
import { RealtimeConnection } from '../api/realtime';
import { useAuth } from './AuthContext';
import { useToast } from './ToastContext';

export interface Notification {
  id: string;
  photoId: string;
  kind: 'published' | 'error';
  message: string;
  isRead: boolean;
  createdAt: string;
}

type Listener = (message: RealtimeMessage) => void;

interface RealtimeContextValue {
  subscribe: (listener: Listener) => () => void;
  notifications: Notification[];
  markAsRead: (id: string) => void;
}

const RealtimeContext = createContext<RealtimeContextValue | null>(null);

export function RealtimeProvider({ children }: { children: ReactNode }) {
  const { token, currentUser } = useAuth();
  const { notify } = useToast();
  const listeners = useRef(new Set<Listener>());
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const userId = currentUser?.id;

  // uma conexão por sessão: troca de usuário → reconecta com o novo token
  useEffect(() => {
    const connection = new RealtimeConnection(token);
    connection.subscribe((message) => listeners.current.forEach((listener) => listener(message)));
    connection.connect();
    return () => connection.close();
  }, [token]);

  useEffect(() => setNotifications([]), [userId]);

  // notificações do dono da foto
  useEffect(() => {
    if (!userId) return undefined;
    const onMessage: Listener = (message) => {
      if (message.data.ownerId !== userId || message.type === 'photo.deleted') return;
      const published = message.type === 'photo.published';
      const text = published
        ? 'Sua foto foi publicada no mural.'
        : 'Não foi possível processar uma das suas fotos.';
      notify(published ? 'success' : 'error', text);
      setNotifications((list) => [
        {
          id: `${message.type}-${message.data.photoId}-${Date.now()}`,
          photoId: message.data.photoId,
          kind: published ? 'published' : 'error',
          message: text,
          isRead: false,
          createdAt: new Date().toISOString(),
        },
        ...list,
      ]);
    };
    listeners.current.add(onMessage);
    return () => {
      listeners.current.delete(onMessage);
    };
  }, [userId, notify]);

  const subscribe = useCallback((listener: Listener) => {
    listeners.current.add(listener);
    return () => {
      listeners.current.delete(listener);
    };
  }, []);

  const markAsRead = useCallback((id: string) => {
    setNotifications((list) => list.map((n) => (n.id === id ? { ...n, isRead: true } : n)));
  }, []);

  const value = useMemo(() => ({ subscribe, notifications, markAsRead }), [subscribe, notifications, markAsRead]);
  return <RealtimeContext.Provider value={value}>{children}</RealtimeContext.Provider>;
}

export function useRealtimeContext(): RealtimeContextValue {
  const ctx = useContext(RealtimeContext);
  if (!ctx) throw new Error('useRealtimeContext deve ser usado dentro de <RealtimeProvider>.');
  return ctx;
}

/** Recebe as mensagens do WebSocket enquanto o componente estiver montado. */
export function useRealtime(handler: Listener): void {
  const { subscribe } = useRealtimeContext();
  const latest = useRef(handler);
  latest.current = handler;
  useEffect(() => subscribe((message) => latest.current(message)), [subscribe]);
}
