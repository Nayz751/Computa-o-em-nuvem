/** Cliente HTTP da API: base URL, token JWT e erros no formato {code, message} do contrato. */
import type { ErrorCode } from './types';

/**
 * Endereço da API. Pode ser absoluto (dev: http://localhost:8000) ou relativo à página
 * (produção: /api — o nginx da EC2 repassa para a API, então front e API ficam na mesma origem).
 */
export const API_URL = new URL(import.meta.env.VITE_API_URL ?? 'http://localhost:8000', window.location.origin).href.replace(/\/$/, '');

/** NETWORK: a API não respondeu (fora do ar, sem internet, CORS). */
export type ClientErrorCode = ErrorCode | 'NETWORK';

export class ApiError extends Error {
  constructor(message: string, readonly code: ClientErrorCode, readonly status: number) {
    super(message);
    this.name = 'ApiError';
  }
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : 'Algo deu errado. Tente novamente.';
}

// ---------------------------------------------------------------- token
const TOKEN_KEY = 'tracemark.token';
let token: string | null = localStorage.getItem(TOKEN_KEY);
let onUnauthorized: (() => void) | null = null;

export const session = {
  get token() {
    return token;
  },
  set(next: string | null) {
    token = next;
    if (next) localStorage.setItem(TOKEN_KEY, next);
    else localStorage.removeItem(TOKEN_KEY);
  },
  /** Chamado quando a API recusa o token (expirado/inválido): o AuthContext encerra a sessão. */
  onUnauthorized(handler: (() => void) | null) {
    onUnauthorized = handler;
  },
};

// ---------------------------------------------------------------- requisições
type Query = Record<string, string | number | boolean | undefined | null>;

interface RequestOptions {
  body?: unknown;
  query?: Query;
}

export async function request<T>(method: string, path: string, { body, query }: RequestOptions = {}): Promise<T> {
  const url = new URL(API_URL + path);
  Object.entries(query ?? {}).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') url.searchParams.set(key, String(value));
  });

  const headers: Record<string, string> = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const sentToken = token;
  if (sentToken) headers.Authorization = `Bearer ${sentToken}`;

  let response: Response;
  try {
    response = await fetch(url, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new ApiError('Não foi possível falar com o servidor. Verifique sua conexão e tente novamente.', 'NETWORK', 0);
  }

  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && sentToken) onUnauthorized?.();
    const message = typeof data?.message === 'string' ? data.message : 'Algo deu errado. Tente novamente.';
    const code = (typeof data?.code === 'string' ? data.code : 'UNKNOWN') as ClientErrorCode;
    throw new ApiError(message, code, response.status);
  }
  return data as T;
}
