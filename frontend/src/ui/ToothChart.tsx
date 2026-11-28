import type { ToothInfo } from '../types';

const UPPER = [18, 17, 16, 15, 14, 13, 12, 11, 21, 22, 23, 24, 25, 26, 27, 28];
const LOWER = [48, 47, 46, 45, 44, 43, 42, 41, 31, 32, 33, 34, 35, 36, 37, 38];
const UPPER_MILK = [55, 54, 53, 52, 51, 61, 62, 63, 64, 65];
const LOWER_MILK = [85, 84, 83, 82, 81, 71, 72, 73, 74, 75];

function shape(n: number) {
  const t = n % 10;
  const milk = n >= 50;
  if (milk) return t >= 4 ? { w: 30, roots: 2 } : { w: 22, roots: 1 };
  if (t >= 6) return { w: 34, roots: t === 8 ? 2 : 3 };
  if (t >= 4) return { w: 27, roots: t === 4 ? 2 : 1 };
  if (t === 3) return { w: 24, roots: 1 };
  return { w: 22, roots: 1 };
}

function ToothSvg({ n, upper }: { n: number; upper: boolean }) {
  const { w, roots } = shape(n);
  const rootPaths = Array.from({ length: roots }).map((_, i) => {
    const x = (w / (roots + 1)) * (i + 1);
    return upper ? `M${x - 3} 26 Q${x} 2 ${x + 3} 26` : `M${x - 3} 22 Q${x} 46 ${x + 3} 22`;
  });
  return (
    <svg width={w} height={48} viewBox={`0 0 ${w} 48`} aria-hidden>
      {rootPaths.map((d, i) => (
        <path key={i} d={d} className="tooth-root" />
      ))}
      <rect x={1.5} y={upper ? 24 : 2} width={w - 3} height={22} rx={8} className="tooth-crown" />
      {w > 28 && <path d={upper ? `M${w / 2} 28 v14` : `M${w / 2} 6 v14`} className="tooth-fissure" />}
    </svg>
  );
}

export function ToothChart({
  teeth,
  selected,
  onSelect,
  milk,
}: {
  teeth: ToothInfo[];
  selected: number | null;
  onSelect: (n: number | null) => void;
  milk?: boolean;
}) {
  const byNumber = new Map(teeth.map((t) => [t.tooth, t]));
  const row = (numbers: number[], upper: boolean) => (
    <div className="tooth-row">
      {numbers.map((n, i) => {
        const info = byNumber.get(n);
        return (
          <button
            key={n}
            className={`tooth ${i === numbers.length / 2 ? 'tooth-mid' : ''}`}
            data-status={info?.status ?? 'none'}
            data-selected={selected === n}
            onClick={() => onSelect(selected === n ? null : n)}
            title={`Tooth ${n}`}
          >
            {upper && <span className="tooth-num">{n}</span>}
            <ToothSvg n={n} upper={upper} />
            {!upper && <span className="tooth-num">{n}</span>}
            {info && info.events.length > 0 && <span className="tooth-dot" />}
          </button>
        );
      })}
    </div>
  );
  return (
    <div className="tooth-chart">
      {row(milk ? UPPER_MILK : UPPER, true)}
      <div className="tooth-divider">
        <span>patient's right</span>
        <span>patient's left</span>
      </div>
      {row(milk ? LOWER_MILK : LOWER, false)}
      <div className="tooth-legend">
        <span data-status="treated">Treated</span>
        <span data-status="planned">Planned</span>
        <span data-status="noted">Noted / imaged</span>
        <span data-status="extracted">Extracted</span>
      </div>
    </div>
  );
}
