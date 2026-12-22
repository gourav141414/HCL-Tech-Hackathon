import { useState, type FormEvent } from "react";
import { useData, type Option, type ProductOptions, type ProductRisk, type PromiseAnswer, type Risks } from "./api";
import { addDays, day, daysBetween, units } from "./format";
import { RunwayDates } from "./Runway";
import { TableBox, Th } from "./ui";

const IN_TIME = { yes: "Yes", maybe: "Not certain", no: "No" };

/** What the planner could do. The app lists options; a person decides. */
export function OptionsSection({ data, risk, risks }: { data: ProductOptions; risk: ProductRisk; risks: Risks }) {
  if (data.options.length === 0) return null;
  const order = risks.priority_order?.product_id === data.product_id ? risks.priority_order : null;
  return (
    <section className="mt-6">
      <h2 className="text-xl font-medium">What to do next</h2>
      <ol className="mt-2 list-decimal space-y-1 pl-6">
        {data.next_steps.map((s) => (
          <li key={s.step}>{s.step}{s.sources && <span className="text-slate"> {s.sources}</span>}</li>
        ))}
      </ol>
      {risk.short_units > 0 && <EscalationNote risk={risk} risks={risks} />}

      <h2 className="mt-8 text-xl font-medium">Options</h2>
      <p className="mt-1 text-slate">
        Solid bars are set by company policy, and hatched bars are only likely. A person must approve any transfer, purchase or promise.
      </p>
      <TableBox label="Options" className="mt-3">
        <table className="w-full min-w-[62rem] border-collapse">
          <thead className="border-b-2 border-ink align-bottom text-slate">
            <tr className="text-left">
              <Th>Option</Th>
              <Th right>Units</Th>
              <th scope="col" className="w-[29%] px-3 pt-2 pb-1 font-medium">
                Could arrive
                <RunwayDates asOf={risks.as_of} days={risks.forecast_days} week={risks.shortage_days} />
              </th>
              {order && <Th>By {day(order.due_by)}?</Th>}
              <th scope="col" className="w-[13%] py-2 pr-3 font-medium">Extra cost</th>
              <th scope="col" className="w-[29%] py-2 font-medium">Check first</th>
            </tr>
          </thead>
          <tbody>
            {data.options.map((o) => (
              <tr key={o.title} className="border-t border-line align-top">
                <th scope="row" className="py-2 pr-3 text-left font-semibold">{o.title}</th>
                <td className="px-3 py-2 text-right">{describeUnits(o)}</td>
                <td className="px-3">
                  <Arrival option={o} asOf={risks.as_of} days={risks.forecast_days} due={order?.due_by ?? null} />
                </td>
                {order && (
                  <td className={`py-2 pr-3 whitespace-nowrap ${o.in_time === "yes" ? "font-semibold" : ""}`}>
                    {o.in_time ? IN_TIME[o.in_time] : "Not known"}
                  </td>
                )}
                <td className="py-2 pr-3">{o.units !== 0 && o.extra_cost}</td>
                <td className="py-2">{o.check_first}{o.sources && <span className="block text-slate">{o.sources}</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableBox>
      {order && <p className="mt-2 text-slate">The dashed line is the {day(order.due_by)} deadline{order.due_by_is_assumed && ", which is our assumption"}.</p>}

      {order && data.promise_limits.length > 0 && <PromiseCheck data={data} due={order.due_by} risks={risks} />}
    </section>
  );
}

function describeUnits(option: Option): string {
  if (option.units === null) return "Ask";
  if (option.units === 0) return "None";
  return option.kind === "transfer" ? `Up to ${units(option.units)}` : units(option.units);
}

function Arrival({ option, asOf, days, due }: { option: Option; asOf: string; days: number; due: string | null }) {
  const at = (value: number) => Math.min(100, Math.max(0, (value / days) * 100));
  const { arrives_from: first, arrives_by: last } = option;
  const left = first ? at(daysBetween(asOf, first) - 1) : 0;
  const right = last ? at(daysBetween(asOf, last)) : 0;
  return (
    <div className="relative h-full min-h-14">
      {due && <div aria-hidden="true" className="absolute inset-y-0 -ml-px border-l-2 border-dashed border-ink" style={{ left: `${at(daysBetween(asOf, due))}%` }} />}
      {first && last ? (
        <>
          <div
            aria-hidden="true"
            data-arrival={option.firm ? "firm" : "likely"}
            className={`absolute top-3 h-3.5 ${option.firm ? "bg-petrol" : "fill-estimate"}`}
            style={{ left: `${left}%`, width: `${right - left}%` }}
          />
          <span
            className="absolute top-7 bg-paper pr-1 whitespace-nowrap"
            style={left > 60 ? { right: 0 } : { left: `${left}%` }}
          >
            {first === last ? day(first) : `${day(first)} to ${day(last)}`}
          </span>
        </>
      ) : (
        <span className="absolute top-2 bg-paper pr-1 text-slate">{option.units === 0 ? "Not possible" : "No date"}</span>
      )}
    </div>
  );
}

/** DOC-009 asks for four things: product, location, estimated quantity and caveats. */
function EscalationNote({ risk, risks }: { risk: ProductRisk; risks: Risks }) {
  const sum = (key: "short_low" | "short_high") => risk.warehouses.reduce((total, w) => total + w[key], 0);
  const short = risk.warehouses.filter((w) => w.short_units > 0);
  const weekly = risk.short_by_supply.weekly;
  const lines: [string, string][] = [
    ["Product", risk.product_id],
    ["Location", short.map((w) => `${w.warehouse_id} (${units(w.short_units)} short)`).join(", ")],
    ["Quantity", `About ${units(risk.short_units)} units by ${day(addDays(risks.as_of, risks.shortage_days))}, likely ${units(sum("short_low"))} to ${units(sum("short_high"))}`],
    ["Caveats", `This is an estimate from past orders, and assumes nothing arrives.${weekly === undefined ? "" : ` If the usual weekly deliveries come, it is about ${units(weekly)}.`}`],
  ];
  return (
    <div className="mt-4 bg-paper px-5 py-3">
      <h3 className="font-semibold">Escalation note, ready to send <span className="font-normal text-slate">DOC-009</span></h3>
      <dl className="mt-1 grid grid-cols-[6rem_1fr] gap-x-3">
        {lines.map(([label, text]) => (
          <div key={label} className="contents"><dt className="text-slate">{label}</dt><dd>{text}</dd></div>
        ))}
      </dl>
    </div>
  );
}

function PromiseCheck({ data, due, risks }: { data: ProductOptions; due: string; risks: Risks }) {
  const [question, setQuestion] = useState<string | null>(null);
  const limits = data.promise_limits;
  const field = "mt-1 block h-9 rounded border border-slate bg-paper px-2";

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setQuestion(new URLSearchParams([...form].map(([k, v]) => [k, String(v)])).toString());
  }

  return (
    <>
      <h2 className="mt-8 text-xl font-medium">How much can we promise?</h2>
      <p className="mt-1 text-slate">
        The order's quantity and warehouse are not in the data, so enter them here. We assume each warehouse keeps at
        least {data.keeps_days.own} days of its own forecast, and {data.keeps_days.transfer} days before it sends stock to another. Both can be changed in the settings file.
      </p>
      <div className="mt-3 grid items-start gap-3 lg:grid-cols-2">
        <div className="bg-paper px-5 py-4">
          <form onSubmit={submit} className="flex flex-wrap items-end gap-4">
            <label>Units<input name="quantity" type="number" min={1} max={100000} step={1} required defaultValue={300} className={`${field} w-28`} /></label>
            <label>
              Warehouse
              <select name="warehouse" className={field}>{limits.map((l) => <option key={l.warehouse_id}>{l.warehouse_id}</option>)}</select>
            </label>
            <label>
              Needed by
              <input name="due" type="date" required defaultValue={due} min={addDays(risks.as_of, 1)} max={addDays(risks.as_of, risks.forecast_days)} className={field} />
            </label>
            <button type="submit" className="cursor-pointer rounded bg-petrol h-9 px-4 font-medium text-paper">Check</button>
          </form>
          {question && <Answer path={`/api/promise/${data.product_id}?${question}`} />}
        </div>
        <TableBox label="Most we can promise">
          <table className="w-full border-collapse">
            <caption className="pt-3 pb-1 text-left font-semibold">Most we can promise by {day(due)}</caption>
            <thead className="border-b-2 border-ink align-bottom text-slate">
              <tr>
                <Th>Warehouse</Th>
                <Th right wide>Own stock</Th>
                <Th right wide>With a transfer</Th>
                <Th right wide>If doubtful stock is there</Th>
              </tr>
            </thead>
            <tbody>
              {limits.map((l) => (
                <tr key={l.warehouse_id} className="border-t border-line">
                  <th scope="row" className="py-1 pr-3 text-left font-normal whitespace-nowrap">{l.warehouse_id}</th>
                  <td className="px-3 py-1 text-right">{units(l.own_sure)}</td>
                  <td className="px-3 py-1 text-right font-semibold">{units(l.own_sure + l.transfer_sure)}</td>
                  <td className="px-3 py-1 text-right">{units(l.own_max + l.transfer_max)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="py-2 text-slate">These share the same spare stock, so do not add the rows together.</p>
        </TableBox>
      </div>
    </>
  );
}

function Answer({ path }: { path: string }) {
  const result = useData<PromiseAnswer>(path);
  return (
    <div role="status" className="mt-4 min-h-24 border-t border-line pt-3">
      {result.status === "loading" && "Checking"}
      {result.status === "error" && (
        <>
          <p>{result.message}</p>
          <button type="button" onClick={result.retry} className="cursor-pointer text-petrol underline">Try again</button>
        </>
      )}
      {result.status === "ready" && (
        <>
          <p className="text-xl font-medium">{result.data.answer}</p>
          {result.data.notes.map((note) => <p key={note} className="mt-1">{note}</p>)}
          <p className="mt-1 text-slate">An authorised person must approve the promise. DOC-017</p>
        </>
      )}
    </div>
  );
}
