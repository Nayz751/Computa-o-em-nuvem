import { Link } from 'react-router-dom';
import type { Photo } from '../../api';
import { formatDate, formatPrice } from '../../utils/format';
import { StatusPill } from '../common/StatusPill';
import { PhotoPreview } from './PhotoPreview';

const initials = (name: string) =>
  name.split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]).join('').toUpperCase();

export function PhotoCard({ photo }: { photo: Photo }) {
  const { event, photographer } = photo;
  return (
    <article className="photo-card">
      <Link to={`/foto/${photo.id}`} className="photo-card__media" aria-label={`Ver detalhes de ${photo.title ?? event.name}`}>
        <PhotoPreview photo={photo} />
        <span className="photo-card__by">
          <span className="photo-card__avatar" aria-hidden="true">{initials(photographer.name)}</span>
          <span className="photo-card__who">
            <span className="photo-card__name">{photographer.name}</span>
          </span>
        </span>
      </Link>
      <div className="photo-card__body">
        <h3 className="photo-card__title">{event.name}</h3>
        <p className="photo-card__meta">{event.city} • {formatDate(event.date)}</p>
        <div className="photo-card__foot">
          <span className="photo-card__price">{formatPrice(photo.price)}</span>
        </div>
        {photo.isOwner && photo.status !== 'PUBLICAVEL' && <StatusPill status={photo.status} />}
        <Link to={`/foto/${photo.id}`} className="photo-card__link">Ver detalhes</Link>
      </div>
    </article>
  );
}
