import type { ProductRisk, Risks, UndeliveredOrder } from "./api";
import { addDays, day, units } from "./format";
import { TableBox, Th } from "./ui";

/** How the shortage changes if deliveries arrive, and which supplier orders that counts. */
export function SupplySection({ product, risks, orders }: {
  product: ProductRisk;
  risks: Risks;
  orders: UndeliveredOrder[];
}) {
  const cases = risks.supply_cases;
  const weekEnd = addDays(risks.as_of, risks.shortage_days);
  const short = (value: number) => (value > 0 ? `${units(value)} short` : "None");
  return (
    <section className="mt-8">
      <h2 className="text-xl font-medium">If deliveries arrive</h2>
      <p className="mt-1 text-slate">
        Shortage by {day(weekEnd)} in three separate cases. They are never added together, because they may be the same goods.
      </p>
      <TableBox label="If deliveries arrive" className="mt-3">
        <table className="w-full min-w-[46rem] border-collapse">
          <thead className="border-b-2 border-ink align-top text-slate">
            <tr>
              <Th>Warehouse</Th>
              {cases.map((c) => (
                <th key={c.id} scope="col" className="w-[28%] px-3 py-2 text-right font-normal">
                  <span className="block font-medium text-ink">{c.name}</span>
                  {c.meaning}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {product.warehouses.map((w) => (
              <tr key={w.warehouse_id} className="border-t border-line align-top">
                <th scope="row" className="py-1 pr-3 text-left font-normal">{w.warehouse_id}</th>
                {cases.map((c) => {
                  const result = w.supply[c.id]!;
                  return (
                    <td key={c.id} className="px-3 py-1 text-right">
                      {short(result.short_units)}
                      {result.arrivals.filter((a) => a.date <= weekEnd).map((a) => (
                        <span key={a.date} className="block text-slate">{units(a.units)} arriving {day(a.date)}</span>
                      ))}
                    </td>
                  );
                })}
              </tr>
            ))}
            <tr className="border-t-2 border-ink font-semibold">
              <th scope="row" className="py-1 pr-3 text-left">All warehouses</th>
              {cases.map((c) => <td key={c.id} className="px-3 py-1 text-right">{short(product.short_by_supply[c.id]!)}</td>)}
            </tr>
          </tbody>
        </table>
      </TableBox>

      <h3 className="mt-6 text-lg font-medium">Supplier orders not yet received</h3>
      {orders.length === 0 ? (
        <p className="mt-1 text-slate">There are none for {product.product_id}.</p>
      ) : (
        <TableBox label="Supplier orders not yet received" className="mt-2">
          <table className="w-full min-w-[56rem] border-collapse">
            <thead className="border-b-2 border-ink text-slate">
              <tr>
                <Th>Order</Th>
                <Th>Supplier</Th>
                <Th>Warehouse</Th>
                <Th right>Units ordered</Th>
                <Th right>Promised</Th>
                <Th right>We expect</Th>
                <th scope="col" className="w-[36%] py-2 pl-5 text-left font-medium">Why</th>
              </tr>
            </thead>
            <tbody>
              {orders.map((o) => (
                <tr key={o.po_id} className="border-t border-line align-top">
                  <th scope="row" className="py-1 pr-3 text-left font-normal">{o.po_id}</th>
                  <td className="py-1 pr-3">{o.supplier_id}</td>
                  <td className="py-1 pr-3">{o.warehouse_id}</td>
                  <td className="px-3 py-1 text-right">{units(o.ordered_units)}</td>
                  <td className="px-3 py-1 text-right">{day(o.promised_date)}</td>
                  <td className="px-3 py-1 text-right whitespace-nowrap">{expected(o)}</td>
                  <td className="py-1 pl-5">{o.note}{o.source && ` (${o.source})`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableBox>
      )}
    </section>
  );
}

function expected(order: UndeliveredOrder): string {
  if (!order.expected_by) return "No date";
  if (order.expected_from === order.expected_by) return day(order.expected_by);
  return `${day(order.expected_from!)} to ${day(order.expected_by)}`;
}
