import type { PhotoStatus } from '../api';

export const PHOTO_STATUS_LABEL: Record<PhotoStatus, string> = {
  PENDENTE: 'Em processamento',
  PUBLICAVEL: 'Publicada',
  ERRO: 'Erro',
};

/** Classe CSS do status (styles/components.css). */
export const PHOTO_STATUS_CLASS: Record<PhotoStatus, string> = {
  PENDENTE: 'processing',
  PUBLICAVEL: 'publishable',
  ERRO: 'error',
};

export type Tone = 'orange' | 'blue' | 'yellow';
const TONES: Tone[] = ['orange', 'blue', 'yellow'];

/** Cor do placeholder, estável para a mesma foto. */
export function toneFor(id: string): Tone {
  let hash = 0;
  for (const char of id) hash = (hash * 31 + char.charCodeAt(0)) >>> 0;
  return TONES[hash % TONES.length];
}

// Limites iguais aos da API e da Lambda (backend/ec2-api/CONTRACT.md)
export const ACCEPTED_TYPES = ['image/jpeg', 'image/png'] as const;
export type AcceptedType = (typeof ACCEPTED_TYPES)[number];
export const MAX_FILES = 30;
export const MAX_FILE_MB = 10;

/** Content-Type aceito pela API para o arquivo, ou null se o formato não é permitido. */
export function contentTypeOf(file: File): AcceptedType | null {
  if ((ACCEPTED_TYPES as readonly string[]).includes(file.type)) return file.type as AcceptedType;
  if (/\.jpe?g$/i.test(file.name)) return 'image/jpeg';
  if (/\.png$/i.test(file.name)) return 'image/png';
  return null;
}

/** Valida formato e tamanho; devolve as mensagens de erro (vazio = ok). */
export function validateFile(file: File): string | null {
  if (!contentTypeOf(file)) return `"${file.name}": formato inválido. Use JPG, JPEG ou PNG.`;
  if (file.size > MAX_FILE_MB * 1024 * 1024) return `"${file.name}": acima de ${MAX_FILE_MB} MB.`;
  return null;
}

export const fingerprintOf = (file: File) => `${file.name}:${file.size}:${file.lastModified}`;
