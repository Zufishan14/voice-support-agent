const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export interface JoinInfo {
  url: string;
  token: string;
  room: string;
}

export type Priority = "low" | "medium" | "high";

export interface Ticket {
  id: number;
  title: string;
  description: string;
  priority: Priority;
  status: string;
  created_at: string;
}

export interface Stats {
  total: number;
  by_status: Record<string, number>;
  by_priority: Partial<Record<Priority, number>>;
  per_day: { day: string; count: number }[];
  calls: number;
  user_turns: number;
  handoffs: number;
}

async function request<T>(path: string, method: "GET" | "POST" = "GET"): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, { method, cache: "no-store" });
  if (!response.ok) {
    const body = (await response.json().catch(() => ({}))) as { detail?: string };
    throw new Error(body.detail ?? `Request failed (${response.status})`);
  }
  return (await response.json()) as T;
}

export const getJoinInfo = () => request<JoinInfo>("/api/token", "POST");
export const getTickets = (limit = 20) => request<Ticket[]>(`/api/tickets?limit=${limit}`);
export const getStats = () => request<Stats>("/api/stats");
