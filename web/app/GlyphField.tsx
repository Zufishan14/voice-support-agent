"use client";

import { useEffect, useRef } from "react";

// A field of letters from many scripts. Letters near the cursor light up and grow,
// language names fade in under it, and the field pulses while the agent speaks.
const SETS = [
  "कखगजतदनपमयरलवसहअआइ",
  "கஙசஞடணதநபமயரலவழ",
  "కఖగజతదనపమయరలవసహ",
  "কখগজতদনপমযরলসহ",
  "ગજતદનપમયરલસહ",
  "ABCDEGHKLMNOPRSTUabcdeghklmnoprstu",
  "ابتجدرسعفقكلمنهوي",
  "あいうえおかきくさしすたなは",
  "智能语言理解思考听说",
  "가나다라마바사아자차한국어",
  "АБВГДЕЖЗИКЛМНОПРСТУ",
  "ÁÉÍÓÚÑÇàèâêôãõüßñçé",
];
const BAG = SETS.flatMap((set, i) => Array.from(set).map((ch) => ({ ch, i })));
const PALETTE: [number, number, number][] = [
  [232, 120, 47],
  [243, 154, 94],
  [79, 185, 214],
  [137, 129, 241],
  [108, 98, 237],
];
const LABELS: [string, number, number][] = [
  ["हिन्दी", 0.1, 0.3], ["தமிழ்", 0.26, 0.16], ["తెలుగు", 0.74, 0.14], ["বাংলা", 0.9, 0.3],
  ["English", 0.07, 0.55], ["മലയാളം", 0.93, 0.55], ["ಕನ್ನಡ", 0.14, 0.78], ["मराठी", 0.84, 0.78],
  ["ગુજરાતી", 0.3, 0.9], ["ਪੰਜਾਬੀ", 0.7, 0.9],
];
const CELL = 34;
const RADIUS = 140;
const FONT = '"Noto Sans Devanagari","Noto Sans Tamil","Noto Sans Telugu","Noto Sans Bengali","Noto Sans Gujarati","Noto Sans Arabic","Noto Sans JP","Noto Sans SC","Noto Sans KR",system-ui,sans-serif';

const smooth = (a: number, b: number, v: number) => {
  const t = Math.max(0, Math.min(1, (v - a) / (b - a)));
  return t * t * (3 - 2 * t);
};
const pick = () => BAG[Math.floor(Math.random() * BAG.length)];

