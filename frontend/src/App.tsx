import { useEffect, useRef, useState } from "react";

import ReactMarkdown from "react-markdown";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import "katex/dist/katex.min.css";

type Chunk = { label: string; text: string };
type Message = { role: "user" | "assistant"; text: string; sources?: Chunk[] };

const SUGGESTIONS = [
  "What is the maximum daily dose of ibuprofen?",
  "Can metformin be used with kidney problems?",
  "Does ramipril have a boxed warning?",
];

export default function App() {
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);

  // Scroll to the newest message whenever the list changes
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  async function ask() {
    const q = question.trim();
    if (!q || loading) return;
    const history = messages.map((m) => ({ role: m.role, text: m.text })); // backend only needs role + text
    setMessages([...messages, { role: "user", text: q }]); // show the question right away
    setQuestion("");
    setError("");
    setLoading(true);
    try {
      const res = await fetch("http://127.0.0.1:8000/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: q, history }),
      });
      if (!res.ok) {
        if (res.status === 429) throw new Error("Too many questions. Please wait a minute and try again.");
        const body = await res.json().catch(() => null);
        throw new Error(body?.detail ?? `Server error ${res.status}`);
      }
      const data = await res.json();
      setMessages((prev) => [...prev, { role: "assistant", text: data.answer, sources: data.sources }]);
    } catch (e) {
      setError(String(e));
      setMessages((prev) => prev.slice(0, -1)); // drop the unanswered question
      setQuestion(q);                           // put it back in the box
    } finally {
      setLoading(false);
    }
  }

  function newChat() {
    setMessages([]);
    setQuestion("");
    setError("");
  }

  return (
    <div style={{
      width: "100%", maxWidth: 760, margin: "0 auto", height: "100svh",
      display: "flex", flexDirection: "column", textAlign: "left", padding: "0 16px", boxSizing: "border-box",
    }}>
      {/* Small header */}
      <header style={{ padding: "12px 0", borderBottom: "1px solid var(--border)" }}>
        <h1 style={{ fontSize: 22, margin: 0, letterSpacing: 0 }}>Drug Label Assistant</h1>
      </header>

      {/* Scrolling conversation: messages hug the bottom, old ones scroll up */}
      <div style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column" }}>
        <div style={{ marginTop: "auto", padding: "8px 0" }}>
          {messages.length === 0 && (
            <div style={{ textAlign: "center", marginBottom: 16 }}>
              <p style={{ marginBottom: 12 }}>Ask a question about an FDA prescription drug label.</p>
              {SUGGESTIONS.map((s) => (
                <button key={s} onClick={() => setQuestion(s)} style={{ display: "block", margin: "8px auto" }}>
                  {s}
                </button>
              ))}
            </div>
          )}

          {messages.map((m, i) => (
            <div key={i} style={{ display: "flex", justifyContent: m.role === "user" ? "flex-end" : "flex-start", margin: "12px 0" }}>
              <div style={{
                maxWidth: "85%", padding: "10px 14px", borderRadius: 12,
                background: m.role === "user" ? "#2563eb" : "#f1f5f9",
                color: m.role === "user" ? "white" : "#111",
              }}>
                <div className="answer">
                  <ReactMarkdown remarkPlugins={[remarkMath]} rehypePlugins={[rehypeKatex]}>
                    {m.text}
                  </ReactMarkdown>
                </div>
                {m.sources && m.sources.length > 0 && (
                  <details style={{ marginTop: 8 }}>
                    <summary style={{ cursor: "pointer" }}>Sources ({m.sources.length})</summary>
                    {m.sources.map((c, j) => (
                      <div key={j} style={{ marginTop: 8 }}>
                        <strong style={{ fontSize: 13 }}>{c.label}</strong>
                        <p style={{ fontSize: 13 }}>{c.text.slice(0, 500)}</p>
                      </div>
                    ))}
                  </details>
                )}
              </div>
            </div>
          ))}

          {loading && <p style={{ color: "gray" }}>Searching drug labels...</p>}
          {error && <p style={{ color: "crimson" }}>{error}</p>}
          <div ref={bottomRef} />
        </div>
      </div>

      {/* Input bar pinned to the bottom */}
      <div style={{ display: "flex", gap: 8, padding: "12px 0", borderTop: "1px solid var(--border)" }}>
        <textarea
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(); }
          }}
          placeholder="Ask about a prescription drug... (Enter to send, Shift+Enter for a new line)"
          rows={2}
          style={{ flex: 1, resize: "none", padding: 8, fontFamily: "inherit", fontSize: 15 }}
        />
        <button onClick={ask} disabled={loading || !question.trim()}>
          {loading ? "Thinking..." : "Ask"}
        </button>
        <button onClick={newChat} disabled={loading || messages.length === 0}>
          New chat
        </button>
      </div>
    </div>
  );
}