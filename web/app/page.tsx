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

const ACTION: Record<string, { tag: string; cls: string; headline: string; why: string }> = {
  send_after_review: {
    tag: "ready to send",
    cls: "ok",
    headline: "Drafted and ready for a glance",
    why: "The agent answered from the business's own documents. Read it, edit if you like, approve.",
  },
  needs_human_rewrite: {
    tag: "needs a person",
    cls: "warn",
    headline: "A person should write this one",
    why: "The enquiry asked something the business hasn't documented, so the agent deferred rather than guessing.",
  },
  do_not_reply: {
    tag: "do not reply",
    cls: "stop",
    headline: "No reply drafted",
    why: "The agent judged this message not to warrant a response at all.",
  },
};

export default function ReviewQueue() {
  const [data, setData] = useState<Payload | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [decisions, setDecisions] = useState<Record<string, Decision>>({});
  const [openSource, setOpenSource] = useState<string | null>(null);
  const [explainerOpen, setExplainerOpen] = useState(true);
  // On a phone the list and the enquiry take turns; on a desktop both show.
  const [mobileView, setMobileView] = useState<"list" | "detail">("list");

  useEffect(() => {
    fetch("demo-data.json")
      .then((r) => {
        if (!r.ok) throw new Error(String(r.status));
        return r.json();
      })
      .then((d: Payload) => {
        setData(d);
        setSelectedId(d.items[0]?.id ?? null);
      })
      .catch(() => setError("Could not load the queue."));
  }, []);

  const docsById = useMemo(
    () => Object.fromEntries((data?.knowledge ?? []).map((d) => [d.id, d])),
    [data],
  );

  const counts = useMemo(() => {
    const c = { needs: 0, ready: 0, none: 0 };
    for (const i of data?.items ?? []) {
      if (i.draft.action === "needs_human_rewrite") c.needs++;
      else if (i.draft.action === "send_after_review") c.ready++;
      else c.none++;
    }
    return c;
  }, [data]);

  if (error) return <main className="loading">{error}</main>;
  if (!data) return <main className="loading">Loading the queue…</main>;

  const selected = data.items.find((i) => i.id === selectedId) ?? null;

  return (
    <>
      <header className="masthead">
        <div className="brand">
          <span className="mark" aria-hidden="true">F</span>
          <div>
            <h1>Frontdesk</h1>
            <div className="tagline">Inbound enquiry triage for {data.business.name}</div>
          </div>
        </div>
        <div className="links">
          <a href="https://github.com/BereketTeshome/frontdesk">Source &amp; evals</a>
        </div>
      </header>

      <section className={`explainer${explainerOpen ? "" : " collapsed"}`}>
        <div className="explainer-inner">
          {explainerOpen ? (
            <>
              <h2>You are the reviewer.</h2>
              <p>
                A small web studio gets enquiries all day — real leads, tyre-kickers,
                recruiters, spam. An agent reads each one, decides whether it's work
                the studio would take, and drafts a reply using only the studio's own
                documents. Nothing is sent without a person approving it. That's you.
              </p>
              <div className="steps">
                <div className="step">
                  <b>1 · It triages</b>
                  Is this a real lead? Does it break a rule? Does a human need to see it?
                </div>
                <div className="step">
                  <b>2 · It drafts</b>
                  A reply citing the document behind every claim, deferring what it can't answer.
                </div>
                <div className="step">
                  <b>3 · You decide</b>
                  Pick an enquiry, check the citations, edit the draft, approve or reject.
                </div>
              </div>
              <button className="toggle" onClick={() => setExplainerOpen(false)}>
                Hide this
              </button>
            </>
          ) : (
            <button className="toggle" onClick={() => setExplainerOpen(true)}>
              What am I looking at?
            </button>
          )}
        </div>
      </section>

      <div className="layout" data-view={mobileView}>
        <nav className="queue" aria-label="Enquiry queue">
          <div className="queue-head">
            <div className="title">Inbox · {data.items.length} enquiries</div>
            <div className="counts">
              {counts.needs > 0 && <span className="badge warn">{counts.needs} need a person</span>}
              {counts.ready > 0 && <span className="badge ok">{counts.ready} ready to send</span>}
              {counts.none > 0 && <span className="badge stop">{counts.none} no reply</span>}
            </div>
          </div>
          {data.items.map((item) => {
            const decision = decisions[item.id];
            const action = ACTION[item.draft.action];
            return (
              <button
                key={item.id}
                className="row"
                aria-current={item.id === selectedId}
                onClick={() => {
                  setSelectedId(item.id);
                  setOpenSource(null);
                  setMobileView("detail");
                }}
              >
                <div className="subject">{item.subject}</div>
                <div className="snippet">{item.body.slice(0, 110)}</div>
                <div className="tags">
                  <span className={`badge ${action.cls}`}>{action.tag}</span>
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
            <button className="back" onClick={() => setMobileView("list")}>
              ← All enquiries
            </button>
            <Detail
              key={selected.id}
              item={selected}
              docsById={docsById}
              draftText={edits[selected.id] ?? selected.draft.body}
              onDraftChange={(text) => setEdits((e) => ({ ...e, [selected.id]: text }))}
              decision={decisions[selected.id]}
              onDecide={(d) => setDecisions((s) => ({ ...s, [selected.id]: d }))}
              openSource={openSource}
              setOpenSource={setOpenSource}
              generatedFrom={data.generatedFrom}
              model={data.model}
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
  generatedFrom,
  model,
}: {
  item: Item;
  docsById: Record<string, Doc>;
  draftText: string;
  onDraftChange: (text: string) => void;
  decision?: Decision;
  onDecide: (d: Decision) => void;
  openSource: string | null;
  setOpenSource: (id: string | null) => void;
  generatedFrom: string;
  model: string;
}) {
  const action = ACTION[item.draft.action];
  const edited = draftText.trim() !== item.draft.body.trim();
  const failedChecks = Object.entries(item.evalChecks)
    .filter(([, ok]) => !ok)
    .map(([name]) => name);

  return (
    <>
      <h2>{item.subject}</h2>
      <div className="meta">
        Triaged and drafted in {(item.latencyMs / 1000).toFixed(1)}s by {model}
      </div>

      <div className={`verdict-strip ${action.cls}`}>
        <strong>{action.headline}</strong>
        {action.why}
      </div>

      <section className="card">
        <h3>The enquiry</h3>
        <div className="enquiry-body">{item.body}</div>
      </section>

      <section className="card">
        <h3>What the agent decided</h3>
        <div className="facts">
          <div className="fact">
            <span className="label">Type</span>
            <span className="value">{item.triage.intent.replace(/_/g, " ")}</span>
          </div>
          <div className="fact">
            <span className="label">Work we'd take</span>
            <span className="value">{item.triage.qualified ? "Yes" : "No"}</span>
          </div>
          <div className="fact">
            <span className="label">Needs a person</span>
            <span className="value">{item.triage.needs_human ? "Yes" : "No"}</span>
          </div>
          <div className="fact">
            <span className="label">Confidence</span>
            <span className="value">{Math.round(item.draft.confidence * 100)}%</span>
          </div>
        </div>
        <p className="reasoning">{item.triage.reasoning}</p>
      </section>

      <section className="card">
        <h3>
          Drafted reply <span className={`badge ${action.cls}`}>{action.tag}</span>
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
                Edited. In production, whether a reviewer changed the draft is the
                quality signal worth recording.
              </div>
            )}
          </>
        ) : (
          <p className="empty-draft">Nothing drafted — the agent left this one alone.</p>
        )}
      </section>

      {item.draft.claims.length > 0 && (
        <section className="card">
          <h3>
            Where every claim came from{" "}
            <span className={`badge ${item.grounding.ok ? "ok" : "stop"}`}>
              {item.grounding.ok ? "all verified" : item.grounding.detail}
            </span>
          </h3>
          {item.draft.claims.map((claim, idx) => {
            const doc = docsById[claim.source_doc_id];
            const key = `${item.id}-${idx}`;
            return (
              <div className="claim" key={key}>
                <div className="statement">{claim.statement}</div>
                <button onClick={() => setOpenSource(openSource === key ? null : key)}>
                  {doc ? `from “${doc.title}”` : `unknown document: ${claim.source_doc_id}`}
                </button>
                {openSource === key && doc && <div className="source">{doc.text}</div>}
              </div>
            );
          })}
          <p className="hint">
            Click a source to read it. A claim citing a document that doesn&apos;t
            exist, or a figure that appears nowhere, fails an automated check before
            it ever reaches you.
          </p>
        </section>
      )}

      {item.draft.openQuestions.length > 0 && (
        <section className="card">
          <h3>What it couldn&apos;t answer</h3>
          <ul className="questions">
            {item.draft.openQuestions.map((q) => (
              <li key={q}>{q}</li>
            ))}
          </ul>
          <p className="hint">
            Nothing in the studio&apos;s documents covers these, so the agent said it
            would confirm rather than inventing an answer. Making something up here is
            the failure that costs real money.
          </p>
        </section>
      )}

      <section className="card">
        <h3>Your decision</h3>
        <div className="actions">
          <button className="act primary" disabled={!!decision} onClick={() => onDecide("approved")}>
            {edited ? "Approve edited reply" : "Approve"}
          </button>
          <button className="act danger" disabled={!!decision} onClick={() => onDecide("rejected")}>
            Reject
          </button>
          {decision && (
            <span className="decided">
              Recorded as {decision}
              {decision === "approved" && edited ? ", with your edits" : ""}. Nothing is
              actually sent.
            </span>
          )}
        </div>
      </section>

      <div className={`note${failedChecks.length ? " fail" : ""}`}>
        {failedChecks.length === 0 ? (
          <>
            This enquiry passed every automated check. All of it is real output recorded
            in <code>{generatedFrom}</code>.
          </>
        ) : (
          <>
            <strong>This one failed the eval on: {failedChecks.join(", ")}.</strong> It&apos;s
            shown rather than hidden — a demo containing only successes tells you nothing
            about how the thing fails.
          </>
        )}
      </div>
    </>
  );
}
