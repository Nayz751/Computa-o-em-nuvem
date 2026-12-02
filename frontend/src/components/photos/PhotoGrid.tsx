import type { Photo } from '../../api';
import { EmptyState } from '../common/Feedback';
import { PhotoCard } from './PhotoCard';

interface Props {
  photos: Photo[];
  emptyTitle?: string;
  emptyText?: string;
}

export function PhotoGrid({ photos, emptyTitle = 'Nenhuma fotografia encontrada', emptyText }: Props) {
  if (photos.length === 0) {
    return <EmptyState title={emptyTitle} description={emptyText ?? 'Tente buscar por outro evento, cidade ou fotógrafo.'} />;
  }
  return (
    <div className="feed">
      {photos.map((photo) => <PhotoCard key={photo.id} photo={photo} />)}
    </div>
  );
}
