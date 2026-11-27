import { useCallback, useEffect, useState } from "react";
import { api, streamEvents, type AgentEvent, type Health, type SessionData, type Stage, type VersionData } from "./api";
import ChatPanel from "./components/ChatPanel";
import WorkflowPanel from "./components/WorkflowPanel";
import ViewerPanel from "./components/ViewerPanel";
import TopBar from "./components/TopBar";

export default function App() {
  const [session, setSession] = useState<SessionData | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [canRetry, setCanRetry] = useState(false);
  const [selectedVersion, setSelectedVersion] = useState<number | null>(null);
  const [version, setVersion] = useState<VersionData | null>(null);
  const [liveStage, setLiveStage] = useState<Stage | null>(null); // etapa que el agente acaba de construir

  useEffect(() => {
    api.createSession().then(setSession).catch((e) => setError(`No se pudo iniciar la sesión: ${e.message}`));
    api.health().then(setHealth).catch(() => setHealth(null));
  }, []);

  useEffect(() => {
    if (!session || selectedVersion === null) return;
    api.getVersion(session.id, selectedVersion).then(setVersion).catch((e) => setError(e.message));
  }, [session?.id, selectedVersion]); // eslint-disable-line react-hooks/exhaustive-deps

  const onEvent = useCallback((ev: AgentEvent) => {
    setSession((s) => {
      if (!s) return s;
      switch (ev.type) {
        case "step":
          return {
            ...s,
            steps: s.steps.map((st) =>
              st.id === ev.id ? { ...st, status: ev.status, detail: ev.detail, error: ev.error } : st,
            ),
          };
        case "message":
          return { ...s, messages: [...s.messages, { role: ev.role, content: ev.content, kind: ev.kind }] };
        default:
          return s;
      }
    });
    if (ev.type === "stage") setLiveStage(ev.stage);
    if (ev.type === "error") {
      setError(ev.message);
      setCanRetry(ev.retryable);
    }
  }, []);

  const refresh = useCallback(async (sid: string, select?: number) => {
    const fresh = await api.getSession(sid);
    setSession(fresh);
    const n = select ?? fresh.versions.at(-1)?.number;
    if (n) setSelectedVersion(n);
  }, []);

  const run = useCallback(
    async (url: string, body?: unknown, optimistic?: string) => {
      if (!session) return;
      setBusy(true);
      setError(null);
      setCanRetry(false);
      if (optimistic) {
        setSession((s) => s && { ...s, messages: [...s.messages, { role: "user", content: optimistic }] });
      }
      let newVersion: number | undefined;
      try {
        await streamEvents(url, body, (ev) => {
          if (ev.type === "version") newVersion = ev.version.number;
          onEvent(ev);
        });
        await refresh(session.id, newVersion);
      } catch (e) {
        setError((e as Error).message);
        await refresh(session.id).catch(() => undefined);
      } finally {
        setBusy(false);
        setLiveStage(null);
      }
    },
    [session, onEvent, refresh],
  );

  const send = (text: string) => {
    if (!session) return;
    run(`/api/sessions/${session.id}/chat`, { message: text }, text);
  };

  // Generar aunque falten datos: el agente completa con supuestos visibles (RF-05)
  const generate = () => {
    if (!session) return;
    const text = "Genera el modelo con la información disponible.";
    run(`/api/sessions/${session.id}/chat`, { message: text, generate: true }, text);
  };

  // RNF-13: reintentar el último mensaje sin repetirlo en la conversación
  const retry = () => session && run(`/api/sessions/${session.id}/chat`, { retry: true });

  const loadExample = () => session && run(`/api/sessions/${session.id}/example`);

  const attach = async (files: File[]) => {
    if (!session) return;
    setBusy(true);
    setError(null);
    setCanRetry(false);
    const problems: string[] = [];
    try {
      for (const file of files) {
        try {
          if (/\.(monitoriot|xmi|xml)$/i.test(file.name)) {
            const res = await api.uploadXmi(session.id, file);
            setSession(res.session);
            setSelectedVersion(res.version.number);
          } else {
            setSession(await api.uploadDocument(session.id, file));
          }
        } catch (e) {
          problems.push((e as Error).message); // CU-02: el archivo que no se puede leer no se utiliza
        }
      }
      if (problems.length) setError(problems.join(" "));
    } finally {
      setBusy(false);
    }
  };

  const removeDocument = async (docId: string) => {
    if (!session) return;
    try {
      setSession(await api.deleteDocument(session.id, docId));
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <div className="app">
      <TopBar
        session={session}
        selectedVersion={selectedVersion}
        onSelectVersion={setSelectedVersion}
        current={version}
      />
      {error && (
        <div className="banner" role="alert">
          <span>{error}</span>
          <div className="banner-actions">
            {canRetry && !busy && (
              <button className="link" onClick={retry}>
                Reintentar
              </button>
            )}
            <button className="link" onClick={() => setError(null)} aria-label="Cerrar aviso">
              Cerrar
            </button>
          </div>
        </div>
      )}
      <main className="panels">
        <ChatPanel
          messages={session?.messages ?? []}
          busy={busy || !session}
          health={health}
          documents={session?.documents ?? []}
          hasModel={!!session?.versions.length}
          onSend={send}
          onGenerate={generate}
          onExample={loadExample}
          onAttach={attach}
          onRemoveDocument={removeDocument}
        />
        <WorkflowPanel steps={session?.steps ?? []} />
        <ViewerPanel version={version} liveStage={liveStage} building={busy} />
      </main>
    </div>
  );
}
