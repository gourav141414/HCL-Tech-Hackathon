import type { DataIssue } from "./api";

export function DataProblems({ issues }: { issues: DataIssue[] }) {
  return (
    <section className="mt-12">
      <h2 className="text-2xl font-medium">Problems in the data</h2>
      {issues.length === 0 ? (
        <p className="mt-2 text-slate">No problems found.</p>
      ) : (
        <>
          <p className="mt-1 text-slate">We flag these and leave the records unchanged. Select one to see its records.</p>
          <ul className="mt-4 border-t-2 border-ink bg-paper">
            {issues.map((issue) => (
              <li key={issue.code} className="border-b border-line">
                <details>
                  <summary className="grid cursor-pointer grid-cols-[3rem_1fr] gap-x-3 px-5 py-2 hover:bg-floor">
                    <span className="text-right text-xl font-semibold">{issue.count}</span>
                    <span>
                      <span className="block font-medium">{issue.title}</span>
                      <span className="block text-slate">{issue.action}</span>
                    </span>
                  </summary>
                  <ul className="max-h-72 overflow-y-auto border-t border-line py-2 pr-5 pl-20">
                    {issue.records.map((item) => (
                      <li key={item.record + item.detail} className="grid gap-x-6 py-0.5 sm:grid-cols-[15rem_1fr]">
                        <span>{item.record}</span>
                        <span className="text-slate">{item.detail}</span>
                      </li>
                    ))}
                  </ul>
                </details>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
