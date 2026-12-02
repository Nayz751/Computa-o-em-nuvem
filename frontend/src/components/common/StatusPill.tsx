import type { PhotoStatus } from '../../api';
import { PHOTO_STATUS_CLASS, PHOTO_STATUS_LABEL } from '../../utils/photo';

export function StatusPill({ status }: { status: PhotoStatus }) {
  return <span className={`pill pill--status pill--${PHOTO_STATUS_CLASS[status]}`}>{PHOTO_STATUS_LABEL[status]}</span>;
}
