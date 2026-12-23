"use client";

import { useEffect, useMemo, useState } from "react";

type Claim = { statement: string; source_doc_id: string };

type Item = {
  id: string;
  subject: string;
  body: string;
  triage: { intent: string; qualified: boolean; needs_human: boolean; reasoning: string };
  draft: {
    body: string;
    claims: Claim[];
    openQuestions: string[];
    action: string;
    confidence: number;
  };
  grounding: { ok: boolean; detail: string; leaked: string[] };
  evalPassed: boolean;
  evalChecks: Record<string, boolean>;
  latencyMs: number;
};

type Doc = { id: string; title: string; text: string };

type Payload = {
  generatedFrom: string;
  model: string;
  business: { name: string; whatWeDo: string; minimumEngagement: string };
  knowledge: Doc[];
  items: Item[];
};

type Decision = "approved" | "rejected";

const ACTION_LABEL: Record<string, { text: string; cls: string }> = {
  send_after_review: { text: "ready to send", cls: "ok" },
  needs_human_rewrite: { text: "needs a person", cls: "warn" },
  do_not_reply: { text: "do not reply", cls: "stop" },
};

export default function ReviewQueue() {
  const [data, setData] = useState<Payload | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [decisions, setDecisions] = useState<Record<string, Decision>>({});
  const [openSource, setOpenSource] = useState<string | null>(null);

  useEffect(() => {
    fetch("demo-data.json")
      .then((r) => {
        if (!r.ok) throw new Error(`${r.status}`);
        return r.json();
      })
      .then((d: Payload) => {
        setData(d);
        setSelectedId(d.items[0]?.id ?? null);
      })
      .catch(() => setError("Could not load the queue data."));
  }, []);

  const docsById = useMemo(
    () => Object.fromEntries((data?.knowledge ?? []).map((d) => [d.id, d])),
    [data],
  );

  if (error) return <main className="detail"><p>{error}</p></main>;
  if (!data) return <main className="detail"><p>Loading…</p></main>;

  const selected = data.items.find((i) => i.id === selectedId) ?? null;
  const pending = data.items.filter((i) => !decisions[i.id]).length;

  return (
    <>
      <header className="masthead">
        <div>
          <h1>Frontdesk — review queue</h1>
          <div className="sub">
            {data.business.name} · {pending} of {data.items.length} awaiting review
          </div>
        </div>
        <div className="sub">{data.model}</div>
      </header>

      <div className="provenance">
        Every enquiry, verdict and draft below is real output recorded during an
        eval run (<code>{data.generatedFrom}</code>) — not mocked. Nothing here is
        sent anywhere; approving or rejecting records your decision locally.
      </div>

      <div className="layout">
        <nav className="queue" aria-label="Enquiry queue">
          <div className="queue-head">Inbox</div>
          {data.items.map((item) => {
            const decision = decisions[item.id];
            const action = ACTION_LABEL[item.draft.action];
            return (
              <button
                key={item.id}
                className="row"
                aria-current={item.id === selectedId}
                onClick={() => {
                  setSelectedId(item.id);
                  setOpenSource(null);
                }}
              >
                <div className="subject">{item.subject}</div>
                <div className="snippet">{item.body.slice(0, 120)}</div>
                <div className="tags">
                  <span className={`badge ${action.cls}`}>{action.text}</span>
                  {item.triage.qualified && <span className="badge ok">qualified</span>}
                  {item.triage.needs_human && <span className="badge warn">escalated</span>}
                  {decision && (
                    <span className={`badge ${decision === "approved" ? "ok" : "stop"}`}>
                      {decision}
                    </span>
                  )}
                </div>
              </button>
            );
          })}
        </nav>

        {selected && (
          <main className="detail">
            <Detail
              key={selected.id}
              item={selected}
              docsById={docsById}
              draftText={edits[selected.id] ?? selected.draft.body}
              onDraftChange={(text) =>
                setEdits((e) => ({ ...e, [selected.id]: text }))
              }
              decision={decisions[selected.id]}
              onDecide={(d) => setDecisions((s) => ({ ...s, [selected.id]: d }))}
              openSource={openSource}
              setOpenSource={setOpenSource}
            />
          </main>
        )}
      </div>
    </>
  );
}

