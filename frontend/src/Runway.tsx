import { useEffect, useRef } from "react";
import type { SupplyResult } from "./api";
import { addDays, day, daysBetween, describeEnd, units } from "./format";

let drawnBefore = false; // the bars draw once, when the app opens

/** One row of the stock runway: the days ahead that stock and deliveries cover. */
export function RunwayBar({ result, asOf, days, week, due }: {
  result: SupplyResult;
  asOf: string;
  days: number;
  week: number;
  due: string | null;
}) {
  const draw = useRef(!drawnBefore);
  useEffect(() => { drawnBefore = true; }, []);
  const at = (value: number) => `${(value / days) * 100}%`;
  const coming = result.arrivals.map((a) => `${units(a.units)} on ${day(a.date)}`).join(", ");
  const end = describeEnd(result, days);

  return (
    <div className="relative h-7">
      <span className="sr-only">
        {end === "Out now" ? "Out of stock now" : `Stock lasts: ${end}`}
        {coming && `. Deliveries expected: ${coming}`}
      </span>
      <div aria-hidden="true" className="absolute inset-y-0 border-l border-slate/50" style={{ left: at(week) }} />
      <div aria-hidden="true" className={`absolute inset-0 ${draw.current ? "runway-draw" : ""}`}>
        <div className="absolute inset-x-0 top-1/2 -mt-px h-0.5 bg-red" />
        {result.bars.map((bar) => (
          <div
            key={bar.start}
            data-bar={bar.sure ? "sure" : "maybe"}
            className={`absolute top-1/2 h-3.5 -translate-y-1/2 ${bar.sure ? "bg-petrol" : "fill-estimate"}`}
            style={{ left: at(bar.start), width: at(bar.end - bar.start) }}
          />
        ))}
        {result.arrivals.map((a) => (
          <div key={a.date} className="absolute inset-y-0.5 w-[3px] bg-ink" style={{ left: at(daysBetween(asOf, a.date) - 1) }} />
        ))}
      </div>
      {due && (
        <div
          aria-hidden="true"
          className="absolute inset-y-0 -ml-px border-l-2 border-dashed border-ink"
          style={{ left: at(daysBetween(asOf, due)) }}
        />
      )}
    </div>
  );
}

/** Dates above the bars. Each label sits over the day it names. */
export function RunwayDates({ asOf, days, week }: { asOf: string; days: number; week: number }) {
  return (
    <div className="flex justify-between font-normal">
      <span>{day(addDays(asOf, 1))}</span>
      <span className="-translate-x-1/2">{day(addDays(asOf, week))}</span>
      <span>{day(addDays(asOf, days))}</span>
    </div>
  );
}

export function RunwayLegend({ deliveries, due }: { deliveries: boolean; due: string | null }) {
  return (
    <ul className="flex flex-wrap gap-x-6 gap-y-1 text-slate">
      <Key swatch={<span className="h-3.5 w-7 bg-petrol" />}>Covered by today's stock</Key>
      <Key swatch={<span className="fill-estimate h-3.5 w-7" />}>
        {deliveries ? "May be covered, if orders are low or deliveries come" : "May be covered, if orders are low"}
      </Key>
      <Key swatch={<span className="h-0.5 w-7 bg-red" />}>No stock</Key>
      {deliveries && <Key swatch={<span className="h-5 w-[3px] bg-ink" />}>Delivery expected</Key>}
      {due && <Key swatch={<span className="h-5 border-l-2 border-dashed border-ink" />}>{due}</Key>}
    </ul>
  );
}

function Key({ swatch, children }: { swatch: React.ReactNode; children: React.ReactNode }) {
  return <li className="flex items-center gap-2"><span aria-hidden="true" className="flex items-center">{swatch}</span>{children}</li>;
}
