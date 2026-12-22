import { useData, type DataIssue, type Evaluation } from "./api";
import { DataProblems } from "./DataProblems";
import { day, percent } from "./format";
import { Headline, Loading, Num, Problem, TableBox, Th } from "./ui";

export function EvidencePage() {
  const evaluation = useData<Evaluation>("/api/evaluation");
  const problems = useData<{ issues: DataIssue[] }>("/api/data-issues");
  if (evaluation.status === "error") return <Problem message={evaluation.message} retry={evaluation.retry} />;
  if (problems.status === "error") return <Problem message={problems.message} retry={problems.retry} />;
  if (evaluation.status === "loading" || problems.status === "loading") return <Loading />;
  return (
    <>
      <Accuracy result={evaluation.data} />
      <DataProblems issues={problems.data.issues} />
    </>
  );
}

function Accuracy({ result }: { result: Evaluation }) {
  const { methods, weeks, jumped, weekly_deliveries: weekly } = result;
  const ours = methods.find((m) => m.chosen);
  if (!ours) return <h1 className="text-2xl font-medium">No accuracy results to show</h1>;
  const others = methods.filter((m) => !m.chosen);
  const best = others[0];
  const scale = Math.max(...methods.map((m) => m.error));

  return (
    <section>
      <Headline second={jumped[0] && `It missed the sudden jump in ${jumped[0].product_id}, so we show three cases there.`}>
        On past weeks, our forecast was off by about {percent(ours.error)}.
      </Headline>
      <p className="mt-4 max-w-[80ch] text-slate">
        We predicted each of the last {weeks.length} weeks using only the days before it, then compared with real
        orders. The first of those weeks began on {day(weeks[0]!)}.
      </p>

      <TableBox label="Average error of each method" className="mt-4 pt-2">
        <table className="w-full min-w-[46rem] border-collapse">
          <caption className="sr-only">Average error of each forecasting method, best first</caption>
          <thead className="border-b-2 border-ink align-bottom text-slate">
            <tr>
              <Th>Method</Th>
              <th scope="col" colSpan={2} className="w-[34%] px-3 py-2 text-left font-medium">Average error, all products</th>
              {jumped.map((j) => <Th key={j.product_id} right>{j.product_id}, all weeks</Th>)}
              {jumped.map((j) => <Th key={j.product_id} right>{j.product_id}, last week</Th>)}
            </tr>
          </thead>
          <tbody>
            {methods.map((m) => (
              <tr key={m.name} className={`border-t border-line ${m.chosen ? "font-semibold" : ""}`}>
                <th scope="row" className={`py-1.5 pr-3 text-left ${m.chosen ? "font-semibold" : "font-normal"}`}>{m.name}{m.chosen && ", used here"}</th>
                <Num>{percent(m.error, 1)}</Num>
                <td className="w-[26%]">
                  <div className={`h-3 rounded-r ${m.chosen ? "bg-petrol" : "bg-slate/45"}`} style={{ width: `${(m.error / scale) * 100}%` }} />
                </td>
                {jumped.map((j) => <Num key={j.product_id}>{percent(find(j.methods, m.name).error, 1)}</Num>)}
                {jumped.map((j) => <Num key={j.product_id}>{percent(find(j.methods, m.name).last_week_error, 1)}</Num>)}
              </tr>
            ))}
          </tbody>
        </table>
      </TableBox>

      <div className="mt-8 grid gap-x-12 gap-y-6 md:grid-cols-2">
        <div>
          <h2 className="text-xl font-medium">What works</h2>
          <ul className="mt-2 list-disc space-y-2 pl-5">
            {best && (
              <li>
                {percent(ours.error, 1) === percent(best.error, 1)
                  ? `It tied with ${best.name}, at ${percent(best.error, 1)}. We kept ours because it is simpler and easier to explain.`
                  : ours.error < best.error
                  ? `It had the lowest error of the ${methods.length} methods, but only just. The next best was ${best.name}, at ${percent(best.error, 1)}.`
                  : `It is simpler than ${best.name}, which did slightly better at ${percent(best.error, 1)}.`}
              </li>
            )}
            <li>
              The likely range is meant to hold {percent(result.range_share)} of results. It held{" "}
              {percent(result.range.inside / result.range.checked)} ({result.range.inside} of {result.range.checked}).
            </li>
            {weekly.checked > 0 && (
              <li>
                The usual weekly delivery came on the day we expected in {weekly.right} of {weekly.checked} past checks. Its size
                was off by about {percent(weekly.size_error)}.
              </li>
            )}
          </ul>
        </div>
        <div>
          <h2 className="text-xl font-medium">What does not</h2>
          <ul className="mt-2 list-disc space-y-2 pl-5">
            {jumped.map((j) => (
              <li key={j.product_id}>
                In the week {j.product_id} jumped, our error was {percent(find(j.methods, ours.name).last_week_error)}, and{" "}
                {j.range.inside || "none"} of its {j.range.checked} warehouses landed in the likely range. No method saw it coming.
              </li>
            ))}
            {jumped.length > 0 && (
              <li>The three cases are assumptions. No full week has passed since the jump to test them on.</li>
            )}
            {Math.abs(ours.bias) >= 0.005 && (
              <li>
                Its forecasts ran about {describeBias(ours.bias)} overall
                {jumped.map((j) => `, and ${describeBias(find(j.methods, ours.name).bias)} for ${j.product_id}`)}.
              </li>
            )}
            <li>
              Promotions are not used in the forecast. We found no clear effect from past ones, and no future dates are supplied.
            </li>
            <li>We chose the method on the same {weeks.length} weeks shown here, so errors on new weeks may be a little higher.</li>
          </ul>
        </div>
      </div>

      <h2 className="mt-8 text-xl font-medium">What we assumed</h2>
      <p className="mt-1 text-slate">The supplied data does not say, so we chose these.</p>
      <ul className="mt-2 list-disc space-y-2 pl-5">
        {result.assumptions.map((a) => (
          <li key={a.text}>{a.text}{a.setting && <span className="text-slate"> Can be changed in the settings file.</span>}</li>
        ))}
      </ul>
    </section>
  );
}

const describeBias = (bias: number) => `${percent(Math.abs(bias))} too ${bias < 0 ? "low" : "high"}`;

const find = <T extends { name: string }>(list: T[], name: string): T => list.find((m) => m.name === name)!;
