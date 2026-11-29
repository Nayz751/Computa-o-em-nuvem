/**
 * Conexão com o WebSocket /ws da API (mural em tempo real).
 * Reconecta sozinha com espera crescente e manda "ping" periódico para manter a conexão viva.
 */
import { API_URL } from './client';
import type { RealtimeMessage } from './types';

type Listener = (message: RealtimeMessage) => void;

const WS_URL = API_URL.replace(/^http/, 'ws') + '/ws';
const PING_MS = 25_000;
const MAX_RETRY_MS = 30_000;

export class RealtimeConnection {
  private socket: WebSocket | null = null;
  private listeners = new Set<Listener>();
  private retryMs = 1_000;
  private retryTimer: number | undefined;
  private pingTimer: number | undefined;
  private closed = false;

  constructor(private readonly token: string | null) {}

  connect(): void {
    this.closed = false;
    const url = this.token ? `${WS_URL}?token=${encodeURIComponent(this.token)}` : WS_URL;
    const socket = new WebSocket(url);
    this.socket = socket;

    socket.onopen = () => {
      this.retryMs = 1_000;
      this.pingTimer = window.setInterval(() => socket.readyState === WebSocket.OPEN && socket.send('ping'), PING_MS);
    };
    socket.onmessage = (event) => {
      try {
        const message = JSON.parse(event.data) as RealtimeMessage;
        this.listeners.forEach((listener) => listener(message));
      } catch {
        /* mensagem desconhecida: ignora */
      }
    };
    socket.onclose = (event) => {
      window.clearInterval(this.pingTimer);
      // 1008 = token recusado: reconectar não adianta (o AuthContext encerra a sessão pela API REST)
      if (this.closed || event.code === 1008) return;
      this.retryTimer = window.setTimeout(() => this.connect(), this.retryMs);
      this.retryMs = Math.min(this.retryMs * 2, MAX_RETRY_MS);
    };
  }

  subscribe(listener: Listener): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  close(): void {
    this.closed = true;
    window.clearTimeout(this.retryTimer);
    window.clearInterval(this.pingTimer);
    this.socket?.close();
    this.listeners.clear();
  }
}
