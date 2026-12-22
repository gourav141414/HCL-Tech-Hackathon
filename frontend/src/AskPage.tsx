import { Fragment, useState, type FormEvent, type KeyboardEvent } from "react";
import { useData, type AskAnswer, type Fact, type SourceDocument } from "./api";
import { day } from "./format";
import { goTo, Link } from "./router";
import { Headline, Loading, NextLink, Problem } from "./ui";

export const MAIN_QUESTION =
  "Which product is most at risk next week, what do the latest supplier communications tell us, and what practical options should we consider before the customer deadline?";
export const askAddress = (question: string) => `/ask?q=${encodeURIComponent(question)}`;

/** Parts we are sure of get a solid line, and parts that could change get a hatched one. */
const LINES: Record<string, string> = {
  Confirmed: "rule-sure", Estimate: "rule-estimate", "Suppliers say": "rule-estimate", Options: "rule-estimate",
};

export function AskPage({ question, priority }: { question: string; priority: string | null }) {
  const suggestions = [MAIN_QUESTION, ...(priority ? [`How much ${priority} can we promise the customer?`] : [])];

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const asked = String(new FormData(event.currentTarget).get("question")).trim();
    if (asked) goTo(askAddress(asked));
  }
  function submitOnEnter(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter" || event.shiftKey) return;
    event.preventDefault();
    event.currentTarget.form?.requestSubmit();
  }

  return (
    <>
      {!question && <Headline>Ask about shortages{priority && ` or the ${priority} customer order`}</Headline>}
      <form onSubmit={submit} className={`flex items-end gap-3 ${question ? "" : "mt-4"}`}>
        <label className="flex-1">
          Your question
          <textarea
            name="question" rows={2} required minLength={3} maxLength={300} defaultValue={question} onKeyDown={submitOnEnter}
            className="mt-1 block w-full resize-none rounded border border-slate bg-paper px-3 py-1.5"
          />
        </label>
        <button type="submit" className="cursor-pointer rounded bg-petrol px-5 py-2 font-medium text-paper">Ask</button>
      </form>
      {question ? (
        <Answer question={question} suggestions={suggestions} />
      ) : (
        <>
          <p className="mt-6 font-medium">Questions you can ask</p>
          <Suggestions questions={suggestions} />
        </>
      )}
    </>
  );
}

function Answer({ question, suggestions }: { question: string; suggestions: string[] }) {
  const result = useData<AskAnswer>(`/api/ask?question=${encodeURIComponent(question)}`);
  if (result.status === "loading") return <div className="mt-6"><Loading /></div>;
  if (result.status === "error") return <div className="mt-6"><Problem message={result.message} retry={result.retry} /></div>;
  return <AnswerSheet data={result.data} suggestions={suggestions} />;
}

function Suggestions({ questions }: { questions: string[] }) {
  return (
    <ul className="mt-1 max-w-[52rem] space-y-2">
      {questions.map((q) => (
        <li key={q}><Link href={askAddress(q)} className="text-petrol underline">{q}</Link></li>
      ))}
    </ul>
  );
}

function AnswerSheet({ data, suggestions }: { data: AskAnswer; suggestions: string[] }) {
  return (
    <div className="mt-5">
      {data.read_as && <p className="text-slate">We read this as: {data.read_as}</p>}
      <Headline second={data.second}>{data.headline}</Headline>
      {!data.read_as && (
        <>
          <p className="mt-4 font-medium">Questions you can ask</p>
          <Suggestions questions={suggestions} />
        </>
      )}
      {data.parts.length > 0 && (
        <div className="mt-5 bg-paper px-5">
          {data.parts.map((part) => (
            <section key={part.name} className="grid gap-x-6 gap-y-2 border-t border-line py-3 first:border-t-0 sm:grid-cols-[9.5rem_1fr]">
              <div>
                <h2 className="font-semibold">{part.name}</h2>
                {LINES[part.name] && <div aria-hidden="true" className={`my-1 ${LINES[part.name]}`} />}
                <p className="text-slate">{part.meaning}</p>
              </div>
              <ul className="space-y-1.5">
                {part.facts.map((fact) => <FactLine key={fact.text} fact={fact} documents={data.documents} />)}
              </ul>
            </section>
          ))}
        </div>
      )}
      {data.read_as && <p className="mt-6"><NextLink href="/evidence">See how accurate this forecast is</NextLink></p>}
    </div>
  );
}

/** One fact and its sources. Selecting a document opens it right below, so the fact stays in view. */
function FactLine({ fact, documents }: { fact: Fact; documents: SourceDocument[] }) {
  const [open, setOpen] = useState<string | null>(null);
  const reading = documents.find((d) => d.document_id === open);
  return (
    <li className="max-w-[92ch]">
      <span className={fact.quote ? "font-medium" : ""}>{fact.text}</span>
      {fact.detail && <span className="text-slate"> {fact.detail}</span>}
      {fact.sources.map(({ label, document_id: id, href }) => (
        <Fragment key={label}>
          {" "}
          {id ? (
            <button
              type="button" aria-expanded={open === id} aria-label={`Read ${id}`} onClick={() => setOpen(open === id ? null : id)}
              className={`mr-1.5 cursor-pointer whitespace-nowrap text-petrol underline ${open === id ? "font-semibold" : ""}`}
            >
              {label}
            </button>
          ) : (
            <Link href={href!} className="mr-1.5 whitespace-nowrap text-petrol underline">{label}</Link>
          )}
        </Fragment>
      ))}
      {fact.quote && <q className="block">{fact.quote}</q>}
      {reading && <DocumentText document={reading} />}
    </li>
  );
}

function DocumentText({ document: d }: { document: SourceDocument }) {
  return (
    <div className="mt-1.5 mb-2 border-l-3 border-petrol pl-3">
      <p className="font-semibold">{d.title}</p>
      <p className="text-slate">
        {d.document_type}, {day(d.effective_date, "long")}. About {d.product_or_supplier === "ALL" ? "all products" : d.product_or_supplier}.
      </p>
      {d.status !== "Current" && <p className="font-semibold">Out of date. Not used as evidence.</p>}
      <p>{d.document_text}</p>
    </div>
  );
}
