import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useStore } from '@/ui/store';
import { Button, Modal } from '@/ui/components';
import { useCopilotDraft } from '@/ui/hooks/useCopilotDraft';

const COLORS = ['#c9a24b', '#b8655a', '#5f86bd', '#5b9a7d', '#8d78b8', '#b97f52', '#5a9aa3', '#ad6f92'];

export function NewSubject({ open, onClose }: { open: boolean; onClose: () => void }) {
  const navigate = useNavigate();
  const { createSubject } = useStore();
  const [name, setName] = useState('');
  const [color, setColor] = useState(COLORS[0]);
  useCopilotDraft('subject', undefined, { name, color }, open);
  const create = async () => {
    if (!name.trim()) return;
    const subject = await createSubject({ name: name.trim(), color });
    setName('');
    onClose();
    navigate(`/subject/${subject.id}`);
  };
  return (
    <Modal open={open} onClose={onClose} title="Nueva asignatura" size="sm">
      <form onSubmit={(e) => { e.preventDefault(); void create(); }}>
        <label className="h-dato"><span>Nombre</span><input autoFocus className="h-campo" value={name} onChange={(e) => setName(e.target.value)} /></label>
        <div className="h-dato"><span>Color</span>
          <span className="flex gap-1.5" role="group" aria-label="Color">
            {COLORS.map((c) => <button key={c} type="button" className="muestra" data-look="data" aria-label={c} aria-pressed={c === color} style={{ background: c }} onClick={() => setColor(c)} />)}
          </span></div>
        <div className="h-pie">
          <button type="button" className="h-btn" onClick={() => { onClose(); navigate('/marketplace'); }}>Instalar del Marketplace</button>
          <Button type="submit" disabled={!name.trim()}>Crear</Button>
        </div>
      </form>
    </Modal>
  );
}
