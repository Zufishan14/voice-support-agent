"use client";

import {
  LiveKitRoom,
  RoomAudioRenderer,
  useLocalParticipant,
  useRoomContext,
  useTranscriptions,
  useVoiceAssistant,
} from "@livekit/components-react";
import { Track } from "livekit-client";
import { useEffect, useMemo, useRef, useState, type RefObject } from "react";
import { getJoinInfo, type JoinInfo } from "./api";
import { clock } from "./format";
import GlyphField from "./GlyphField";
import Tickets from "./Tickets";

interface Line {
  id: string;
  who: "you" | "agent";
  text: string;
  at: number;
}

const EXAMPLES = [
  "My keyboard is not working",
  "How do I reset my password?",
  "What is the status of ticket 1001?",
  "मेरा प्रिंटर काम नहीं कर रहा",
];

const STATE_LABEL: Record<string, string> = {
  disconnected: "Offline",
  connecting: "Connecting",
  initializing: "Agent is joining",
  listening: "Listening",
  thinking: "Thinking",
  speaking: "Speaking",
  idle: "Ready",
};

const MicIcon = ({ off }: { off?: boolean }) => (
  <svg viewBox="0 0 24 24" width="34" height="34" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
    <rect x="9" y="3" width="6" height="11" rx="3" />
    <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
    {off && <path d="M4 4l16 16" />}
  </svg>
);

function Stage(props: {
  status: string;
  tone: "idle" | "busy" | "live" | "thinking" | "speaking" | "muted";
  onPrimary: () => void;
  primaryLabel: string;
  primaryIcon: React.ReactNode;
  disabled?: boolean;
  onEnd?: () => void;
  caption?: { who: "you" | "agent"; text: string };
  hint: React.ReactNode;
  levelRef: LevelRef;
}) {
  const orb = useRef<HTMLButtonElement>(null);
  useOrbMotion(orb, props.levelRef, props.tone);
  return (
    <section className="stage" data-tone={props.tone} aria-label="Voice call">
      <div className="orb-wrap">
        <button
          ref={orb}
          className="orb"
          onClick={props.onPrimary}
          disabled={props.disabled}
          aria-label={props.primaryLabel}
        >
          <span className="blobs" aria-hidden>
            <b /><b /><b /><b /><b />
          </span>
          <span className="core" aria-hidden />
          <span className="orb-icon">{props.primaryIcon}</span>
        </button>
      </div>
      <p className="stage-status" aria-live="polite">{props.status}</p>
      <div className="caption" aria-hidden>
        {props.caption ? (
          <p key={props.caption.text.slice(0, 24)} data-who={props.caption.who}>
            {props.caption.text}
          </p>
        ) : (
          <p className="hint">{props.hint}</p>
        )}
      </div>
      {props.onEnd && (
        <button className="end" onClick={props.onEnd}>End call</button>
      )}
    </section>
  );
}

type LevelRef = RefObject<number>;

/** Writes how loud the voice is (0..1) into levelRef: the mic while you talk, the agent while it speaks. */
function useAudioLevel(
  levelRef: LevelRef,
  tone: string,
  agent: MediaStreamTrack | undefined,
  mic: MediaStreamTrack | undefined,
) {
  const source = tone === "speaking" ? agent : mic;
  useEffect(() => {
    let raf = 0;
    let ctx: AudioContext | null = null;
    let analyser: AnalyserNode | null = null;
    const data = new Uint8Array(256);
    if (source && tone !== "muted") {
      try {
        ctx = new AudioContext();
        analyser = ctx.createAnalyser();
        analyser.fftSize = 512;
        ctx.createMediaStreamSource(new MediaStream([source])).connect(analyser);
      } catch {
        analyser = null;
      }
    }
    const tick = (t: number) => {
      let target = tone === "muted" ? 0 : 0.05;
      if (analyser) {
        analyser.getByteTimeDomainData(data);
        let sum = 0;
        for (const v of data) sum += ((v - 128) / 128) ** 2;
        // Quiet rooms stay near zero; ordinary speech reaches about 0.5; shouting reaches 1.
        target = Math.min(1, Math.sqrt(sum / data.length) * 4.5);
      } else if (tone === "thinking") {
        target = 0.3 + 0.12 * Math.sin(t / 260);
      }
      const current = levelRef.current ?? 0;
      (levelRef as { current: number }).current = current + (target - current) * (target > current ? 0.5 : 0.1);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(raf);
      void ctx?.close();
    };
  }, [levelRef, tone, source]);
}

