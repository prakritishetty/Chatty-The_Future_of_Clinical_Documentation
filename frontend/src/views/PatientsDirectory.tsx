import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useLiveQuery } from 'dexie-react-hooks';
import { db } from '../db';
import { Search, SlidersHorizontal, Clock, ArrowDownAZ, ChevronRight } from 'lucide-react';

const TIME_FILTERS = [
  { key: 'all', label: 'All time' },
  { key: 'month', label: 'Last 30 days' },
  { key: 'week', label: 'Past week' },
] as const;

export default function PatientsDirectory() {
  const patients = useLiveQuery(() => db.patients.toArray()) || [];

  const [searchTerm, setSearchTerm] = useState('');
  const [sortBy, setSortBy] = useState<'recent' | 'alphabetical'>('recent');
  const [timeFilter, setTimeFilter] = useState<'all' | 'week' | 'month'>('all');

  const filteredPatients = patients
    .filter(p => `${p.firstName} ${p.lastName}`.toLowerCase().includes(searchTerm.toLowerCase()))
    .filter(p => {
      if (timeFilter === 'all') return true;
      const lastVisitDate = new Date(p.lastVisitDate || new Date());
      const diffDays = Math.ceil(Math.abs(Date.now() - lastVisitDate.getTime()) / (1000 * 60 * 60 * 24));
      if (timeFilter === 'week') return diffDays <= 7;
      if (timeFilter === 'month') return diffDays <= 30;
      return true;
    })
    .sort((a, b) => {
      if (sortBy === 'alphabetical') return a.firstName.localeCompare(b.firstName);
      return b.lastVisitDate ? 1 : -1;
    });

  const initials = (p: { firstName: string; lastName: string }) =>
    `${p.firstName?.[0] || ''}${p.lastName?.[0] || ''}`.toUpperCase() || '?';

  return (
    <div className="page" style={{ display: 'flex', gap: '1.75rem', alignItems: 'flex-start' }}>

      {/* Filters */}
      <aside className="card card-pad" style={{ width: '236px', flexShrink: 0, position: 'sticky', top: '6rem' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '1.5rem', color: 'var(--ink-500)' }}>
          <SlidersHorizontal size={16} />
          <span className="eyebrow">Refine</span>
        </div>

        <p className="eyebrow" style={{ marginBottom: '0.625rem' }}>Time range</p>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.375rem', marginBottom: '1.75rem' }}>
          {TIME_FILTERS.map(f => (
            <button
              key={f.key}
              className={`btn btn-sm ${timeFilter === f.key ? 'btn-primary' : 'btn-ghost'}`}
              style={{ justifyContent: 'flex-start' }}
              onClick={() => setTimeFilter(f.key)}
            >
              {f.label}
            </button>
          ))}
        </div>

        <p className="eyebrow" style={{ marginBottom: '0.625rem' }}>Sort by</p>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.375rem' }}>
          <button
            className={`btn btn-sm ${sortBy === 'recent' ? 'btn-primary' : 'btn-ghost'}`}
            style={{ justifyContent: 'flex-start' }}
            onClick={() => setSortBy('recent')}
          >
            <Clock size={15} /> Most recent
          </button>
          <button
            className={`btn btn-sm ${sortBy === 'alphabetical' ? 'btn-primary' : 'btn-ghost'}`}
            style={{ justifyContent: 'flex-start' }}
            onClick={() => setSortBy('alphabetical')}
          >
            <ArrowDownAZ size={15} /> Alphabetical
          </button>
        </div>
      </aside>

      {/* Directory */}
      <section className="card card-pad-lg" style={{ flex: 1, minWidth: 0 }}>
        <div className="flex-between" style={{ marginBottom: '1.75rem' }}>
          <div>
            <p className="eyebrow">{filteredPatients.length} of {patients.length} records</p>
            <h1 style={{ marginTop: '0.375rem' }}>Patient directory</h1>
          </div>

          <div className="search-field" style={{ width: '280px' }}>
            <Search size={16} color="var(--ink-300)" />
            <input
              type="text"
              placeholder="Search by name…"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
          </div>
        </div>

        {filteredPatients.length === 0 ? (
          <p className="empty-state">No patients match these filters.</p>
        ) : (
          <div className="stagger" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(268px, 1fr))', gap: '1rem' }}>
            {filteredPatients.map(p => (
              <Link to={`/patients/${p.id}`} key={p.id}>
                <article className="card card-hover" style={{ padding: '1.25rem', display: 'flex', alignItems: 'center', gap: '0.875rem' }}>
                  <div style={{
                    display: 'grid', placeItems: 'center', width: 42, height: 42, flexShrink: 0,
                    borderRadius: 'var(--r-full)', background: 'var(--blue-tint)',
                    color: 'var(--navy)', fontWeight: 600, fontSize: '0.8125rem', letterSpacing: '0.02em'
                  }}>
                    {initials(p)}
                  </div>

                  <div style={{ flex: 1, minWidth: 0 }}>
                    <h3 style={{ fontFamily: 'var(--font-sans)', fontSize: '0.9375rem', fontWeight: 600, color: 'var(--ink-900)' }}>
                      {p.firstName} {p.lastName}
                    </h3>
                    <span style={{ fontSize: '0.75rem', color: 'var(--ink-300)', fontVariantNumeric: 'tabular-nums' }}>
                      {p.id.substring(0, 8)}
                    </span>
                  </div>

                  {p.status === 'new' && <span className="badge badge-gold">New</span>}
                  <ChevronRight size={16} color="var(--ink-300)" />
                </article>
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
