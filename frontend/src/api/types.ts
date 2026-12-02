/**
 * Tipos do contrato com a API (backend/ec2-api/CONTRACT.md).
 *
 * Gerados de backend/ec2-api/openapi.json em ./schema.d.ts — NÃO declare à mão um formato que a API devolve.
 * Depois de mudar a API: `npm run api:types`.
 */
import type { components } from './schema';

type Schemas = components['schemas'];

export type User = Schemas['UserOut'];
export type UserRole = Schemas['UserRole'];
export type UserSummary = Schemas['UserSummary'];
export type AuthResponse = Schemas['AuthResponse'];
export type RegisterRequest = Schemas['RegisterRequest'];
export type LoginRequest = Schemas['LoginRequest'];
export type UpdateProfileRequest = Schemas['UpdateProfileRequest'];

export type Photo = Schemas['PhotoOut'];
export type PhotoStatus = Schemas['PhotoStatus'];
export type CreatePhotosRequest = Schemas['CreatePhotosRequest'];
export type CreatePhotosResponse = Schemas['CreatePhotosResponse'];
export type PhotoUpload = Schemas['PhotoUpload'];
export type UploadFileInfo = Schemas['UploadFile'];
export type UpdatePhotoRequest = Schemas['UpdatePhotoRequest'];

export type Event = Schemas['EventOut'];
export type EventSummary = Schemas['EventSummary'];

export type Comment = Schemas['CommentOut'];

export type ErrorCode = Schemas['ErrorCode'];

/** Mensagens do WebSocket /ws (não aparecem no OpenAPI; ver CONTRACT.md). */
export type RealtimeMessage =
  | { type: 'photo.published'; data: { photoId: string; ownerId: string; status: 'PUBLICAVEL' } }
  | { type: 'photo.error'; data: { photoId: string; ownerId: string; status: 'ERRO' } }
  | { type: 'photo.deleted'; data: { photoId: string; ownerId: string } };