const BLOBS = [
  { angle: 0, radius: 0.3, speed: 1, wobble: 1.3 },
  { angle: 72, radius: 0.34, speed: -1.3, wobble: 0.9 },
  { angle: 144, radius: 0.28, speed: 0.8, wobble: 1.7 },
  { angle: 216, radius: 0.36, speed: -1.6, wobble: 1.1 },
  { angle: 288, radius: 0.26, speed: 1.15, wobble: 1.5 },
];

/** Flows the colours inside the orb. Quiet: a slow drift. Loud: fast, wide and sharp. */
function useOrbMotion(orb: RefObject<HTMLButtonElement | null>, levelRef: LevelRef, tone: string) {
  useEffect(() => {
    const el = orb.current;
    if (!el) return;
    const blobs = [...el.querySelectorAll<HTMLElement>(".blobs b")];
    const phase = BLOBS.map((b) => (b.angle * Math.PI) / 180);
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let level = 0;
    let last = performance.now();
    let raf = 0;
    const floor = tone === "busy" ? 0.35 : tone === "muted" ? 0 : 0.06;
    const frame = (now: number) => {
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      const target = Math.max(floor, levelRef.current ?? 0);
      level += (target - level) * (target > level ? 0.5 : 0.08);
      const size = el.clientWidth;
      const loud = level * level; // loudness is felt more than it is measured
      blobs.forEach((blob, i) => {
        const cfg = BLOBS[i];
        phase[i] += dt * cfg.speed * (0.45 + level * 3.2 + loud * 6);
        const reach = cfg.radius * size * (0.4 + level * 0.75);
        const x = Math.cos(phase[i]) * reach + Math.sin(now / 900 * cfg.wobble + i) * size * 0.03 * (1 + loud * 3);
        const y = Math.sin(phase[i] * 1.15) * reach;
        const scale = 0.85 + level * 0.7 + 0.12 * Math.sin(phase[i] * 2.3);
        const squash = 1 + loud * 0.5 * Math.sin(phase[i] * 3 + i);
        blob.style.transform = `translate(${x}px, ${y}px) scale(${scale * squash}, ${scale / squash})`;
      });
      el.style.setProperty("--lvl", level.toFixed(3));
      if (!reduce) raf = requestAnimationFrame(frame);
    };
    raf = requestAnimationFrame(frame);
    return () => cancelAnimationFrame(raf);
  }, [orb, levelRef, tone]);
}

function useLines(): Line[] {
  const segments = useTranscriptions();
  const { localParticipant } = useLocalParticipant();
  const me = localParticipant.identity;
  return useMemo(
    () =>
      segments.map((s) => ({
        id: s.streamInfo.id,
        who: s.participantInfo.identity === me ? ("you" as const) : ("agent" as const),
        text: s.text,
        at: s.streamInfo.timestamp,
      })),
    [segments, me],
  );
}

