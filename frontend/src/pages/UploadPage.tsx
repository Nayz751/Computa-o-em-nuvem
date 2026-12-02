import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { errorMessage, eventsApi, photosApi, uploadToS3, type EventSummary } from '../api';
import { useToast } from '../context/ToastContext';
import { PageLayout } from '../components/layout/PageLayout';
import { PageIntro } from '../components/common/PageIntro';
import { AdminNav } from '../components/layout/AdminNav';
import { TextField } from '../components/common/TextField';
import { Button } from '../components/common/Button';
import { Alert } from '../components/common/Feedback';
import { ImageDropzone } from '../components/uploads/ImageDropzone';
import { ImagePreviewList, type SelectedImage } from '../components/uploads/ImagePreviewList';
import { contentTypeOf, fingerprintOf, MAX_FILES, validateFile } from '../utils/photo';
import { pluralize } from '../utils/format';

type Errors = Partial<Record<'event' | 'city' | 'date' | 'price' | 'files', string>>;
interface Result { eventId: string; eventName: string; sent: number; failed: string[] }

const PARALLEL_UPLOADS = 3;

/** Executa as tarefas com no máximo `limit` ao mesmo tempo. */
async function runLimited<T>(items: T[], limit: number, task: (item: T) => Promise<void>) {
  const queue = [...items];
  await Promise.all(Array.from({ length: Math.min(limit, queue.length) }, async () => {
    while (queue.length) await task(queue.shift()!);
  }));
}

