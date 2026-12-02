import { useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { errorMessage, eventsApi, photosApi, type Photo } from '../api';
import { useRealtime } from '../context/RealtimeContext';
import { useToast } from '../context/ToastContext';
import { useApi } from '../hooks/useApi';
import { PageLayout } from '../components/layout/PageLayout';
import { PageIntro } from '../components/common/PageIntro';
import { AdminNav } from '../components/layout/AdminNav';
import { Alert, EmptyState, Spinner } from '../components/common/Feedback';
import { Button, ButtonLink } from '../components/common/Button';
import { ConfirmModal } from '../components/common/Modal';
import { StatusPill } from '../components/common/StatusPill';
import { PhotoPreview } from '../components/photos/PhotoPreview';
import { EditPhotoModal } from '../components/photos/EditPhotoModal';
import { formatDate, formatPrice, normalize, pluralize } from '../utils/format';

export function FolderDetailPage() {
  const { eventId = '' } = useParams();
  const { notify } = useToast();
  const eventsQuery = useApi(() => eventsApi.mine(), []);
  const photosQuery = useApi(() => photosApi.list({ mine: true, eventId, limit: 200 }), [eventId]);
  const [photoQuery, setPhotoQuery] = useState('');
  const [toEdit, setToEdit] = useState<Photo | null>(null);
  const [toDelete, setToDelete] = useState<Photo | null>(null);
  const [deleting, setDeleting] = useState(false);

  const event = eventsQuery.data?.find((e) => e.id === eventId);
  const photos = photosQuery.data ?? [];
  const shown = useMemo(
    () => photos.filter((p) => !photoQuery || normalize(p.title ?? '').includes(normalize(photoQuery))),
    [photos, photoQuery],
  );

  // tempo real: quando o worker termina uma foto desta pasta, busca o status novo
  useRealtime(async (message) => {
    if (!photos.some((p) => p.id === message.data.photoId)) return;
    if (message.type === 'photo.deleted') {
      photosQuery.setData((list) => list?.filter((p) => p.id !== message.data.photoId));
      return;
    }
    const updated = await photosApi.get(message.data.photoId).catch(() => null);
    if (updated) photosQuery.setData((list) => list?.map((p) => (p.id === updated.id ? updated : p)));
  });

  if (eventsQuery.loading || (photosQuery.loading && !photosQuery.data)) {
    return <PageLayout><Spinner label="Carregando pasta…" /></PageLayout>;
  }
  if (!event) {
    return (
      <PageLayout>
        <Link to="/admin/fotos" className="back-link">← Todas as fotografias</Link>
        <EmptyState title="Evento não encontrado" description="Este evento não existe ou não pertence à sua conta."
          action={<ButtonLink to="/admin/fotos">Voltar às fotografias</ButtonLink>} />
      </PageLayout>
    );
  }

  const confirmDelete = async () => {
    if (!toDelete) return;
    setDeleting(true);
    try {
      await photosApi.remove(toDelete.id);
      photosQuery.setData((list) => list?.filter((p) => p.id !== toDelete.id));
      notify('success', 'Fotografia excluída.');
    } catch (e) {
      notify('error', errorMessage(e));
    } finally {
      setDeleting(false);
      setToDelete(null);
    }
  };

  return (
    <PageLayout>
      <Link to="/admin/fotos" className="back-link">← Todas as fotografias</Link>
      <PageIntro line1={event.name} eyebrow="ÁREA DO FOTÓGRAFO"
        description={`${event.city} • ${formatDate(event.date)} • ${pluralize(photos.length, 'fotografia', 'fotografias')}`} />
      <AdminNav />

      <div className="field field--inline">
        <label htmlFor="folder-search" className="field__label">Pesquisar fotografias</label>
        <input id="folder-search" type="search" className="field__control" placeholder="Nome da fotografia"
          value={photoQuery} onChange={(e) => setPhotoQuery(e.target.value)} />
      </div>

      {photosQuery.error && <Alert>{photosQuery.error}</Alert>}
      {shown.length === 0 ? (
        <EmptyState
          title="Nenhuma fotografia encontrada"
          description={photos.length === 0 ? 'Este evento ainda não possui fotografias.' : 'Tente pesquisar por outro nome.'}
          action={photos.length === 0 ? <ButtonLink to="/admin/enviar" variant="accent">Enviar fotografias</ButtonLink> : undefined}
        />
      ) : (
        <div className="feed">
          {shown.map((photo) => (
            <article key={photo.id} className="photo-card">
              <Link to={`/foto/${photo.id}`} className="photo-card__media" aria-label={`Abrir detalhes de ${photo.title}`}>
                <PhotoPreview photo={photo} />
              </Link>
              <div className="photo-card__body">
                <h3 className="photo-card__title">{photo.title}</h3>
                <p className="photo-card__meta">{formatPrice(photo.price)}</p>
                <StatusPill status={photo.status} />
                {photo.status === 'ERRO' && photo.errorMessage && <p className="field__hint">{photo.errorMessage}</p>}
                <div className="btn-row">
                  <Button variant="outline" size="sm" onClick={() => setToEdit(photo)}>Editar</Button>
                  <Button variant="danger" size="sm" onClick={() => setToDelete(photo)}>Excluir</Button>
                </div>
              </div>
            </article>
          ))}
        </div>
      )}

      {toEdit && (
        <EditPhotoModal photo={toEdit} onClose={() => setToEdit(null)}
          onSaved={(updated) => {
            photosQuery.setData((list) => list?.map((p) => (p.id === updated.id ? updated : p)));
            setToEdit(null);
            notify('success', 'Fotografia atualizada.');
          }} />
      )}
      {toDelete && (
        <ConfirmModal title="Excluir fotografia" confirmLabel="Excluir" danger loading={deleting}
          message={<>Excluir <strong>{toDelete.title}</strong>? A foto, os comentários e os arquivos serão apagados. Esta ação não pode ser desfeita.</>}
          onCancel={() => setToDelete(null)} onConfirm={confirmDelete} />
      )}
    </PageLayout>
  );
}
