import { useEffect, useState } from 'react';
import { photosApi, type Photo } from '../api';
import { useRealtime } from '../context/RealtimeContext';
import { useApi } from '../hooks/useApi';
import { PageLayout } from '../components/layout/PageLayout';
import { PageIntro } from '../components/common/PageIntro';
import { SearchBar } from '../components/common/SearchBar';
import { Alert, Spinner } from '../components/common/Feedback';
import { Button } from '../components/common/Button';
import { PhotoGrid } from '../components/photos/PhotoGrid';

const PAGE = 60;

/** Espera o usuário parar de digitar antes de buscar na API. */
function useDebounced(value: string, ms = 350) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), ms);
    return () => window.clearTimeout(timer);
  }, [value, ms]);
  return debounced;
}

export function MuralPage() {
  const [query, setQuery] = useState('');
  const q = useDebounced(query.trim());
  const [loadingMore, setLoadingMore] = useState(false);
  const [hasMore, setHasMore] = useState(false);
  const { data: photos = [], loading, error, reload, setData } = useApi(async () => {
    const page = await photosApi.list({ q, limit: PAGE });
    setHasMore(page.length === PAGE);
    return page;
  }, [q]);

  // tempo real: foto publicada entra no topo; foto apagada sai do mural
  useRealtime(async (message) => {
    if (message.type === 'photo.deleted') {
      setData((list) => list?.filter((p) => p.id !== message.data.photoId));
      return;
    }
    if (message.type === 'photo.published' && !q) {
      try {
        const photo = await photosApi.get(message.data.photoId);
        setData((list) => [photo, ...(list ?? []).filter((p) => p.id !== photo.id)]);
      } catch {
        /* foi apagada nesse meio-tempo */
      }
    }
  });

  const loadMore = async () => {
    setLoadingMore(true);
    try {
      const page = await photosApi.list({ q, limit: PAGE, offset: photos.length });
      setHasMore(page.length === PAGE);
      setData((list) => {
        const known = new Set((list ?? []).map((p) => p.id));
        return [...(list ?? []), ...page.filter((p: Photo) => !known.has(p.id))];
      });
    } finally {
      setLoadingMore(false);
    }
  };

  return (
    <PageLayout>
      <PageIntro line1="A corrida passa." line2="A memória fica." description="Encontre seus registros. Reviva cada chegada." />
      <SearchBar
        eyebrow="ENCONTRE SUAS FOTOS"
        placeholder="Busque por prova, cidade ou fotógrafo"
        value={query}
        onChange={setQuery}
        actionLabel="Buscar fotos"
      />

      <section aria-labelledby="mural-title">
        <h2 id="mural-title" className="section-title">{q ? `Resultados para “${q}”` : 'Fotos recentes'}</h2>
        <p className="section-sub">Momentos capturados em provas e corridas. Novas fotos aparecem aqui automaticamente.</p>
        {error && (
          <Alert>
            {error} <button type="button" className="link-btn" onClick={reload}>Tentar de novo</button>
          </Alert>
        )}
        {loading && photos.length === 0 ? <Spinner label="Carregando fotos…" /> : !error && <PhotoGrid photos={photos} />}
        {hasMore && (
          <div className="btn-row">
            <Button variant="outline" onClick={loadMore} loading={loadingMore}>Carregar mais fotos</Button>
          </div>
        )}
      </section>
      <p className="footnote">As imagens do mural aparecem com marca d’água. O fotógrafo vê as próprias fotos sem marca.</p>
    </PageLayout>
  );
}
