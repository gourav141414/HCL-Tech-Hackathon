import type { ProductForecast, ProductOptions, Risks, WarehouseForecast } from "./api";
import { useData } from "./api";
import { askAddress, MAIN_QUESTION } from "./AskPage";
import { addDays, day, describeEnd, percent, units } from "./format";
import { OptionsSection } from "./OptionsSection";
import { OrdersChart } from "./OrdersChart";
import { goTo, Link } from "./router";
import { SupplySection } from "./SupplySection";
import { CertaintyRow, Headline, Loading, NextLink, Num, Problem, TableBox, Th } from "./ui";

export function ProductPage({ productId, risks }: { productId: string; risks: Risks }) {
  const result = useData<ProductForecast>(`/api/forecasts/${encodeURIComponent(productId)}`);
  const options = useData<ProductOptions>(`/api/options/${encodeURIComponent(productId)}`);
  const risk = risks.products.find((p) => p.product_id === productId);
  if (!risk) {
    return (
      <>
        <h1 className="text-2xl font-medium">There is no product called {productId}</h1>
        <p className="mt-2"><Link href="/" className="text-petrol underline">Go to the risk overview</Link></p>
      </>
    );
  }
  if (result.status === "error") return <Problem message={result.message} retry={result.retry} />;
  if (options.status === "error") return <Problem message={options.message} retry={options.retry} />;
  if (result.status === "loading" || options.status === "loading") return <Loading />;

  const product = result.data;
  const jumped = product.jump_ratio !== null;
  const caseNames = Object.keys(product.case_meanings);
  const priority = risks.priority_order?.product_id;
  const highest = Math.max(
    ...product.warehouses.flatMap((w) => [...w.history.map((d) => d.orders ?? 0), ...w.forecast.map((d) => d.high)]),
  );
  const ids = risks.products.map((p) => p.product_id).sort();

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-x-10 gap-y-3">
        <div className="max-w-[52rem] flex-1 basis-96">
          <Headline second={describeCover(product, risks)}>{describeProduct(product)}</Headline>
        </div>
        <label className="flex items-center gap-2 pt-1">
          Product
          <select
            value={productId}
            onChange={(event) => goTo(`/products/${event.target.value}`)}
            className="rounded border border-slate bg-paper px-2 py-1"
          >
            {ids.map((id) => <option key={id}>{id}</option>)}
          </select>
        </label>
      </div>

      <OptionsSection data={options.data} risk={risk} risks={risks} />

      <section className="mt-8">
        <h2 className="text-xl font-medium">Orders, and what we expect next</h2>
        <p className="mt-1 text-slate">
          Solid lines are recorded orders. {jumped
            ? "The hatched area runs between the three cases below."
            : "Hatched areas are the likely range, based on how far past forecasts missed."}
        </p>
        <div className="mt-3 grid gap-3 lg:grid-cols-3">
          {product.warehouses.map((w) => (
            <OrdersChart key={w.warehouse_id} data={w} max={Math.ceil(highest / 20) * 20} caseNames={caseNames} />
          ))}
        </div>
        <DailyNumbers product={product} />
      </section>

      {product.brief_checks.length > 0 && <BriefTable checks={product.brief_checks} />}

      <section className="mt-8">
        {jumped ? <CaseTable product={product} /> : <WeekTable product={product} />}
      </section>

      <SupplySection product={risk} risks={risks} orders={product.undelivered_orders} />

      <p className="mt-8">
        {priority && priority !== productId ? (
          <NextLink href={`/products/${priority}`}>Compare with {priority}</NextLink>
        ) : (
          <NextLink href={askAddress(MAIN_QUESTION)}>Ask about the whole situation</NextLink>
        )}
      </p>
    </>
  );
}

