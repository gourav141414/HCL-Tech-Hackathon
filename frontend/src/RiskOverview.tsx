import { useState } from "react";
import type { Level, PriorityOrder, ProductRisk, Risks } from "./api";
import { addDays, day, describeEnd, units } from "./format";
import { Link } from "./router";
import { RunwayBar, RunwayDates, RunwayLegend } from "./Runway";
import { Headline, TableBox, Th } from "./ui";

const LEVEL_STYLE: Record<Level, string> = {
  Critical: "font-semibold text-red",
  High: "font-semibold text-amber",
  Watch: "text-slate",
  OK: "text-slate",
};

const COUNT_WORDS = ["no", "one", "two", "three", "four", "five"];

export function RiskOverview({ risks }: { risks: Risks }) {
  const [showAll, setShowAll] = useState(false);
  const [supplyId, setSupplyId] = useState(risks.supply_cases[0]?.id);
  const { products, priority_order: order } = risks;
  const top = products[0];
  const supply = risks.supply_cases.find((c) => c.id === supplyId);

  if (!top || !supply) {
    return (
      <>
        <h1 className="text-2xl font-medium">No products to show</h1>
        <p className="mt-2 text-slate">The results are empty. Run `make data`, then reload this page.</p>
      </>
    );
  }

  const priority = products.find((p) => p.product_id === order?.product_id);
  const urgent = products.filter(
    (p) => p === priority || p.warehouses.some((w) => w.level === "Critical"),
  );
  const shown = showAll ? products : urgent;
  const to = day(addDays(risks.as_of, risks.shortage_days));

  return (
    <section>
      <Headline second={priority && order && describePriority(priority, order, risks)}>
        {describeTop(top, risks.shortage_days)}
      </Headline>
      {products[1] && isClose(top.short_units, products[1].short_units) && (
        <p className="mt-2 max-w-[80ch]">{describeRunnerUp(top, products[1])}</p>
      )}

      <div className="mt-4 flex flex-wrap items-center justify-between gap-x-8 gap-y-2">
        <Choices
          label="Deliveries"
          name="supply"
          options={risks.supply_cases.map((c) => [c.id, c.name])}
          value={supply.id}
          onChange={setSupplyId}
        />
        <Choices
          label="Products to show"
          name="products"
          options={[["urgent", "Critical and priority"], ["all", `All ${products.length} products`]]}
          value={showAll ? "all" : "urgent"}
          onChange={(value) => setShowAll(value === "all")}
        />
      </div>
      <p className="mt-1 text-slate">{supply.meaning} {describeSupply(top, products, supply.id)}</p>

      <TableBox label="Stock runway" className="mt-2">
        <table className="w-full min-w-[56rem] border-collapse">
          <caption className="sr-only">
            How long stock lasts by product and warehouse. {supply.name}. Largest shortage first.
          </caption>
          <thead className="text-slate">
            <tr className="text-left align-bottom">
              <Th>Product</Th>
              <Th>Warehouse</Th>
              <Th right>Stock today</Th>
              <th scope="col" className="w-[42%] px-3 pt-2 pb-1 font-medium">
                <span className="sr-only">Days covered</span>
                <RunwayDates asOf={risks.as_of} days={risks.forecast_days} week={risks.shortage_days} />
              </th>
              <Th right>Lasts through</Th>
              <Th right>Short by {to}</Th>
              <th scope="col" className="py-2 pl-3 font-medium">Level</th>
            </tr>
          </thead>
          {shown.map((product) => (
            <ProductRows
              key={product.product_id}
              product={product}
              supplyId={supply.id}
              order={product === priority ? order : null}
              risks={risks}
            />
          ))}
        </table>
      </TableBox>

      <div className="mt-3 space-y-1 text-slate">
        <RunwayLegend
          deliveries={supply.id !== "none"}
          due={priority && order ? `${order.product_id} order due ${day(order.due_by)}${order.due_by_is_assumed ? ", assumed" : ""}` : null}
        />
        <p>Critical means under 2 days of stock, High under 7, Watch under 14. The order of products does not change with deliveries.</p>
      </div>
    </section>
  );
}

