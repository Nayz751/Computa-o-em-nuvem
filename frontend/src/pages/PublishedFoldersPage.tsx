import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { eventsApi } from '../api';
import { useRealtime } from '../context/RealtimeContext';
import { useApi } from '../hooks/useApi';
import { PageLayout } from '../components/layout/PageLayout';
import { PageIntro } from '../components/common/PageIntro';
import { AdminNav } from '../components/layout/AdminNav';
import { SearchBar } from '../components/common/SearchBar';
import { Alert, EmptyState, Spinner } from '../components/common/Feedback';
import { ButtonLink } from '../components/common/Button';
import { PhotoPreview } from '../components/photos/PhotoPreview';
import { formatDate, normalize, pluralize } from '../utils/format';

export function PublishedFoldersPage() {
  const [query, setQuery] = useState('');
  const { data: events = [], loading, error, reload } = useApi(() => eventsApi.mine(), []);

  // as contagens por status mudam quando o worker termina uma foto
  useRealtime(() => reload());

  const folders = useMemo(() => {
    const q = normalize(query);
    return events.filter((e) => !q || normalize(`${e.name} ${e.city}`).includes(q));
  }, [events, query]);

  return (
    <PageLayout>
      <PageIntro line1="Minhas fotografias." eyebrow="ÁREA DO FOTÓGRAFO" description="Consulte suas fotografias, organizadas por evento." />
      <AdminNav />
      <SearchBar eyebrow="PESQUISAR PASTAS" placeholder="Nome do evento ou cidade" value={query} onChange={setQuery} actionLabel="Pesquisar" compact />
      {error && <Alert>{error}</Alert>}
      {loading && events.length === 0 ? <Spinner label="Carregando pastas…" /> : folders.length === 0 ? (
        <EmptyState
          title={query ? 'Nenhuma pasta encontrada' : 'Você ainda não publicou fotografias'}
          description={query ? 'Tente outro termo.' : 'Envie suas primeiras fotos para criar uma pasta de evento.'}
          action={!query && <ButtonLink to="/admin/enviar" variant="accent">＋ Enviar fotos</ButtonLink>}
        />
      ) : (
        <div className="feed">
          {folders.map((event) => (
            <Link key={event.id} to={`/admin/fotos/${event.id}`} className="photo-card folder-post">
              <span className="photo-card__media">
                <PhotoPreview photo={{ id: event.id, title: event.name, imageUrl: null, isOwner: true }} />
                <span className="folder-post__count">{pluralize(event.photoCount, 'fotografia', 'fotografias')}</span>
              </span>
              <span className="photo-card__body">
                <span className="photo-card__title">{event.name}</span>
                <span className="photo-card__meta">{event.city} • {formatDate(event.date)}</span>
                <span className="photo-card__meta">
                  {event.publishableCount} publicada{event.publishableCount === 1 ? '' : 's'}
                  {event.pendingCount > 0 && ` · ${event.pendingCount} em processamento`}
                  {event.errorCount > 0 && ` · ${event.errorCount} com erro`}
                </span>
              </span>
            </Link>
          ))}
        </div>
      )}
    </PageLayout>
  );
}
