import { useEffect, useRef, useState, type ReactNode } from "react";
import type { DocumentMeta, Health, Message } from "../api";

interface Props {
  messages: Message[];
  busy: boolean;
  health: Health | null;
  documents: DocumentMeta[];
  hasModel: boolean;
  onSend: (text: string) => void;
  onGenerate: () => void;
  onExample: () => void;
  onAttach: (files: File[]) => void;
  onRemoveDocument: (id: string) => void;
}

const ACCEPT = ".pdf,.docx,.txt,.MonitorIoT,.monitoriot,.xmi,.xml";

export default function ChatPanel(props: Props) {
  const { messages, busy, health, documents, hasModel, onSend, onGenerate, onExample, onAttach, onRemoveDocument } = props;
  const agentOn = health?.agentMode === "glm";
  const [text, setText] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, busy]);

  const submit = () => {
    const t = text.trim();
    if (!t || busy) return;
    onSend(t);
    setText("");
  };

  return (
    <section className="panel chat" aria-label="Chat">
      <div className="panel-head">
        <h2>Chat</h2>
        {health && (
          <span className={`mode ${health.agentMode}`} title="Modelo de lenguaje del agente">
            {health.agentMode === "glm" ? `Agente: ${health.llm}` : "Modo demostración"}
          </span>
        )}
      </div>

      <div className="messages">
        {messages.length === 0 && (
          <div className="empty">
            <p className="empty-title">Describa su sistema IoT</p>
            <p>
              Cuéntele al agente qué quiere monitorear, con qué dispositivos y dónde se guardan los datos, o
              adjunte documentos PDF, DOCX o TXT. El resultado es un modelo Monitor-IoT en formato XMI.
            </p>
            <p className="small">No incluya datos personales ni credenciales reales en sus documentos.</p>
            <div className="quick">
              <button onClick={onExample} disabled={busy}>
                Cargar caso de ejemplo
              </button>
              <button onClick={() => fileRef.current?.click()} disabled={busy}>
                Adjuntar documentos o un XMI
              </button>
            </div>
          </div>
        )}
        {messages.map((m, i) =>
          m.role === "system" ? (
            <div key={i} className="msg-system">
              {m.content}
            </div>
          ) : (
            <div key={i} className={`msg ${m.role} ${m.kind ?? ""}`}>
              {m.kind === "example" && <div className="msg-tag">Caso de ejemplo</div>}
              {m.kind === "interpretation" && <div className="msg-tag">Paso 1 · Interpretación del caso</div>}
              <Markdown text={m.content} />
            </div>
          ),
        )}
        {busy && messages.length > 0 && (
          <div className="msg assistant typing" aria-live="polite">
            <span />
            <span />
            <span />
          </div>
        )}
        <div ref={endRef} />
      </div>

      {(documents.length > 0 || (agentOn && messages.length > 0)) && (
        <div className="chat-tools">
          <ul className="doc-list" aria-label="Documentos del caso">
            {documents.map((d) => (
              <li key={d.id} className="doc-chip" title={`${d.chars.toLocaleString("es")} caracteres extraídos`}>
                <span aria-hidden>📄</span> {d.name}
                <button onClick={() => onRemoveDocument(d.id)} disabled={busy} aria-label={`Quitar ${d.name}`}>
                  ×
                </button>
              </li>
            ))}
          </ul>
          {agentOn && messages.length > 0 && (
            <button className="generate" onClick={onGenerate} disabled={busy}
              title="Genera el modelo con la información disponible; los datos que falten se completan con supuestos">
              {hasModel ? "Regenerar modelo" : "Generar modelo"}
            </button>
          )}
        </div>
      )}

      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <button
          type="button"
          className="icon-btn"
          title="Adjuntar documentos del caso (PDF, DOCX, TXT) o abrir un XMI de Monitor-IoT"
          aria-label="Adjuntar archivos"
          onClick={() => fileRef.current?.click()}
          disabled={busy}
        >
          +
        </button>
        <input
          ref={fileRef}
          type="file"
          accept={ACCEPT}
          multiple
          hidden
          onChange={(e) => {
            const files = Array.from(e.target.files ?? []);
            if (files.length) onAttach(files);
            e.target.value = "";
          }}
        />
        <textarea
          value={text}
          placeholder="Escribe un mensaje…"
          rows={1}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
        />
        <button type="submit" className="send" disabled={busy || !text.trim()} aria-label="Enviar">
          ➤
        </button>
      </form>
    </section>
  );
}

/** Markdown mínimo: negritas, código en línea y listas con guion. */
function Markdown({ text }: { text: string }) {
  const out: ReactNode[] = [];
  let list: { depth: number; text: string }[] = [];
  const flush = () => {
    if (!list.length) return;
    out.push(
      <ul key={out.length}>
        {list.map((li, i) => (
          <li key={i} style={{ marginLeft: li.depth * 14 }}>
            {inline(li.text)}
          </li>
        ))}
      </ul>,
    );
    list = [];
  };
  for (const line of text.split("\n")) {
    const m = line.match(/^(\s*)[-*] (.*)$/);
    if (m) {
      list.push({ depth: Math.floor(m[1].length / 2), text: m[2] });
      continue;
    }
    flush();
    if (line.trim()) out.push(<p key={out.length}>{inline(line)}</p>);
  }
  flush();
  return <>{out}</>;
}

function inline(s: string): ReactNode[] {
  return s.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) return <strong key={i}>{part.slice(2, -2)}</strong>;
    if (part.startsWith("`") && part.endsWith("`")) return <code key={i}>{part.slice(1, -1)}</code>;
    return part;
  });
}
