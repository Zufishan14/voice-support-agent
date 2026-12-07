"use client";

import { useState } from "react";
import type { Priority } from "./api";
import { dayLabel, niceMax } from "./format";

/** Hand-drawn SVG: one series, one colour, hairline grid, 4px rounded tips. */
export function DayColumns({ data }: { data: { day: string; count: number }[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const [asTable, setAsTable] = useState(false);

  const width = 720;
  const height = 220;
  const pad = { left: 32, right: 8, top: 22, bottom: 26 };
  const top = niceMax(Math.max(...data.map((d) => d.count), 0));
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const slot = plotW / Math.max(data.length, 1);
  const barW = Math.min(24, slot - 8);
  const y = (v: number) => pad.top + plotH - (v / top) * plotH;
  const ticks = [0, top / 2, top];
  const peak = data.reduce((best, d, i) => (d.count > data[best].count ? i : best), 0);
  const last = data.length - 1;

  if (asTable) {
    return (
      <div className="chart">
        <ViewToggle asTable onChange={setAsTable} />
        <table className="mini">
          <thead>
            <tr><th>Day (UTC)</th><th>Tickets</th></tr>
          </thead>
          <tbody>
            {[...data].reverse().map((d) => (
              <tr key={d.day}><td>{dayLabel(d.day)}</td><td className="num">{d.count}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  return (
    <div className="chart">
      <ViewToggle asTable={false} onChange={setAsTable} />
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`Tickets per day, last ${data.length} days`}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.left} x2={width - pad.right} y1={y(t)} y2={y(t)} className="grid" />
            <text x={pad.left - 8} y={y(t)} className="axis" textAnchor="end" dominantBaseline="middle">
              {t}
            </text>
          </g>
        ))}
        {data.map((d, i) => {
          const x = pad.left + slot * i + (slot - barW) / 2;
          const h = Math.max((d.count / top) * plotH, 0);
          const r = Math.min(4, h);
          const yy = y(d.count);
          const labelled = d.count > 0 && (i === peak || i === last);
          const show = (last - i) % 2 === 0;
          return (
            <g key={d.day}>
              {h > 0 && (
                <path
                  className="bar"
                  d={`M${x},${yy + h} V${yy + r} Q${x},${yy} ${x + r},${yy} H${x + barW - r} Q${x + barW},${yy} ${x + barW},${yy + r} V${yy + h} Z`}
                />
              )}
              {labelled && (
                <text x={x + barW / 2} y={yy - 7} textAnchor="middle" className="value">{d.count}</text>
              )}
              {show && (
                <text x={x + barW / 2} y={height - 6} textAnchor="middle" className="axis">
                  {d.day.endsWith("-01") || (i === (last % 2) && i < 2) ? dayLabel(d.day) : String(Number(d.day.slice(8)))}
                </text>
              )}
              <rect
                x={pad.left + slot * i}
                y={pad.top}
                width={slot}
                height={plotH + 4}
                fill="transparent"
                onMouseEnter={() => setHover(i)}
                onMouseLeave={() => setHover(null)}
              />
              {hover === i && (
                <rect x={pad.left + slot * i} y={pad.top} width={slot} height={plotH} className="hoverband" />
              )}
            </g>
          );
        })}
      </svg>
      {hover !== null && (
        <div
          className="tip"
          style={{ left: `${((pad.left + slot * (hover + 0.5)) / width) * 100}%` }}
        >
          <strong>{data[hover].count}</strong> {data[hover].count === 1 ? "ticket" : "tickets"}
          <span>{dayLabel(data[hover].day)}</span>
        </div>
      )}
    </div>
  );
}

function ViewToggle({ asTable, onChange }: { asTable: boolean; onChange: (v: boolean) => void }) {
  return (
    <div className="view-toggle" role="group" aria-label="Chart view">
      <button aria-pressed={!asTable} onClick={() => onChange(false)}>Chart</button>
      <button aria-pressed={asTable} onClick={() => onChange(true)}>Table</button>
    </div>
  );
}

const ORDER: Priority[] = ["high", "medium", "low"];
const NAME: Record<Priority, string> = { high: "High", medium: "Medium", low: "Low" };

/** One whole split into parts: widths are proportional, white gap between blocks. */
export function PriorityBar({ counts }: { counts: Partial<Record<Priority, number>> }) {
  const total = ORDER.reduce((sum, p) => sum + (counts[p] ?? 0), 0);
  if (total === 0) return <p className="muted">No tickets yet.</p>;
  const summary = ORDER.map((p) => `${NAME[p]} ${counts[p] ?? 0}`).join(", ");
  return (
    <div>
      <div className="seg" role="img" aria-label={`Tickets by priority: ${summary}`}>
        {ORDER.filter((p) => (counts[p] ?? 0) > 0).map((p) => {
          const share = ((counts[p] ?? 0) / total) * 100;
          return (
            <div
              key={p}
              className={`seg-part p-${p}`}
              style={{ flexGrow: counts[p] }}
              title={`${NAME[p]}: ${counts[p]} (${Math.round(share)}%)`}
            >
              {share >= 14 && `${Math.round(share)}%`}
            </div>
          );
        })}
      </div>
      <ul className="legend">
        {ORDER.map((p) => (
          <li key={p}>
            <span className={`dot p-${p}`} aria-hidden /> {NAME[p]}
            <span className="muted"> {counts[p] ?? 0}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
