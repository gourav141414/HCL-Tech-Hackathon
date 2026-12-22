import { useEffect } from "react";
import { useData, type Risks } from "./api";
import { AskPage } from "./AskPage";
import { EvidencePage } from "./EvidencePage";
import { day } from "./format";
import { ProductPage } from "./ProductPage";
import { RiskOverview } from "./RiskOverview";
import { Link, usePath } from "./router";
import { Loading, Problem } from "./ui";

export function App() {
  const path = usePath();
  const risks = useData<Risks>("/api/risks");
  const product = path.match(/^\/products\/([^/]+)$/)?.[1];

  useEffect(() => {
    const page = product ?? ({ "/ask": "Ask", "/evidence": "Evidence" }[path] ?? null);
    document.title = page ? `${page} | Supply risk` : "Supply risk";
  }, [path, product]);

  return (
    <>
      <header className="border-b border-line bg-paper">
        <div className="mx-auto flex min-h-12 max-w-6xl flex-wrap items-center gap-x-8 px-6">
          <span className="py-2 text-lg font-semibold">Supply risk</span>
          <nav className="flex gap-6 self-stretch">
            <NavLink href="/" current={path === "/"}>Risk overview</NavLink>
            <NavLink href="/ask" current={path === "/ask"}>Ask</NavLink>
            <NavLink href="/evidence" current={path === "/evidence"}>Evidence</NavLink>
          </nav>
          {risks.status === "ready" && (
            <span className="ml-auto py-2 text-slate">Stock as of {day(risks.data.as_of, "long")}</span>
          )}
        </div>
      </header>
      <main className="mx-auto min-h-screen max-w-6xl px-6 py-6">{page()}</main>
    </>
  );

  function page() {
    if (risks.status === "loading") return <Loading />;
    if (risks.status === "error") return <Problem message={risks.message} retry={risks.retry} />;
    if (path === "/") return <RiskOverview risks={risks.data} />;
    if (path === "/ask") {
      const question = new URLSearchParams(window.location.search).get("q")?.trim() ?? "";
      return <AskPage key={question} question={question} priority={risks.data.priority_order?.product_id ?? null} />;
    }
    if (path === "/evidence") return <EvidencePage />;
    if (product) return <ProductPage key={product} productId={product} risks={risks.data} />;
    return (
      <>
        <h1 className="text-2xl font-medium">There is no page at this address</h1>
        <p className="mt-2"><Link href="/" className="text-petrol underline">Go to the risk overview</Link></p>
      </>
    );
  }
}

function NavLink({ href, current, children }: { href: string; current: boolean; children: string }) {
  return (
    <Link
      href={href}
      aria-current={current ? "page" : undefined}
      className={`flex items-center border-b-3 pt-[3px] ${current ? "border-petrol font-medium" : "border-transparent text-slate hover:text-ink"}`}
    >
      {children}
    </Link>
  );
}
