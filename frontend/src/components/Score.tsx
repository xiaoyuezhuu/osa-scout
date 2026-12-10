import type { Level } from "@/lib/types";

export function Dot({ level, className = "" }: { level: Level; className?: string }) {
  return <span className={`dot dot-${level} ${className}`} aria-label={level} />;
}

export function LevelWord({ level }: { level: Level }) {
  const word = { green: "Low", amber: "Caution", red: "High", none: "No data" }[level];
  return <span className={`text-risk-${level} text-[11px] tracking-[0.18em] uppercase`}>{word}</span>;
}

export function ScoreRing({ score, level, size = 72 }: { score: number | null; level: Level; size?: number }) {
  const r = (size - 8) / 2;
  const c = 2 * Math.PI * r;
  const pct = score == null ? 0 : score / 100;
  const color = `var(--risk-${level})`;
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="shrink-0">
      <circle cx={size / 2} cy={size / 2} r={r} stroke="var(--line)" strokeWidth="3" fill="none" />
      <circle cx={size / 2} cy={size / 2} r={r} stroke={color} strokeWidth="3" fill="none" strokeLinecap="round"
        strokeDasharray={`${c * pct} ${c}`} transform={`rotate(-90 ${size / 2} ${size / 2})`} />
      <text x="50%" y="52%" dominantBaseline="middle" textAnchor="middle" className="font-display" fill="var(--beige)" fontSize={size * 0.34}>
        {score ?? "–"}
      </text>
    </svg>
  );
}
