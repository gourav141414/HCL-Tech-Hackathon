import { useCallback, useEffect, useState } from "react";

export type Level = "Critical" | "High" | "Watch" | "OK";

export interface WarehouseRisk {
  warehouse_id: string;
  stock: number;
  expected_orders: number;
  expected_low: number;
  expected_high: number;
  short_units: number;
  short_low: number;
  short_high: number;
  days_of_stock: number | null;
  lasts_through: string | null;
  level: Level;
  supply: Record<string, SupplyResult>;
}

/** The result for one warehouse in one supply case. */
export interface SupplyResult {
  short_units: number;
  days_of_stock: number | null;
  lasts_through: string | null;
  level: Level;
  arrivals: { date: string; units: number }[];
  bars: { start: number; end: number; sure: boolean }[];
}

export interface UndeliveredOrder {
  po_id: string;
  supplier_id: string;
  warehouse_id: string;
  promised_date: string;
  ordered_units: number;
  expected_from: string | null;
  expected_by: string | null;
  note: string;
  source: string | null;
}

export interface ProductRisk {
  product_id: string;
  short_units: number;
  short_value_inr: number;
  short_by_supply: Record<string, number>;
  stock: number;
  warehouses: WarehouseRisk[];
}

export interface PriorityOrder {
  product_id: string;
  source: string;
  due_by: string;
  due_by_is_assumed: boolean;
}

export interface Risks {
  as_of: string;
  method: string;
  shortage_days: number;
  forecast_days: number;
  priority_order: PriorityOrder | null;
  supply_cases: { id: string; name: string; meaning: string }[];
  products: ProductRisk[];
}

export interface CaseResult {
  name: string;
  expected_orders: number;
  short_units: number;
  days_of_stock: number | null;
  lasts_through: string | null;
  level: Level;
}

export interface WarehouseForecast extends Omit<WarehouseRisk, "supply"> {
  history: { date: string; orders: number | null }[];
  forecast: { date: string; units: number; low: number; high: number }[];
  cases: CaseResult[];
}

export interface ProductForecast {
  product_id: string;
  as_of: string;
  method: string;
  shortage_days: number;
  forecast_days: number;
  jump_ratio: number | null;
  case_meanings: Record<string, string>;
  warehouses: WarehouseForecast[];
  brief_checks: { brief: string; data: string }[];
  undelivered_orders: UndeliveredOrder[];
}

export interface Option {
  kind: "transfer" | "wait" | "offer" | "order" | "chase";
  title: string;
  units: number | null;
  arrives_from: string | null;
  arrives_by: string | null;
  firm: number;
  in_time: "yes" | "maybe" | "no" | null;
  extra_cost: string;
  check_first: string;
  sources: string;
}

export interface PromiseLimit {
  warehouse_id: string;
  own_sure: number;
  own_max: number;
  transfer_sure: number;
  transfer_max: number;
}

export interface ProductOptions {
  product_id: string;
  options: Option[];
  next_steps: { step: string; sources: string }[];
  promise_limits: PromiseLimit[];
  keeps_days: { own: number; transfer: number };
}

export interface PromiseAnswer {
  status: "yes" | "transfer" | "count" | "no";
  answer: string;
  notes: string[];
}

export interface Fact {
  text: string;
  detail: string | null;
  quote: string | null;
  sources: { label: string; document_id: string | null; href: string | null }[];
}

export interface SourceDocument {
  document_id: string;
  document_type: string;
  title: string;
  effective_date: string;
  product_or_supplier: string;
  status: string;
  document_text: string;
}

export interface AskAnswer {
  read_as: string | null;
  headline: string;
  second: string | null;
  parts: { name: string; meaning: string; facts: Fact[] }[];
  documents: SourceDocument[];
}

export interface MethodScore {
  name: string;
  error: number;
  bias: number;
}

export interface Evaluation {
  weeks: string[];
  methods: (MethodScore & { chosen: boolean; weeks: number[] })[];
  range_share: number;
  range: { inside: number; checked: number };
  jumped: {
    product_id: string;
    ratio: number;
    methods: (MethodScore & { last_week_error: number })[];
    range: { inside: number; checked: number };
  }[];
  weekly_deliveries: { right: number; checked: number; size_error: number };
  assumptions: { text: string; setting: string | null }[];
}

export interface DataIssue {
  code: string;
  title: string;
  action: string;
  count: number;
  records: { record: string; detail: string }[];
}

async function get(path: string): Promise<unknown> {
  let response: Response;
  try {
    response = await fetch(path);
  } catch {
    throw new Error("The server is not responding. Check that it is running.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(
      typeof body?.detail === "string"
        ? body.detail
        : `The server returned an error (${response.status}). Check that it is running.`,
    );
  }
  return response.json();
}

export type Loaded<T> =
  | { status: "loading" }
  | { status: "error"; message: string; retry: () => void }
  | { status: "ready"; data: T };

/** Results only change when the data is reloaded, so each answer is kept until the page is refreshed. */
const answers = new Map<string, unknown>();
export const forgetAnswers = () => answers.clear();

export function useData<T>(path: string): Loaded<T> {
  const [failure, setFailure] = useState<{ path: string; message: string } | null>(null);
  const [, redraw] = useState(0);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (answers.has(path)) return;
    let current = true;
    get(path).then(
      (data) => {
        answers.set(path, data);
        if (current) redraw((n) => n + 1);
      },
      (error: Error) => current && setFailure({ path, message: error.message }),
    );
    return () => {
      current = false;
    };
  }, [path, attempt]);

  const retry = useCallback(() => {
    setFailure(null);
    setAttempt((n) => n + 1);
  }, []);

  if (answers.has(path)) return { status: "ready", data: answers.get(path) as T };
  if (failure?.path === path) return { status: "error", message: failure.message, retry };
  return { status: "loading" };
}
