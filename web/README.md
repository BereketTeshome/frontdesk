# Frontdesk — review queue

Phase 4. Scaffolded now so the frontend isn't bolted on at the end.

This becomes the human-in-the-loop surface: each enquiry with the agent's
verdict, its reasoning, its confidence, and the drafted reply — approve, edit,
or reject. Making the human approval step visible is most of what makes the
demo credible to a non-technical buyer.

```bash
npm install
npm run dev
```

Expects the API at `http://localhost:8000` (override with `FRONTDESK_API_URL`).
