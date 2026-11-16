import { useState } from "react";

type Chunk = { label: string; text: string };

export default function App() {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [chunks, setChunks] = useState<Chunk[]>([]);
  const [loading, setLoading] = useState(false);

  type Message = { role: "user" | "assistant"; text: string };
  const [history, setHistory] = useState<Message[]>([]);

  async function ask() {
    if (!question.trim()) return;
    setLoading(true);
    setAnswer("");
    setChunks([]);
    try {
      const res = await fetch("http://127.0.0.1:8000/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, history }),
      });
      if (!res.ok) throw new Error(`Server error ${res.status}`);
      const data = await res.json();
      setHistory([
        ...history,
        { role: "user", text: question },
        { role: "assistant", text: data.answer },
      ]);
      setAnswer(data.answer);
      setChunks(data.sources);
    } catch (err) {
      setAnswer(`Something went wrong: ${err}`);
    } finally {
      setLoading(false);
    }
  }

  function newChat() {
    setHistory([]);
    setAnswer("");
    setChunks([]);
    setQuestion("");
  }

  return (
    <div style={{ maxWidth: 700, margin: "40px auto", fontFamily: "sans-serif" }}>
      <h1>Drug Label Assistant</h1>
      <textarea
        value={question}
        onChange={(e) => setQuestion(e.target.value)}
        placeholder="Ask about metformin, ramipril, atorvastatin, ibuprofen or amoxicillin"
        rows={3}
        style={{ width: "100%" }}
      />
      <button onClick={ask} disabled={loading || !question.trim()}>
        {loading ? "Thinking..." : "Ask"}
      </button>
      <button onClick={newChat} disabled={loading || history.length === 0} style={{ marginLeft: 8 }}>
        New chat
      </button>
      {answer && <p style={{ whiteSpace: "pre-wrap" }}>{answer}</p>}
      {chunks.length > 0 && (
        <details>
          <summary>Sources ({chunks.length})</summary>
          {chunks.map((c, i) => (
            <div key={i}>
              <strong>{c.label}</strong>
              <p style={{ fontSize: 13 }}>{c.text.slice(0, 500)}</p>
            </div>
          ))}
        </details>
      )}
    </div>
  );
}