function Live({
  onLines,
  levelRef,
}: {
  onLines: (lines: Line[], speaking: boolean) => void;
  levelRef: LevelRef;
}) {
  const room = useRoomContext();
  const { state, audioTrack } = useVoiceAssistant();
  const { localParticipant, isMicrophoneEnabled } = useLocalParticipant();
  const lines = useLines();

  const speaking = state === "speaking";
  const last = useRef("");
  useEffect(() => {
    // Report only real changes, so the parent re-rendering cannot loop back here.
    const key = `${speaking}|${lines.map((l) => `${l.id}:${l.text.length}`).join(",")}`;
    if (key === last.current) return;
    last.current = key;
    onLines(lines, speaking);
  }, [lines, speaking, onLines]);

  const muted = !isMicrophoneEnabled;
  const tone = muted ? "muted" : state === "speaking" ? "speaking" : state === "thinking" ? "thinking" : "live";
  useAudioLevel(
    levelRef,
    tone,
    audioTrack?.publication?.track?.mediaStreamTrack,
    localParticipant.getTrackPublication(Track.Source.Microphone)?.track?.mediaStreamTrack,
  );
  return (
    <>
      <Stage
        status={muted ? "Microphone off" : (STATE_LABEL[state] ?? state)}
        tone={tone}
        levelRef={levelRef}
        onPrimary={() => void localParticipant.setMicrophoneEnabled(muted)}
        primaryLabel={muted ? "Turn microphone on" : "Mute microphone"}
        primaryIcon={<MicIcon off={muted} />}
        onEnd={() => void room.disconnect()}
        caption={lines.length ? lines[lines.length - 1] : undefined}
        hint="Say hello. You can interrupt the agent mid-sentence."
      />
      <RoomAudioRenderer />
    </>
  );
}

function Transcript({ lines, speaking }: { lines: Line[]; speaking: boolean }) {
  const end = useRef<HTMLLIElement>(null);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [lines]);

  if (lines.length === 0) {
    return (
      <div className="transcript idle">
        <h2>Transcript</h2>
        <p className="muted">Everything said in the call shows up here as it is spoken. Try:</p>
        <ul className="examples">
          {EXAMPLES.map((example) => (
            <li key={example} lang={example.startsWith("म") ? "hi" : "en"}>{example}</li>
          ))}
        </ul>
      </div>
    );
  }
  return (
    <div className="transcript">
      <h2>Transcript</h2>
      <ol aria-live="polite">
        {lines.map((line, index) => (
          <li key={line.id} className={line.who}>
            <span className="who">{line.who === "you" ? "You" : "Agent"}</span>
            <p className={speaking && index === lines.length - 1 && line.who === "agent" ? "typing" : undefined}>
              {line.text}
            </p>
            <time>{clock(line.at)}</time>
          </li>
        ))}
        <li ref={end} aria-hidden className="end-marker" />
      </ol>
    </div>
  );
}

export default function Call() {
  const [join, setJoin] = useState<JoinInfo | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [lines, setLines] = useState<Line[]>([]);
  const [speaking, setSpeaking] = useState(false);
  const levelRef = useRef(0);
  const report = useRef((next: Line[], isSpeaking: boolean) => {
    setLines(next);
    setSpeaking(isSpeaking);
  });

  async function start() {
    setBusy(true);
    setError("");
    setLines([]);
    try {
      setJoin(await getJoinInfo());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start the call.");
    } finally {
      setBusy(false);
    }
  }

  const stage = join ? (
    <LiveKitRoom
      serverUrl={join.url}
      token={join.token}
      connect
      audio
      onDisconnected={() => {
        setJoin(null);
        setSpeaking(false);
      }}
      onError={(e) => setError(e.message)}
    >
      <Live onLines={report.current} levelRef={levelRef} />
    </LiveKitRoom>
  ) : (
    <Stage
      status={busy ? "Connecting" : lines.length ? "Call ended" : "Ready"}
      tone={busy ? "busy" : "idle"}
      onPrimary={() => void start()}
      primaryLabel={lines.length ? "Start a new call" : "Start a call"}
      primaryIcon={<MicIcon />}
      disabled={busy}
      levelRef={levelRef}
      hint={lines.length ? "Tap the orb to start a new call." : "Tap the orb and start talking, in English or Hindi."}
    />
  );

  return (
    <>
      <div className="talk-hero">
        <GlyphField />
        {stage}
      </div>
      {error && <p className="notice" role="alert">{error}</p>}
      <div className="talk-grid">
        <Transcript lines={lines} speaking={speaking} />
        <Tickets />
      </div>
    </>
  );
}
