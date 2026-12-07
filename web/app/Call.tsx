"use client";

import {
  BarVisualizer,
  LiveKitRoom,
  RoomAudioRenderer,
  VoiceAssistantControlBar,
  useLocalParticipant,
  useTranscriptions,
  useVoiceAssistant,
} from "@livekit/components-react";
import { useEffect, useRef, useState } from "react";
import { getJoinInfo, type JoinInfo } from "./api";

const EXAMPLES = [
  "My keyboard is not working",
  "How do I reset my password?",
  "What is the status of ticket 1020?",
  "मेरा प्रिंटर काम नहीं कर रहा",
];

function Transcript() {
  const segments = useTranscriptions();
  const { localParticipant } = useLocalParticipant();
  const end = useRef<HTMLLIElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [segments]);

  return (
    <ul className="transcript" aria-live="polite">
      {segments.map((segment) => {
        const mine = segment.participantInfo.identity === localParticipant.identity;
        return (
          <li key={segment.streamInfo.id} className={mine ? "you" : "agent"}>
            <strong>{mine ? "You" : "Agent"}</strong> {segment.text}
          </li>
        );
      })}
      <li ref={end} aria-hidden />
    </ul>
  );
}

function AgentView() {
  const { state, audioTrack } = useVoiceAssistant();
  return (
    <>
      <p className="state" data-state={state}>
        Agent: {state}
      </p>
      <BarVisualizer state={state} trackRef={audioTrack} barCount={7} className="bars" />
      <Transcript />
      <VoiceAssistantControlBar />
      <RoomAudioRenderer />
    </>
  );
}

export default function Call() {
  const [join, setJoin] = useState<JoinInfo | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function start() {
    setBusy(true);
    setError("");
    try {
      setJoin(await getJoinInfo());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start the call.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel call">
      <h2>Call</h2>
      {error && <p role="alert">{error}</p>}
      {join ? (
        <LiveKitRoom
          serverUrl={join.url}
          token={join.token}
          connect
          audio
          onDisconnected={() => setJoin(null)}
          onError={(e) => setError(e.message)}
          data-lk-theme="default"
        >
          <AgentView />
        </LiveKitRoom>
      ) : (
        <div className="idle">
          <button className="start" onClick={start} disabled={busy}>
            {busy ? "Connecting…" : "Start call"}
          </button>
          <p>You can speak English or Hindi. For example:</p>
          <ul className="examples">
            {EXAMPLES.map((example) => (
              <li key={example}>{example}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
