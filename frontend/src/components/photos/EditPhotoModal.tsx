import { useState, type FormEvent } from 'react';
import { errorMessage, photosApi, type Photo } from '../../api';
import { Modal } from '../common/Modal';
import { Button } from '../common/Button';
import { TextField } from '../common/TextField';
import { Alert } from '../common/Feedback';

interface Props {
  photo: Photo;
  onClose: () => void;
  onSaved: (photo: Photo) => void;
}

/** Corrige título e preço de uma foto do próprio fotógrafo (PATCH /photos/{id}). */
export function EditPhotoModal({ photo, onClose, onSaved }: Props) {
  const [title, setTitle] = useState(photo.title ?? '');
  const [price, setPrice] = useState(photo.price.toFixed(2));
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const value = Number(price);
    if (!title.trim()) return setError('Informe o título.');
    if (price === '' || !Number.isFinite(value) || value < 0) return setError('Informe um valor válido.');
    setSaving(true);
    setError('');
    try {
      onSaved(await photosApi.update(photo.id, { title: title.trim(), price: Math.round(value * 100) / 100 }));
    } catch (e) {
      setError(errorMessage(e));
      setSaving(false);
    }
  };

  return (
    <Modal
      title="Editar fotografia"
      onClose={onClose}
      closeDisabled={saving}
      footer={
        <>
          <Button variant="outline" onClick={onClose} disabled={saving}>Cancelar</Button>
          <Button type="submit" form="edit-photo" variant="accent" loading={saving}>Salvar</Button>
        </>
      }
    >
      <form id="edit-photo" className="form" onSubmit={onSubmit} noValidate>
        {error && <Alert>{error}</Alert>}
        <TextField label="Título" value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} />
        <TextField label="Valor (R$)" type="number" min="0" step="0.01" inputMode="decimal" value={price}
          onChange={(e) => setPrice(e.target.value)} />
      </form>
    </Modal>
  );
}
