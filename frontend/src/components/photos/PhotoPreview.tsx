import { useEffect, useState } from 'react';
import type { Photo } from '../../api';
import { cx } from '../../utils/cx';
import { toneFor } from '../../utils/photo';

interface Props {
  photo: Pick<Photo, 'id' | 'title' | 'imageUrl' | 'isOwner'>;
  size?: 'card' | 'detail' | 'thumb';
}

/**
 * Exibe a imagem da foto pela URL pré-assinada que a API escolheu para quem está vendo
 * (original para o dono, marca d'água para os demais). Sem imagem disponível — foto ainda não enviada
 * ao S3, ou URL expirada — mostra um placeholder.
 */
export function PhotoPreview({ photo, size = 'card' }: Props) {
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [photo.imageUrl]);
  const title = photo.title ?? 'Fotografia';
  const showImage = photo.imageUrl && !failed;

  return (
    <div className={cx('photo-preview', `photo-preview--${toneFor(photo.id)}`, `photo-preview--${size}`)}>
      {showImage ? (
        <img
          src={photo.imageUrl!}
          alt={`${photo.isOwner ? 'Foto original' : 'Prévia com marca d’água'}: ${title}`}
          loading="lazy"
          onError={() => setFailed(true)}
        />
      ) : (
        <div className="photo-preview__backdrop" role="img" aria-label={`Prévia indisponível: ${title}`}>
          <span className="photo-preview__runner photo-preview__runner--a" />
          <span className="photo-preview__runner photo-preview__runner--b" />
          <span className="photo-preview__runner photo-preview__runner--c" />
          {size !== 'thumb' && <span className="photo-preview__label">TRACEMARK / FOTO DE PROVA</span>}
        </div>
      )}
    </div>
  );
}
