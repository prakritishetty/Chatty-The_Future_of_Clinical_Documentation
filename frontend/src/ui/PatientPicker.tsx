import { useEffect, useState } from 'react';
import { Search, UserPlus } from 'lucide-react';
import { api } from '../api';
import { useDebounced } from '../hooks';
import type { Patient } from '../types';
import { Avatar } from './kit';

export function PatientPicker({
  value,
  onChange,
  allowNew,
  onNew,
  placeholder = 'Search by name, phone or file number',
}: {
  value: Patient | null;
  onChange: (p: Patient | null) => void;
  allowNew?: boolean;
  onNew?: (name: string) => void;
  placeholder?: string;
}) {
  const [q, setQ] = useState('');
  const [items, setItems] = useState<Patient[]>([]);
  const [open, setOpen] = useState(false);
  const term = useDebounced(q, 200);

  useEffect(() => {
    if (!open) return;
    let alive = true;
    api
      .get<{ items: Patient[] }>(`/patients?limit=8&q=${encodeURIComponent(term)}`)
      .then((r) => alive && setItems(r.items))
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [term, open]);

  if (value) {
    return (
      <div className="picked">
        <Avatar name={value.name} size={30} />
        <div className="picked-text">
          <strong>{value.name}</strong>
          <span className="muted">{[value.age ? `${value.age}y` : null, value.phone].filter(Boolean).join(' · ')}</span>
        </div>
        <button className="btn btn-ghost btn-sm" onClick={() => onChange(null)}>
          Change
        </button>
      </div>
    );
  }

  return (
    <div className="picker">
      <div className="search-field">
        <Search size={16} />
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onFocus={() => setOpen(true)}
          onBlur={() => window.setTimeout(() => setOpen(false), 150)}
          placeholder={placeholder}
        />
      </div>
      {open && (
        <div className="picker-menu">
          {items.map((p) => (
            <button key={p.id} className="picker-item" onMouseDown={() => onChange(p)}>
              <Avatar name={p.name} size={28} />
              <span>
                <strong>{p.name}</strong>
                <span className="muted"> {[p.age ? `${p.age}y` : null, p.phone].filter(Boolean).join(' · ')}</span>
              </span>
            </button>
          ))}
          {allowNew && q.trim().length > 1 && (
            <button className="picker-item picker-new" onMouseDown={() => onNew?.(q.trim())}>
              <UserPlus size={16} /> New patient “{q.trim()}”
            </button>
          )}
          {!items.length && !allowNew && <p className="picker-empty">No match</p>}
        </div>
      )}
    </div>
  );
}