function ProductRows({ product, supplyId, order, risks }: {
  product: ProductRisk;
  supplyId: string;
  order: PriorityOrder | null;
  risks: Risks;
}) {
  const short = product.short_by_supply[supplyId]!;
  return (
    <tbody className="border-t-2 border-ink">
      {product.warehouses.map((row, index) => {
        const result = row.supply[supplyId]!;
        return (
          <tr key={row.warehouse_id} className={index ? "border-t border-line" : ""}>
            {index === 0 && (
              <th scope="rowgroup" rowSpan={product.warehouses.length} className="pr-3 text-left align-top">
                <Link
                  href={`/products/${product.product_id}`}
                  className="text-2xl font-semibold text-petrol underline decoration-1 underline-offset-4"
                >
                  {product.product_id}
                </Link>
                <span className="block font-normal">{short > 0 ? `${units(short)} short` : "No shortage"}</span>
                {order && <span className="block font-normal whitespace-nowrap text-slate">Order due {day(order.due_by)}</span>}
              </th>
            )}
            <td className="pr-3 whitespace-nowrap">{row.warehouse_id}</td>
            <td className="px-3 text-right">{units(row.stock)}</td>
            <td className="px-3">
              <RunwayBar
                result={result}
                asOf={risks.as_of}
                days={risks.forecast_days}
                week={risks.shortage_days}
                due={order?.due_by ?? null}
              />
            </td>
            <td className="px-3 text-right whitespace-nowrap">{describeEnd(result, risks.forecast_days)}</td>
            <td className={`px-3 text-right ${result.short_units > 0 ? "font-semibold" : ""}`}>
              {result.short_units > 0 ? units(result.short_units) : "None"}
            </td>
            <td className={`pl-3 ${LEVEL_STYLE[result.level]}`}>{result.level}</td>
          </tr>
        );
      })}
    </tbody>
  );
}

function Choices({ label, name, options, value, onChange }: {
  label: string;
  name: string;
  options: [string, string][];
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <fieldset className="flex flex-wrap gap-x-5 gap-y-1">
      <legend className="sr-only">{label}</legend>
      {options.map(([id, text]) => (
        <label key={id} className="flex cursor-pointer items-center gap-2">
          <input type="radio" name={name} checked={id === value} onChange={() => onChange(id)} className="size-4 accent-petrol" />
          {text}
        </label>
      ))}
    </fieldset>
  );
}

/** Say whether deliveries change the main finding. */
function describeSupply(top: ProductRisk, products: ProductRisk[], supplyId: string): string {
  if (supplyId === "none" || top.short_units <= 0) return "";
  const worst = products.reduce((a, b) => (b.short_by_supply[supplyId]! > a.short_by_supply[supplyId]! ? b : a), top);
  const short = worst.short_by_supply[supplyId]!;
  if (short <= 0) return "No product would then run short this week.";
  return `${worst.product_id} is ${worst === top ? "still" : "then"} the most short, by about ${units(short)} units.`;
}

function describeTop(top: ProductRisk, days: number): string {
  const count = top.warehouses.length;
  const every = count === 2 ? "both" : `all ${COUNT_WORDS[count] ?? count}`;
  if (top.short_units <= 0) return `No product is expected to run short in the next ${days} days.`;
  if (top.stock === 0 && count > 1) {
    return `${top.product_id} is out of stock in ${every} warehouses.`;
  }
  return `${top.product_id} could be about ${units(top.short_units)} units short in the next ${days} days.`;
}

/** Shortages within 10% of each other are too close to call, because a week's forecast can miss by about that much. */
const isClose = (most: number, next: number) => next > 0 && next >= most * 0.9;

function describeRunnerUp(top: ProductRisk, next: ProductRisk): string {
  const [first, second] = [top.product_id, next.product_id];
  const value = (p: ProductRisk) => `INR\u00a0${units(p.short_value_inr / 1000)}k`;
  const orders = [top, next].map((p) => p.short_by_supply.orders ?? p.short_units) as [number, number];
  return [
    `${first} and ${second} are close: about ${units(top.short_units)} and ${units(next.short_units)} units short.`,
    next.short_value_inr > top.short_value_inr && `By value ${second} is ahead, at ${value(next)} against ${value(top)}.`,
    orders[0] > orders[1] && !isClose(...orders)
      && `${first} is clearly worse only once open orders are counted: ${units(orders[0])} against ${units(orders[1])} units.`,
  ].filter(Boolean).join(" ");
}

function describePriority(product: ProductRisk, order: PriorityOrder, risks: Risks): string {
  const due = `a priority order is due by ${day(order.due_by)}${order.due_by_is_assumed ? " (our assumption)" : ""}`;
  return product.short_units > 0
    ? `${product.product_id} could be about ${units(product.short_units)} units short, and ${due}.`
    : `${product.product_id} can cover the next ${risks.shortage_days} days, but ${due}.`;
}
