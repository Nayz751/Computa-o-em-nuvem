import { useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { commentsApi, errorMessage, photosApi } from '../api';
import { useAuth } from '../context/AuthContext';
import { useRealtime } from '../context/RealtimeContext';
import { useToast } from '../context/ToastContext';
import { useApi } from '../hooks/useApi';
import { PageLayout } from '../components/layout/PageLayout';
import { PhotoPreview } from '../components/photos/PhotoPreview';
import { EditPhotoModal } from '../components/photos/EditPhotoModal';
import { Button, ButtonLink } from '../components/common/Button';
import { ConfirmModal } from '../components/common/Modal';
import { Alert, EmptyState, Spinner } from '../components/common/Feedback';
import { StatusPill } from '../components/common/StatusPill';
import { formatDate, formatDateTime, formatPrice } from '../utils/format';

export function PhotoDetailPage() {
  const { photoId = '' } = useParams();
  const { currentUser } = useAuth();
  const { notify } = useToast();
  const navigate = useNavigate();
  const photoQuery = useApi(() => photosApi.get(photoId), [photoId, currentUser?.id]);
  const commentsQuery = useApi(() => commentsApi.list(photoId), [photoId]);
  const [dialog, setDialog] = useState<null | 'edit' | 'delete'>(null);
  const [deleting, setDeleting] = useState(false);
  const [removed, setRemoved] = useState(false);
  const [commentText, setCommentText] = useState('');
  const [sending, setSending] = useState(false);

  const photo = photoQuery.data;

  // tempo real: status desta foto mudou ou ela foi apagada
  useRealtime((message) => {
    if (message.data.photoId !== photoId) return;
    if (message.type === 'photo.deleted') setRemoved(true);
    else photoQuery.reload();
  });

  if (removed || photoQuery.errorCode === 'NOT_FOUND') {
    return (
      <PageLayout>
        <EmptyState title="Fotografia não encontrada" description="Ela pode ter sido removida pelo fotógrafo."
          action={<ButtonLink to="/">Voltar ao mural</ButtonLink>} />
      </PageLayout>
    );
  }
  if (!photo) {
    return (
      <PageLayout>
        {photoQuery.error ? <Alert>{photoQuery.error}</Alert> : <Spinner label="Carregando fotografia…" />}
      </PageLayout>
    );
  }

  const { event, photographer, isOwner } = photo;
  const comments = commentsQuery.data ?? [];

  const confirmDelete = async () => {
    setDeleting(true);
    try {
      await photosApi.remove(photo.id);
      notify('success', 'Fotografia excluída.');
      navigate(`/admin/fotos/${event.id}`);
    } catch (e) {
      notify('error', errorMessage(e));
      setDeleting(false);
      setDialog(null);
    }
  };

  const sendComment = async (e: FormEvent) => {
    e.preventDefault();
    if (!commentText.trim()) return;
    setSending(true);
    try {
      const comment = await commentsApi.create(photo.id, commentText.trim());
      commentsQuery.setData((list) => [...(list ?? []), comment]);
      setCommentText('');
    } catch (err) {
      notify('error', errorMessage(err));
    } finally {
      setSending(false);
    }
  };

  return (
    <PageLayout>
      <Link to="/" className="back-link">← Voltar ao mural</Link>

      <header className="detail__head">
        <h1 className="intro__title intro__title--md">Uma lembrança de cada quilômetro.</h1>
        <p className="intro__text">{event.name}  •  {formatDate(event.date)}</p>
      </header>
      <div className="detail">
        <div className="detail__media">
          <span className="pill pill--dark detail__badge">
            {isOwner ? 'ORIGINAL — VISÍVEL SÓ PARA VOCÊ' : 'PRÉVIA COM MARCA D’ÁGUA'}
          </span>
          <PhotoPreview photo={photo} size="detail" />
        </div>
        <aside className="detail__panel" aria-label="Informações da fotografia">
          <h2 className="detail__title">O momento é seu.</h2>
          <p className="detail__label">Fotógrafo(a)</p>
          <p className="detail__value">{photographer.name}</p>
          <hr className="divider" />
          <p className="detail__label">Sobre esta foto</p>
          <p className="detail__text">{photo.title} — {event.name}, {event.city}.</p>
          <p className="detail__label">Valor da foto</p>
          <p className="detail__price">{formatPrice(photo.price)}</p>

          {isOwner && (
            <div className="detail__actions">
              <p className="detail__status">Status: <StatusPill status={photo.status} /></p>
              {photo.status === 'PENDENTE' && (
                <Alert kind="info">A marca d’água está sendo aplicada. Esta página se atualiza sozinha quando terminar.</Alert>
              )}
              {photo.status === 'ERRO' && <Alert>{photo.errorMessage ?? 'Não foi possível processar esta foto.'}</Alert>}
              <Button variant="outline" block onClick={() => setDialog('edit')}>Editar título e valor</Button>
              <ButtonLink to={`/admin/fotos/${event.id}`} variant="outline" block>Abrir pasta do evento</ButtonLink>
              <Button variant="danger" block onClick={() => setDialog('delete')}>Excluir fotografia</Button>
            </div>
          )}
        </aside>
      </div>
      <p className="footnote">O original fica protegido: só o fotógrafo o vê. A prévia pública mantém a marca d’água.</p>

      <section className="detail__comments" aria-labelledby="comments-title">
        <h2 id="comments-title">Comentários</h2>
        {commentsQuery.loading && comments.length === 0 && <Spinner label="Carregando comentários…" />}
        {commentsQuery.error && <Alert>{commentsQuery.error}</Alert>}
        {!commentsQuery.loading && !commentsQuery.error && comments.length === 0 && (
          <p className="field__hint">Ainda não há comentários nesta fotografia.</p>
        )}
        {comments.map((comment) => (
          <article key={comment.id} className="detail__comment">
            <strong>{comment.author.name}</strong>
            <p>{comment.body}</p>
            <small>{formatDateTime(comment.createdAt)}</small>
          </article>
        ))}

        {currentUser ? (
          <form onSubmit={sendComment}>
            <label htmlFor="photo-comment">Deixe seu comentário</label>
            <textarea id="photo-comment" value={commentText} onChange={(e) => setCommentText(e.target.value)}
              placeholder="Escreva algo sobre esta fotografia..." maxLength={1000} required />
            <Button type="submit" loading={sending} disabled={!commentText.trim()}>Comentar</Button>
          </form>
        ) : (
          <p className="field__hint">
            <Link to="/entrar" state={{ from: `/foto/${photo.id}` }}>Entre na sua conta</Link> para comentar.
          </p>
        )}
      </section>

      {dialog === 'edit' && (
        <EditPhotoModal photo={photo} onClose={() => setDialog(null)}
          onSaved={(updated) => { photoQuery.setData(() => updated); setDialog(null); notify('success', 'Fotografia atualizada.'); }} />
      )}
      {dialog === 'delete' && (
        <ConfirmModal title="Excluir fotografia" confirmLabel="Excluir" danger loading={deleting}
          message={<>Excluir <strong>{photo.title}</strong>? A foto, os comentários e os arquivos serão apagados. Esta ação não pode ser desfeita.</>}
          onCancel={() => setDialog(null)} onConfirm={confirmDelete} />
      )}
    </PageLayout>
  );
}