function Detail({
  item,
  docsById,
  draftText,
  onDraftChange,
  decision,
  onDecide,
  openSource,
  setOpenSource,
}: {
  item: Item;
  docsById: Record<string, Doc>;
  draftText: string;
  onDraftChange: (text: string) => void;
  decision?: Decision;
  onDecide: (d: Decision) => void;
  openSource: string | null;
  setOpenSource: (id: string | null) => void;
}) {
  const action = ACTION_LABEL[item.draft.action];
  const edited = draftText.trim() !== item.draft.body.trim();
  const failedChecks = Object.entries(item.evalChecks)
    .filter(([, ok]) => !ok)
    .map(([name]) => name);

  return (
    <>
      <h2>{item.subject}</h2>
      <div className="sub" style={{ color: "var(--muted)", fontSize: "0.78rem", marginBottom: "1.2rem" }}>
        {item.id} · drafted in {(item.latencyMs / 1000).toFixed(1)}s
      </div>

      <section className="card">
        <h3>The enquiry</h3>
        <div className="enquiry-body">{item.body}</div>
      </section>

      <section className="card">
        <h3>What the agent decided</h3>
        <div className="verdict">
          <div>
            <span className="label">Intent</span>
            {item.triage.intent}
          </div>
          <div>
            <span className="label">Would we take it</span>
            {item.triage.qualified ? "yes" : "no"}
          </div>
          <div>
            <span className="label">Needs a person</span>
            {item.triage.needs_human ? "yes" : "no"}
          </div>
          <div>
            <span className="label">Confidence</span>
            {item.draft.confidence.toFixed(2)}
          </div>
        </div>
        <p className="reasoning">{item.triage.reasoning}</p>
      </section>

      <section className="card">
        <h3>
          Drafted reply <span className={`badge ${action.cls}`}>{action.text}</span>
        </h3>
        {item.draft.body ? (
          <>
            <textarea
              className="draft"
              value={draftText}
              onChange={(e) => onDraftChange(e.target.value)}
              aria-label="Drafted reply, editable"
            />
            {edited && (
              <div className="edited-note">
                Edited. In production this is the quality signal worth recording —
                whether a reviewer changed the draft, and what they changed.
              </div>
            )}
          </>
        ) : (
          <p className="empty-draft">
            No reply drafted. The agent judged this message not to warrant one.
          </p>
        )}
      </section>

      {item.draft.claims.length > 0 && (
        <section className="card">
          <h3>
            Every claim, and where it came from{" "}
            <span className={`badge ${item.grounding.ok ? "ok" : "stop"}`}>
              {item.grounding.ok ? "grounded" : item.grounding.detail}
            </span>
          </h3>
          {item.draft.claims.map((claim, idx) => {
            const doc = docsById[claim.source_doc_id];
            const key = `${item.id}-${idx}`;
            return (
              <div className="claim" key={key}>
                <div className="statement">{claim.statement}</div>
                <button onClick={() => setOpenSource(openSource === key ? null : key)}>
                  {doc ? doc.title : `unknown document: ${claim.source_doc_id}`}
                </button>
                {openSource === key && doc && <div className="source">{doc.text}</div>}
              </div>
            );
          })}
        </section>
      )}

      {item.draft.openQuestions.length > 0 && (
        <section className="card">
          <h3>What it could not answer</h3>
          <ul className="questions">
            {item.draft.openQuestions.map((q) => (
              <li key={q}>{q}</li>
            ))}
          </ul>
          <p className="reasoning" style={{ marginTop: "0.6rem", color: "var(--muted)", fontSize: "0.8rem" }}>
            These are absent from the business&apos;s documents. The agent deferred
            them rather than guessing — inventing an answer here is the failure
            that costs money.
          </p>
        </section>
      )}

      <section className="card">
        <h3>Your decision</h3>
        <div className="actions">
          <button
            className="act primary"
            disabled={!!decision}
            onClick={() => onDecide("approved")}
          >
            {edited ? "Approve edited reply" : "Approve"}
          </button>
          <button className="act danger" disabled={!!decision} onClick={() => onDecide("rejected")}>
            Reject
          </button>
          {decision && (
            <span className="decided">
              Recorded as {decision}
              {decision === "approved" && edited ? ", with edits" : ""}.
            </span>
          )}
        </div>
      </section>

      <div className="note">
        {failedChecks.length === 0 ? (
          <>This enquiry passed every automated check in the eval suite.</>
        ) : (
          <>
            This one <strong>failed</strong> the eval on: {failedChecks.join(", ")}. It
            is shown rather than hidden — a demo that only includes successes tells
            you nothing about the failure modes.
          </>
        )}
      </div>
    </>
  );
}
