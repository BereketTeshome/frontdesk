# Frontdesk — review queue

The human-in-the-loop surface. Every enquiry with the agent's verdict, its
reasoning, the drafted reply, each claim traced to the document behind it, and
approve/reject.

## Why it reads recorded output instead of calling the API

The queue loads `public/demo-data.json`, built from real eval runs by
`evals/build_demo_data.py`. Three reasons, in order:

1. **It stays honest.** Everything a visitor sees is output the agent actually
   produced, traceable to a timestamped result file. A mocked screenshot proves
   nothing.
2. **It deploys free and loads instantly.** Static export, no backend, no cold
   start in front of someone evaluating the work.
3. **It shows the failures.** The data includes cases that failed the eval, and
   the UI says so rather than quietly dropping them.

The live-API path exists too — `POST /enquiries/triage-and-draft` returns the
same shape. Pointing the queue at it is a change to one fetch call.

## The editable draft is the point

The reply is a textarea, not static text. Whether a reviewer edits a draft
before approving is the quality signal that cannot be measured in code — the
one gap named in the eval docs. A production version records the edit.

## Running it

```bash
npm install
npm run dev     # http://localhost:3000
npm run build   # static export to out/
```

To refresh the data after an eval run:

```bash
cd ../evals && ../api/.venv/Scripts/python build_demo_data.py
```