function BriefTable({ checks }: { checks: ProductForecast["brief_checks"] }) {
  return (
    <section className="mt-8">
      <h2 className="text-xl font-medium">Where the brief and the data differ</h2>
      <p className="mt-1 text-slate">We use the data.</p>
      <TableBox label="Where the brief and the data differ" className="mt-3">
        <table className="w-full min-w-[46rem] border-collapse">
          <thead className="border-b-2 border-ink text-slate">
            <tr><Th>The brief says</Th><Th>The data says</Th></tr>
          </thead>
          <tbody>
            {checks.map((c) => (
              <tr key={c.brief} className="border-t border-line align-top">
                <th scope="row" className="w-[36%] py-1 pr-6 text-left font-normal">{c.brief}</th>
                <td className="py-1">{c.data}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableBox>
    </section>
  );
}

function CaseTable({ product }: { product: ProductForecast }) {
  const names = Object.entries(product.case_meanings);
  return (
    <>
      <h2 className="text-xl font-medium">How long stock lasts in each case</h2>
      <p className="mt-1 text-slate">If nothing new arrives. The priority order is not included, because its size is not given.</p>
      <TableBox label="How long stock lasts in each case" className="mt-3">
        <table className="w-full min-w-[46rem] border-collapse">
          <thead className="border-b-2 border-ink align-top text-slate">
            <CertaintyRow labels={1} estimates={names.length} />
            <tr>
              <Th>Warehouse</Th>
              <Th right>Stock today</Th>
              {names.map(([name, meaning]) => (
                <th key={name} scope="col" className="w-[23%] px-3 py-2 text-right font-normal">
                  <span className="block font-medium text-ink">{name}</span>
                  {meaning}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {product.warehouses.map((w) => (
              <tr key={w.warehouse_id} className="border-t border-line align-top">
                <th scope="row" className="py-1 pr-3 text-left font-normal">{w.warehouse_id}</th>
                <Num>{units(w.stock)}</Num>
                {w.cases.map((c) => (
                  <td key={c.name} className="px-3 py-1 text-right">
                    {describeEnd(c, product.forecast_days)}
                    {c.short_units > 0 && <span className="block font-semibold">{units(c.short_units)} short this week</span>}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </TableBox>
    </>
  );
}

function WeekTable({ product }: { product: ProductForecast }) {
  const from = day(addDays(product.as_of, 1));
  const to = day(addDays(product.as_of, product.shortage_days));
  return (
    <>
      <h2 className="text-xl font-medium">The next {product.shortage_days} days, {from} to {to}</h2>
      <p className="mt-1 text-slate">If nothing new arrives.</p>
      <TableBox label="The next days" className="mt-3">
        <table className="w-full min-w-[46rem] border-collapse">
          <thead className="border-b-2 border-ink text-slate">
            <CertaintyRow labels={1} estimates={5} />
            <tr>
              <Th>Warehouse</Th>
              <Th right>Stock today</Th>
              <Th right>Expected orders</Th>
              <Th right>Likely range</Th>
              <Th right>Short by</Th>
              <Th right>Likely range</Th>
              <Th right>Lasts through</Th>
            </tr>
          </thead>
          <tbody>
            {product.warehouses.map((w) => (
              <tr key={w.warehouse_id} className="border-t border-line">
                <th scope="row" className="py-1 pr-3 text-left font-normal">{w.warehouse_id}</th>
                <Num>{units(w.stock)}</Num>
                <Num>{units(w.expected_orders)}</Num>
                <Num>{range(w.expected_low, w.expected_high)}</Num>
                <Num strong={w.short_units > 0}>{w.short_units > 0 ? units(w.short_units) : "None"}</Num>
                <Num>{w.short_high > 0 ? range(w.short_low, w.short_high) : "None"}</Num>
                <Num>{describeEnd(w, product.forecast_days)}</Num>
              </tr>
            ))}
          </tbody>
        </table>
      </TableBox>
    </>
  );
}

function DailyNumbers({ product }: { product: ProductForecast }) {
  const first = product.warehouses[0]!;
  const cell = (w: WarehouseForecast, i: number) => {
    const past = w.history[i];
    if (past) return past.orders === null ? "Missing" : units(past.orders);
    const next = w.forecast[i - w.history.length]!;
    return `${units(next.units)} (${range(next.low, next.high)})`;
  };
  const dates = [...first.history, ...first.forecast].map((d) => d.date);
  return (
    <details className="mt-3">
      <summary className="cursor-pointer text-petrol underline">Show the daily numbers</summary>
      <div className="mt-2 max-h-80 overflow-auto bg-paper px-5 pb-2">
        <table className="w-full min-w-[36rem] border-collapse">
          <thead className="text-slate">
            <tr>
              <Th>Day</Th>
              {product.warehouses.map((w) => <Th key={w.warehouse_id} right>{w.warehouse_id}</Th>)}
            </tr>
          </thead>
          <tbody>
            {dates.map((date, i) => (
              <tr key={date} className="border-t border-line">
                <th scope="row" className="py-1 pr-3 text-left font-normal">
                  {day(date)}{i >= first.history.length && ", estimate"}
                </th>
                {product.warehouses.map((w) => <Num key={w.warehouse_id}>{cell(w, i)}</Num>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

const range = (low: number, high: number) => `${units(low)} to ${units(high)}`;

function describeProduct(product: ProductForecast): string {
  const { product_id: id, jump_ratio: ratio, shortage_days: days } = product;
  if (ratio !== null) return `${id} orders jumped about ${percent(Math.round((ratio - 1) * 20) / 20)} in the last week.`;
  const short = product.warehouses.reduce((sum, w) => sum + w.short_units, 0);
  return short > 0
    ? `${id} could be about ${units(short)} units short in the next ${days} days.`
    : `${id} is not expected to run short in the next ${days} days.`;
}

/** For the priority product: does stock last to the deadline, even in the worst case? */
function describeCover(product: ProductForecast, risks: Risks): string | null {
  const order = risks.priority_order;
  if (order?.product_id !== product.product_id || product.jump_ratio === null) return null;
  const outBefore = (name: string) =>
    product.warehouses.filter((w) => {
      const c = w.cases.find((item) => item.name === name)!;
      return c.days_of_stock !== null && (c.lasts_through ?? "") < order.due_by;
    });
  const names = Object.keys(product.case_meanings);
  const failing = names.filter((name) => outBefore(name).length > 0);
  const due = `${order.due_by_is_assumed ? "the assumed deadline of " : ""}${day(order.due_by)}`;
  if (failing.length === 0) {
    return `Every warehouse lasts to ${due} in all three cases, before counting the priority order.`;
  }
  const where = outBefore(failing[0]!).map((w) => w.warehouse_id).join(" and ");
  return `${where} would run out before ${due} if it ${failing.map((n) => n.toLowerCase()).join(" or ")}, before counting the priority order.`;
}
