export default function Home() {
  return (
    <main style={{ fontFamily: "system-ui, sans-serif", padding: "3rem", maxWidth: 640 }}>
      <h1>Frontdesk</h1>
      <p>
        The review queue lands in phase 4. Until then the agent runs through the
        API at <code>/enquiries/classify</code> and the eval harness in{" "}
        <code>evals/</code>.
      </p>
    </main>
  );
}
