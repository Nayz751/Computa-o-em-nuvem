/** Uma função por rota da API (ver backend/ec2-api/CONTRACT.md). */
import { ApiError, request } from './client';
import type {
  AuthResponse,
  Comment,
  CreatePhotosRequest,
  CreatePhotosResponse,
  EventSummary,
  LoginRequest,
  Photo,
  RegisterRequest,
  UpdatePhotoRequest,
  UpdateProfileRequest,
  User,
} from './types';

export * from './types';
export { API_URL, ApiError, errorMessage, session } from './client';

export const authApi = {
  register: (body: RegisterRequest) => request<AuthResponse>('POST', '/auth/register', { body }),
  login: (body: LoginRequest) => request<AuthResponse>('POST', '/auth/login', { body }),
  me: () => request<User>('GET', '/auth/me'),
};

export const usersApi = {
  updateMe: (body: UpdateProfileRequest) => request<User>('PATCH', '/users/me', { body }),
};

export interface PhotoFilters {
  q?: string;
  eventId?: string;
  mine?: boolean;
  limit?: number;
  offset?: number;
}

export const photosApi = {
  list: (filters: PhotoFilters = {}) => request<Photo[]>('GET', '/photos', { query: { ...filters } }),
  get: (id: string) => request<Photo>('GET', `/photos/${id}`),
  create: (body: CreatePhotosRequest) => request<CreatePhotosResponse>('POST', '/photos', { body }),
  update: (id: string, body: UpdatePhotoRequest) => request<Photo>('PATCH', `/photos/${id}`, { body }),
  remove: (id: string) => request<void>('DELETE', `/photos/${id}`),
};

export const commentsApi = {
  list: (photoId: string) => request<Comment[]>('GET', `/photos/${photoId}/comments`),
  create: (photoId: string, body: string) => request<Comment>('POST', `/photos/${photoId}/comments`, { body: { body } }),
};

export const eventsApi = {
  mine: () => request<EventSummary[]>('GET', '/events/mine'),
};

/**
 * Segunda etapa do upload: PUT do arquivo direto no S3, na URL pré-assinada devolvida por POST /photos.
 * O Content-Type precisa ser exatamente o devolvido pela API, senão o S3 responde 403.
 */
export async function uploadToS3(uploadUrl: string, file: File, contentType: string): Promise<void> {
  let response: Response;
  try {
    response = await fetch(uploadUrl, { method: 'PUT', headers: { 'Content-Type': contentType }, body: file });
  } catch {
    throw new ApiError(`Falha de rede ao enviar "${file.name}".`, 'NETWORK', 0);
  }
  if (!response.ok) throw new ApiError(`O armazenamento recusou "${file.name}" (HTTP ${response.status}).`, 'UNKNOWN', response.status);
}
