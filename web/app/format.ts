const rtf = new Intl.RelativeTimeFormat("en", { numeric: "auto" });

export function relativeTime(iso: string, now = Date.now()): string {
  const seconds = Math.round((new Date(iso).getTime() - now) / 1000);
  const steps: [Intl.RelativeTimeFormatUnit, number][] = [
    ["day", 86400],
    ["hour", 3600],
    ["minute", 60],
  ];
  for (const [unit, size] of steps) {
    if (Math.abs(seconds) >= size) return rtf.format(Math.round(seconds / size), unit);
  }
  return "just now";
}

export const absoluteTime = (iso: string): string =>
  new Date(iso).toLocaleString("en", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });

export const clock = (ms: number): string =>
  new Date(ms).toLocaleTimeString("en", { hour: "numeric", minute: "2-digit", second: "2-digit" });

/** "2026-12-04" -> "Dec 4". Parsed as a plain date so the timezone cannot shift it. */
export function dayLabel(day: string): string {
  const [year, month, date] = day.split("-").map(Number);
  return new Date(year, month - 1, date).toLocaleDateString("en", {
    month: "short",
    day: "numeric",
  });
}

export const ticketNumber = (id: number): string => `#${id}`;

/** Top of a count axis: an even number, so the middle gridline is a whole number too. */
export function niceMax(value: number): number {
  for (const top of [4, 6, 8, 10]) if (value <= top) return top;
  const magnitude = 10 ** Math.floor(Math.log10(value));
  for (const step of [1, 2, 5, 10]) {
    if (step * magnitude >= value) return step * magnitude;
  }
  return 10 * magnitude;
}