export default function GlyphField() {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const host = canvas.parentElement as HTMLElement;
    const still =
      matchMedia("(prefers-reduced-motion: reduce)").matches ||
      matchMedia("(hover: none)").matches;

    let w = 0, h = 0, cols = 0, rows = 0, dpr = 1;
    let cells: { ch: string; c: number }[] = [];
    const mouse = { x: -9999, y: -9999, on: false };
    const cur = { x: -9999, y: -9999 };
    let lens = 0;
    const labelAlpha = LABELS.map(() => 0);
    let visible = true;
    let raf = 0;

    function build() {
      dpr = Math.min(1.5, devicePixelRatio || 1);
      w = canvas!.clientWidth;
      h = canvas!.clientHeight;
      if (!w || !h) return;
      canvas!.width = Math.round(w * dpr);
      canvas!.height = Math.round(h * dpr);
      cols = Math.ceil(w / CELL);
      rows = Math.ceil(h / CELL);
      if (cells.length !== cols * rows) {
        cells = Array.from({ length: cols * rows }, () => ({
          ch: pick().ch,
          c: Math.floor(Math.random() * PALETTE.length),
        }));
      }
    }

    function frame(t: number) {
      raf = 0;
      if (!w) return;
      ctx!.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx!.clearRect(0, 0, w, h);
      if (mouse.on) {
        if (cur.x < -9000) { cur.x = mouse.x; cur.y = mouse.y; }
        cur.x += (mouse.x - cur.x) * 0.22;
        cur.y += (mouse.y - cur.y) * 0.22;
      }
      lens += ((mouse.on ? 1 : 0) - lens) * 0.1;

      const tone = document.querySelector<HTMLElement>(".stage")?.dataset.tone ?? "idle";
      const orb = host.querySelector(".orb")?.getBoundingClientRect();
      const box = canvas!.getBoundingClientRect();
      const ox = orb ? orb.left - box.left + orb.width / 2 : w / 2;
      const oy = orb ? orb.top - box.top + orb.height / 2 : h * 0.3;
      const speaking = tone === "speaking";
      const ring = speaking ? ((t / 1400) % 1) * Math.max(w, h) * 0.6 : -1;

      ctx!.textAlign = "center";
      ctx!.textBaseline = "middle";
      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          const cell = cells[r * cols + c];
          const x = c * CELL + CELL / 2;
          const y = r * CELL + CELL / 2;
          // Keep the middle quiet so the caption stays readable; fade out at the bottom.
          const quiet = smooth(250, 430, Math.abs(x - w / 2));
          const bottom = 1 - smooth(h * 0.45, h * 0.92, y);
          let a = 0.22 * quiet * bottom;
          let size = 20;
          if (lens > 0.01) {
            const k = (1 - smooth(0, RADIUS, Math.hypot(x - cur.x, y - cur.y))) * lens;
            const kk = k * (0.3 + 0.7 * quiet);
            a += kk * 0.8;
            size += kk * 10;
          }
          if (ring >= 0) {
            const d = Math.abs(Math.hypot(x - ox, y - oy) - ring);
            a += (1 - smooth(0, 70, d)) * 0.55 * bottom * (1 - ring / (Math.max(w, h) * 0.6));
          } else if (tone === "live" || tone === "thinking") {
            a += 0.05 * Math.sin(t / 700 + c * 0.5 + r * 0.7) * quiet * bottom;
          }
          if (a < 0.015) continue;
          const [R, G, B] = PALETTE[cell.c];
          ctx!.fillStyle = `rgba(${R},${G},${B},${Math.min(a, 0.95)})`;
          ctx!.font = `600 ${size}px ${FONT}`;
          ctx!.fillText(cell.ch, x, y);
        }
      }
      LABELS.forEach(([name, fx, fy], i) => {
        const lx = fx * w, ly = fy * h;
        const near = mouse.on && Math.hypot(cur.x - lx, cur.y - ly) < RADIUS * 0.9 ? 1 : 0;
        labelAlpha[i] += (near - labelAlpha[i]) * 0.12;
        if (labelAlpha[i] < 0.02) return;
        ctx!.fillStyle = `rgba(19,17,16,${labelAlpha[i] * 0.95})`;
        ctx!.font = `600 24px ${FONT}`;
        ctx!.fillText(name, lx, ly + (1 - labelAlpha[i]) * 6);
      });
      if (!still && visible && !document.hidden) raf = requestAnimationFrame(frame);
    }
    const start = () => { if (!raf) raf = requestAnimationFrame(frame); };

    const onMove = (e: MouseEvent) => {
      const r = canvas.getBoundingClientRect();
      mouse.x = e.clientX - r.left;
      mouse.y = e.clientY - r.top;
      mouse.on = mouse.y > -40 && mouse.y < r.height + 40;
      if (!still) start();
    };
    const onLeave = () => { mouse.on = false; };
    build();
    start();
    const swap = still
      ? 0
      : window.setInterval(() => {
          for (let k = 0; k < 14; k++) cells[Math.floor(Math.random() * cells.length)].ch = pick().ch;
        }, 1500);
    const ro = new ResizeObserver(() => { build(); start(); });
    ro.observe(canvas);
    const io = new IntersectionObserver((e) => { visible = e[0].isIntersecting; start(); });
    io.observe(canvas);
    window.addEventListener("mousemove", onMove);
    document.addEventListener("mouseleave", onLeave);
    document.addEventListener("visibilitychange", start);
    return () => {
      cancelAnimationFrame(raf);
      clearInterval(swap);
      ro.disconnect();
      io.disconnect();
      window.removeEventListener("mousemove", onMove);
      document.removeEventListener("mouseleave", onLeave);
      document.removeEventListener("visibilitychange", start);
    };
  }, []);

  return <canvas ref={ref} className="glyphs" aria-hidden />;
}
