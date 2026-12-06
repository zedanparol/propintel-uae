"use client";

/* The AI analyst conversation. Each question runs the full LangGraph analysis on the backend
   (no streaming: the answer arrives whole). The newest answer's evidence fills the side panel;
   any answer can be pinned there. A run can be reopened with /analyst?run=<id>. */

import { useCallback, useEffect, useRef, useState } from "react";

import { type Analysis, AnalystError, EXAMPLES, ask, loadAnalysis, provider } from "@/lib/analyst";

import Answer from "./answer";
import EvidencePanel from "./evidence-panel";

interface Turn {
  id: number;
  question: string;
  analysis?: Analysis;
  error?: string;
}

const MAX = 1000;

function Elapsed() {
  const [s, setS] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setS((x) => x + 1), 1000);
    return () => clearInterval(t);
  }, []);
  return <span className="figures">{s}s</span>;
}

export default function AnalystChat() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [pinned, setPinned] = useState<number | null>(null);
  const [focus, setFocus] = useState<string | null>(null);
  const [mode, setMode] = useState<string | null | undefined>(undefined);
  const nextId = useRef(1);
  const bottom = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const abort = useRef<AbortController | null>(null);

  useEffect(() => {
    provider().then(setMode);
    const params = new URLSearchParams(window.location.search);
    const prefill = params.get("q");
    // From "Ask the analyst" links: the question is filled in, not sent. Read once after hydration.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (prefill) setDraft(prefill.slice(0, MAX));
    const run = params.get("run");
    if (run) {
      loadAnalysis(run).then((a) => {
        if (!a) return;
        const id = nextId.current++;
        setTurns([{ id, question: a.question, analysis: a }]);
        setPinned(id);
      });
    }
    return () => abort.current?.abort();
  }, []);

  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [turns]);

  const submit = useCallback(
    async (question: string) => {
      const q = question.trim();
      if (q.length < 3 || busy) return;
      const id = nextId.current++;
      setTurns((t) => [...t, { id, question: q }]);
      setDraft("");
      setBusy(true);
      setPinned(null);
      setFocus(null);
      abort.current = new AbortController();
      try {
        const analysis = await ask(q, abort.current.signal);
        setTurns((t) => t.map((x) => (x.id === id ? { ...x, analysis } : x)));
        const url = new URL(window.location.href);
        url.searchParams.set("run", analysis.run_id);
        history.replaceState(null, "", url);
      } catch (e) {
        if ((e as Error).name === "AbortError") return;
        const message = e instanceof AnalystError ? e.message : "Something went wrong while running the analysis.";
        setTurns((t) => t.map((x) => (x.id === id ? { ...x, error: message } : x)));
      } finally {
        setBusy(false);
        input.current?.focus();
      }
    },
    [busy],
  );

  const answered = turns.filter((t) => t.analysis);
  const shown = (pinned != null ? turns.find((t) => t.id === pinned) : answered[answered.length - 1])?.analysis ?? null;

  return (
    <div className="mx-auto grid w-full max-w-[1400px] flex-1 gap-6 px-[clamp(16px,3vw,32px)] py-6 lg:grid-cols-[minmax(0,1fr)_400px]">
      <section aria-label="Conversation" className="flex min-h-[calc(100dvh-104px)] flex-col lg:min-h-[calc(100dvh-48px)]">
        <div className="flex-1">
          {turns.length === 0 ? (
            <div className="mx-auto max-w-[680px] pt-[6vh]">
              <p className="text-[13px] font-[560] uppercase tracking-[0.08em] text-sand-ink">AI analyst</p>
              <h1 className="wdth-heading mt-3 text-[clamp(30px,3.6vw,44px)] font-[620] leading-[1.08] tracking-[-0.012em] text-ink">
                Ask about Dubai property. Every number comes with its evidence.
              </h1>
              <p className="mt-4 text-[16px] leading-[1.6] text-ink-2">
                Specialist agents research the community, run the yield, compare trends with inflation and check that every
                figure traces back to a record, a calculation or your own assumption. If the data cannot answer, it says so.
              </p>
              <p className="mt-3 text-[13px] text-ink-3">
                {mode === null && "The PropIntel API is not reachable, so questions cannot run right now."}
                {mode === "offline" && "Running offline: rules and templates, no language model. Answers use only imported data."}
                {mode === "openai" && "Running with a language model for wording; numbers still come only from tools."}
              </p>
              <ul className="mt-8 grid gap-2 sm:grid-cols-2" aria-label="Example questions">
                {EXAMPLES.map((q) => (
                  <li key={q}>
                    <button
                      type="button"
                      onClick={() => submit(q)}
                      disabled={busy || mode === null}
                      className="glass glass-solid h-full w-full p-4 text-left text-[14px] leading-[1.5] text-ink-2 transition-[transform,color] duration-150 ease-[var(--ease-out)] hover:text-ink active:scale-[0.98] disabled:opacity-50"
                    >
                      {q}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <ol className="mx-auto flex max-w-[760px] flex-col gap-6" aria-live="polite">
              {turns.map((t) => (
                <li key={t.id} className="flex flex-col gap-3">
                  <p className="ml-auto max-w-[85%] rounded-2xl rounded-br-md bg-accent px-4 py-2.5 text-[15px] leading-[1.5] text-white">
                    {t.question}
                  </p>
                  {t.analysis ? (
                    <div className="flex flex-col gap-2">
                      <Answer
                        analysis={t.analysis}
                        onCite={(id) => {
                          setPinned(t.id);
                          setFocus(id);
                        }}
                      />
                      {answered.length > 1 && (
                        <button
                          type="button"
                          onClick={() => setPinned(t.id)}
                          className={`self-start text-[12px] ${shown === t.analysis ? "text-ink-3" : "text-accent hover:underline"}`}
                          disabled={shown === t.analysis}
                        >
                          {shown === t.analysis ? "Evidence shown alongside" : "Show this answer's evidence"}
                        </button>
                      )}
                    </div>
                  ) : t.error ? (
                    <p role="alert" className="glass glass-solid p-4 text-[14px] text-sand-ink">
                      {t.error}
                    </p>
                  ) : (
                    <p className="glass glass-solid flex items-center gap-3 p-4 text-[14px] text-ink-2" role="status">
                      <span aria-hidden className="h-2 w-2 animate-pulse rounded-full bg-accent motion-reduce:animate-none" />
                      Running the analysis: researching, calculating and checking every number… <Elapsed />
                    </p>
                  )}
                </li>
              ))}
            </ol>
          )}
          <div ref={bottom} />
        </div>

        <form
          className="sticky bottom-0 mx-auto mt-6 w-full max-w-[760px] bg-[linear-gradient(to_top,var(--bg)_70%,transparent)] pb-4 pt-3"
          onSubmit={(e) => {
            e.preventDefault();
            submit(draft);
          }}
        >
          <label htmlFor="question" className="sr-only">
            Your question
          </label>
          <div className="glass glass-solid flex items-end gap-2 p-2 focus-within:border-accent">
            <textarea
              id="question"
              ref={input}
              rows={2}
              maxLength={MAX}
              value={draft}
              placeholder="e.g. What yield would a 1 bed in JVC at AED 750k get if rent is AED 55k?"
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  submit(draft);
                }
              }}
              className="max-h-40 min-h-[48px] flex-1 resize-y bg-transparent px-2 py-1.5 text-[16px] leading-[1.5] text-ink outline-none placeholder:text-ink-3"
            />
            <button
              type="submit"
              disabled={busy || draft.trim().length < 3}
              className="h-11 shrink-0 rounded-full bg-accent px-5 text-[15px] font-[560] text-white transition-transform duration-150 ease-[var(--ease-out)] active:scale-[0.97] disabled:opacity-40"
            >
              {busy ? "Running…" : "Ask"}
            </button>
          </div>
          <p className="mt-1.5 flex justify-between px-2 text-[11px] text-ink-3">
            <span>Enter to send, Shift+Enter for a new line. Not financial advice.</span>
            <span className="figures">
              {draft.length}/{MAX}
            </span>
          </p>
        </form>
      </section>

      <aside aria-label="Evidence" className="lg:sticky lg:top-6 lg:h-[calc(100dvh-48px)]">
        <EvidencePanel analysis={shown} focus={focus} />
      </aside>
    </div>
  );
}