export function UploadPage() {
  const { notify } = useToast();
  const [items, setItems] = useState<SelectedImage[]>([]);
  const [form, setForm] = useState({ eventName: '', city: '', date: '', price: '15.00' });
  const [errors, setErrors] = useState<Errors>({});
  const [fileMessages, setFileMessages] = useState<string[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null);
  const [error, setError] = useState('');
  const [result, setResult] = useState<Result | null>(null);
  const [myEvents, setMyEvents] = useState<EventSummary[]>([]);
  const itemsRef = useRef<SelectedImage[]>([]);
  itemsRef.current = items;

  useEffect(() => () => itemsRef.current.forEach((i) => URL.revokeObjectURL(i.url)), []);
  useEffect(() => { eventsApi.mine().then(setMyEvents).catch(() => undefined); }, []);

  const addFiles = (files: File[]) => {
    setResult(null);
    const problems: string[] = [];
    const known = new Set(items.map((i) => i.key));
    const fresh: SelectedImage[] = [];
    files.forEach((file) => {
      const problem = validateFile(file);
      if (problem) return problems.push(problem);
      const key = fingerprintOf(file);
      if (known.has(key)) return problems.push(`"${file.name}" já foi selecionada.`);
      known.add(key);
      fresh.push({ key, file, url: URL.createObjectURL(file) });
    });
    if (items.length + fresh.length > MAX_FILES) {
      fresh.forEach((f) => URL.revokeObjectURL(f.url));
      problems.push(`Limite de ${MAX_FILES} fotos por envio.`);
    } else {
      setItems((list) => [...list, ...fresh]);
    }
    setFileMessages(problems);
    setErrors((e) => ({ ...e, files: undefined }));
  };

  const removeItem = (key: string) => {
    setItems((list) => {
      list.filter((i) => i.key === key).forEach((i) => URL.revokeObjectURL(i.url));
      return list.filter((i) => i.key !== key);
    });
  };

  const set = (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm((f) => ({ ...f, [key]: e.target.value }));

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (submitting) return; // impede envio duplicado
    const next: Errors = {};
    const price = Number(form.price);
    if (items.length === 0) next.files = 'Selecione ao menos uma imagem.';
    if (!form.eventName.trim()) next.event = 'Informe o nome do evento.';
    if (!form.city.trim()) next.city = 'Informe a cidade.';
    if (!form.date) next.date = 'Informe a data do evento.';
    if (form.price === '' || !Number.isFinite(price) || price < 0) next.price = 'Informe um valor válido.';
    setErrors(next);
    setError('');
    if (Object.keys(next).length) return;

    setSubmitting(true);
    try {
      // 1ª etapa: a API registra as fotos (PENDENTE) e devolve uma URL de upload para cada uma
      const created = await photosApi.create({
        eventName: form.eventName.trim(),
        city: form.city.trim(),
        date: form.date,
        price: Math.round(price * 100) / 100,
        files: items.map((i) => ({ filename: i.file.name, contentType: contentTypeOf(i.file)!, size: i.file.size })),
      });

      // 2ª etapa: cada arquivo vai direto para o S3; daí em diante o pipeline é assíncrono
      const failed: string[] = [];
      let done = 0;
      setProgress({ done, total: items.length });
      const pairs = created.uploads.map((upload, index) => ({ upload, item: items[index] }));
      await runLimited(pairs, PARALLEL_UPLOADS, async ({ upload, item }) => {
        try {
          await uploadToS3(upload.uploadUrl, item.file, upload.contentType);
        } catch {
          failed.push(item.file.name);
        }
        setProgress({ done: ++done, total: items.length });
      });

      const sent = items.length - failed.length;
      items.forEach((i) => URL.revokeObjectURL(i.url));
      setItems([]);
      setFileMessages([]);
      setResult({ eventId: created.event.id, eventName: created.event.name, sent, failed });
      if (sent > 0) notify('success', `${pluralize(sent, 'foto enviada', 'fotos enviadas')}. Aplicando a marca d’água…`);
      if (failed.length) notify('error', `${pluralize(failed.length, 'foto não foi enviada', 'fotos não foram enviadas')}.`);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setSubmitting(false);
      setProgress(null);
    }
  };

  return (
    <PageLayout>
      <PageIntro line1="Publicar fotografias." eyebrow="ÁREA DO FOTÓGRAFO" description="Envie suas fotografias, informe os dados do evento e defina o valor por imagem." />
      <AdminNav />
      {result && result.sent > 0 && (
        <Alert kind="success">
          {pluralize(result.sent, 'fotografia enviada', 'fotografias enviadas')} para “{result.eventName}”. A marca d’água está sendo
          aplicada e você será avisado quando {result.sent === 1 ? 'ela aparecer' : 'elas aparecerem'} no mural.{' '}
          <Link to={`/admin/fotos/${result.eventId}`}>Acompanhar na pasta do evento</Link>
        </Alert>
      )}
      {result && result.failed.length > 0 && (
        <Alert>
          Não foi possível enviar: {result.failed.join(', ')}.{' '}
          {result.failed.length === 1
            ? 'Ela ficou como “Em processamento” na pasta do evento; exclua-a e envie de novo.'
            : 'Elas ficaram como “Em processamento” na pasta do evento; exclua-as e envie de novo.'}{' '}
          {result.sent === 0 && <Link to={`/admin/fotos/${result.eventId}`}>Abrir a pasta do evento</Link>}
        </Alert>
      )}
      {error && <Alert>{error}</Alert>}
      <form className="upload" onSubmit={onSubmit} noValidate>
        <section className="card" aria-labelledby="up-files">
          <h2 id="up-files">1. Imagens</h2>
          <ImageDropzone onFiles={addFiles} disabled={submitting} />
          {errors.files && <p className="field__error" role="alert">{errors.files}</p>}
          {fileMessages.length > 0 && <Alert>{fileMessages.map((m) => <span key={m} className="block">{m}</span>)}</Alert>}
          <ImagePreviewList items={items} onRemove={removeItem} disabled={submitting} />
          {items.length > 0 && <p className="field__hint">{pluralize(items.length, 'imagem selecionada', 'imagens selecionadas')}. JPG ou PNG, até 10 MB cada.</p>}
        </section>

        <section className="card" aria-labelledby="up-event">
          <h2 id="up-event">2. Dados do evento</h2>
          <div className="form-grid">
            <TextField label="Nome do evento" list="my-events" placeholder="Ex.: Meia Maratona de Fortaleza" value={form.eventName} onChange={set('eventName')} error={errors.event} disabled={submitting} />
            <datalist id="my-events">{myEvents.map((e) => <option key={e.id} value={e.name} />)}</datalist>
            <TextField label="Cidade" placeholder="Ex.: Fortaleza" value={form.city} onChange={set('city')} error={errors.city} disabled={submitting} />
            <TextField label="Data do evento" type="date" value={form.date} onChange={set('date')} error={errors.date} disabled={submitting} />
            <TextField label="Valor por foto (R$)" type="number" min="0" step="0.01" inputMode="decimal" value={form.price} onChange={set('price')} error={errors.price} disabled={submitting} />
          </div>
          <p className="field__hint">Se já existir um evento seu com o mesmo nome e data, as fotos entram na mesma pasta.</p>
        </section>

        <section className="card" aria-labelledby="up-wm">
          <h2 id="up-wm">3. Marca d’água e publicação</h2>
          <p>
            As fotos vão direto para o armazenamento na nuvem. Em seguida, a plataforma aplica a marca d’água
            automaticamente e publica no mural — você recebe uma notificação quando terminar.
          </p>
          <Button type="submit" variant="accent" loading={submitting}>
            {progress ? `Enviando ${progress.done} de ${progress.total}…` : submitting ? 'Preparando envio…' : 'Publicar fotografias'}
          </Button>
        </section>
      </form>
    </PageLayout>
  );
}
