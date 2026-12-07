const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export interface JoinInfo {
  url: string;
  token: string;
  room: string;
}

export interface Ticket {
  id: number;
  title: string;
  description: string;
  priority: "low" | "medium" | "high";
  status: string;
  created_at: string;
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
export const getTickets = () => request<Ticket[]>("/api/tickets");
