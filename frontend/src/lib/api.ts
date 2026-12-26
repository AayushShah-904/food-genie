import type { CartSummary, Order, SuggestionsResponse, ToolCallTrace, UserProfile } from "./types";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("twiggy_token");
}

export function setStoredToken(token: string) {
  localStorage.setItem("twiggy_token", token);
}

export function clearStoredToken() {
  localStorage.removeItem("twiggy_token");
}

async function apiFetch<T>(path: string, opts: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...((opts.headers as Record<string, string>) || {}),
  };
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(`${API_URL}${path}`, { ...opts, headers });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      msg = data?.detail?.message || data?.detail || data?.message || msg;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return res.json();
}

export async function loginUser(email: string, password: string): Promise<{ token: string; user: UserProfile }> {
  return apiFetch("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
}

export async function signupUser(payload: {
  email: string;
  password: string;
  name: string;
  city: string;
  address: string;
  diet: string;
  allergens: string[];
  default_budget: number;
}): Promise<{ token: string; user: UserProfile }> {
  return apiFetch("/api/auth/signup", { method: "POST", body: JSON.stringify(payload) });
}

export async function getProfile(): Promise<UserProfile> {
  return apiFetch("/api/profile");
}

export async function updateProfile(payload: Partial<UserProfile>): Promise<UserProfile> {
  return apiFetch("/api/profile", { method: "PUT", body: JSON.stringify(payload) });
}

export async function getCart(): Promise<CartSummary> {
  return apiFetch("/api/cart");
}

export async function updateCartItem(dish_id: string, quantity: number): Promise<CartSummary> {
  return apiFetch("/api/cart/items", {
    method: "POST",
    body: JSON.stringify({ dish_id, quantity }),
  });
}

export async function clearCart(): Promise<CartSummary> {
  return apiFetch("/api/cart", { method: "DELETE" });
}

export async function listOrders(): Promise<{ orders: Order[] }> {
  return apiFetch("/api/orders");
}

export async function cancelOrder(orderId: string): Promise<Order> {
  return apiFetch(`/api/orders/${orderId}/cancel`, { method: "POST" });
}

export async function getSuggestions(): Promise<SuggestionsResponse> {
  return apiFetch("/api/suggestions");
}

export async function streamChat(
  messages: { role: "user" | "assistant"; content: string }[],
  handlers: {
    onToolCall?: (tool: ToolCallTrace) => void;
    onText?: (text: string) => void;
    onPreview?: (preview: any) => void;
    onOrderPlaced?: (order: Order) => void;
    onDone?: (payload: { cart?: CartSummary; latency_ms?: number; tool_count?: number }) => void;
    onError?: (msg: string) => void;
  }
) {
  const token = getStoredToken();
  const res = await fetch(`${API_URL}/api/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ messages }),
  });

  if (!res.ok || !res.body) {
    handlers.onError?.(`Chat request failed (${res.status})`);
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() || "";

    for (const raw of lines) {
      const line = raw.trim();
      if (!line.startsWith("data: ")) continue;
      try {
        const evt = JSON.parse(line.slice(6));
        if (evt.type === "tool_call") handlers.onToolCall?.(evt.tool);
        else if (evt.type === "assistant_delta") handlers.onText?.(evt.text || "");
        else if (evt.type === "order_preview") handlers.onPreview?.(evt.preview);
        else if (evt.type === "order_placed") handlers.onOrderPlaced?.(evt.order);
        else if (evt.type === "done") handlers.onDone?.(evt);
        else if (evt.type === "error") handlers.onError?.(evt.message || "Unknown error");
      } catch {
        // skip malformed chunk
      }
    }
  }
}
