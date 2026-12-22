import { useId, useState, type KeyboardEvent, type PointerEvent } from "react";
import type { WarehouseForecast } from "./api";
import { day, units } from "./format";

const WIDTH = 352;
const HEIGHT = 206;
const TOP = 10;
const LEFT = 30;
const BOTTOM = 26;

interface Point {
  date: string;
  value: number | null;
  low?: number;
  high?: number;
}

/** Orders per day: recorded as a solid line, expected as a dashed line inside a hatched range. */
export function OrdersChart({ data, max, caseNames }: { data: WarehouseForecast; max: number; caseNames: string[] }) {
  const pattern = useId();
  const [at, setAt] = useState<number | null>(null);
  const past = data.history.length;
  const points: Point[] = [
    ...data.history.map((d) => ({ date: d.date, value: d.orders })),
    ...data.forecast.map((d) => ({ date: d.date, value: d.units, low: d.low, high: d.high })),
  ];
  const right = WIDTH - (caseNames.length ? 52 : 8);
  const x = (i: number) => LEFT + (i / (points.length - 1)) * (right - LEFT);
  const y = (v: number) => TOP + (1 - v / max) * (HEIGHT - TOP - BOTTOM);
  const future = points.slice(past).map((p, i) => ({ ...p, x: x(past + i) }));
  const end = future[future.length - 1]!;
  const line = (key: "low" | "value" | "high") => future.map((p, i) => `${i ? "L" : "M"}${p.x},${y(p[key]!)}`).join("");
  const band = `${line("high")}${[...future].reverse().map((p) => `L${p.x},${y(p.low!)}`).join("")}Z`;
  const ticks = [0, max / 2, max];
  const chosen = at === null ? null : points[at]!;

  const point = (event: PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const position = ((event.clientX - box.left) / box.width) * WIDTH;
    const i = Math.round(((position - LEFT) / (right - LEFT)) * (points.length - 1));
    setAt(Math.min(points.length - 1, Math.max(0, i)));
  };
  const step = (event: KeyboardEvent) => {
    const move = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!move) return;
    event.preventDefault();
    setAt((i) => Math.min(points.length - 1, Math.max(0, (i ?? past - 1) + move)));
  };

  return (
    <figure className="bg-paper px-4 pt-3 pb-2">
      <figcaption>
        <span className="font-semibold">{data.warehouse_id}</span>
        <span className="text-slate">, {units(data.stock)} in stock</span>
        <span className="block" aria-live="polite">
          {chosen ? describe(chosen, caseNames) : <span className="text-slate">Orders per day</span>}
        </span>
      </figcaption>
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        className="mt-1 block w-full touch-pan-y"
        role="img"
        aria-label={`Orders per day in ${data.warehouse_id}, with the next ${data.forecast.length} days estimated. Use the left and right arrow keys to read each day.`}
        tabIndex={0}
        onPointerMove={point}
        onPointerLeave={() => setAt(null)}
        onKeyDown={step}
        onBlur={() => setAt(null)}
      >
        <defs>
          <pattern id={pattern} width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(35)">
            <rect width="4" height="4" className="fill-petrol" opacity="0.1" />
            <line x1="1" y1="0" x2="1" y2="4" className="stroke-petrol" strokeWidth="1" opacity="0.5" />
          </pattern>
        </defs>
        {ticks.map((tick) => (
          <g key={tick}>
            <line x1={LEFT} x2={right} y1={y(tick)} y2={y(tick)} className="stroke-line" />
            <text x={LEFT - 6} y={y(tick) + 5} textAnchor="end" className="fill-slate">{tick}</text>
          </g>
        ))}
        <text x={LEFT} y={HEIGHT - 6} className="fill-slate">{day(points[0]!.date)}</text>
        <text x={x(past - 1)} y={HEIGHT - 6} textAnchor="middle" className="fill-slate">Today</text>
        <line x1={x(past - 1)} x2={x(past - 1)} y1={TOP} y2={y(0)} className="stroke-slate" />

        <path d={band} fill={`url(#${pattern})`} />
        {caseNames.length > 0 && (
          <>
            <path d={line("low")} className="fill-none stroke-petrol" strokeWidth="1.5" strokeDasharray="4 3" />
            <path d={line("high")} className="fill-none stroke-petrol" strokeWidth="1.5" strokeDasharray="4 3" />
            {([["low", 0], ["value", 1], ["high", 2]] as const).map(([key, i]) => (
              <text key={key} x={end.x + 6} y={y(end[key]!) + 5} className="fill-ink">{caseNames[i]}</text>
            ))}
          </>
        )}
        <path d={line("value")} className="fill-none stroke-petrol" strokeWidth="2" strokeDasharray="4 3" />
        {segments(points.slice(0, past)).map((run) => (
          <path
            key={run[0]!.i}
            d={run.map((p, n) => `${n ? "L" : "M"}${x(p.i)},${y(p.value)}`).join("")}
            className="fill-none stroke-petrol"
            strokeWidth="2"
            strokeLinejoin="round"
          />
        ))}
        {at !== null && (
          <>
            <line x1={x(at)} x2={x(at)} y1={TOP} y2={y(0)} className="stroke-ink" />
            {chosen!.value !== null && (
              <circle cx={x(at)} cy={y(chosen!.value)} r="4" className="fill-petrol stroke-paper" strokeWidth="2" />
            )}
          </>
        )}
      </svg>
    </figure>
  );
}

function describe(point: Point, caseNames: string[]): string {
  const date = day(point.date);
  if (point.value === null) return `${date}: record missing`;
  if (point.low === undefined) return `${date}: ${units(point.value)} orders`;
  const [low, mid, high] = [point.low, point.value, point.high!].map(units);
  return caseNames.length
    ? `${date}: ${caseNames[0]} ${low}, ${lower(caseNames[1])} ${mid}, ${lower(caseNames[2])} ${high}`
    : `${date}: about ${mid}, likely ${low} to ${high}`;
}

const lower = (name = "") => name.toLowerCase();

/** Break the line where a record is missing, so a gap looks like a gap. */
function segments(points: Point[]): { i: number; value: number }[][] {
  const runs: { i: number; value: number }[][] = [[]];
  points.forEach((point, i) => {
    if (point.value === null) runs.push([]);
    else runs[runs.length - 1]!.push({ i, value: point.value });
  });
  return runs.filter((run) => run.length > 0);
}
