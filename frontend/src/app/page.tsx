"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  CheckCircle2,
  History,
  LogOut,
  Mic,
  MicOff,
  ReceiptText,
  Send,
  ShieldCheck,
  Sparkles,
  User as UserIcon,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";
import {
  cancelOrder,
  clearCart,
  clearStoredToken,
  getCart,
  getProfile,
  getStoredToken,
  listOrders,
  streamChat,
  updateCartItem,
} from "@/lib/api";
import { speakText, startVoiceListening } from "@/lib/voice";
import type { CartSummary, ChatMessage, Order, OrderPreview, ToolCallTrace, UserProfile } from "@/lib/types";
import { CartPanel } from "@/components/CartPanel";
import { OrderTracker } from "@/components/OrderTracker";
import { ToolTrace } from "@/components/ToolTrace";

const DELIVERED_DISPLAY_MS = 90_000; // Hide delivered order after 1.5 minutes

function getDeliveredRemainingMs(order: Order): number {
  const raw = order.status_updated_at;
  if (!raw) return DELIVERED_DISPLAY_MS;
  const normalized = /Z$|[+-]\d{2}:\d{2}$/.test(raw) ? raw : `${raw}Z`;
  const ts = Date.parse(normalized);
  if (Number.isNaN(ts)) return DELIVERED_DISPLAY_MS;
  return Math.max(0, DELIVERED_DISPLAY_MS - (Date.now() - ts));
}

function shouldShowOrder(order: Order): boolean {
  if (order.status === "CANCELLED") return false;
  if (order.status === "DELIVERED") return getDeliveredRemainingMs(order) > 0;
  return true;
}

const QUICK_PROMPTS = [
  "Spicy veg under ₹300 arriving in 30 min",
  "Kuch light jain lunch dikhao",
  "Make it two",
  "Preview my order",
];

function renderRichText(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={i} className="font-semibold">{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code key={i} className="rounded bg-black/10 px-1 py-0.5 font-mono text-[12px]">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <span key={i}>{part}</span>;
  });
}

export default function HomePage() {
  const router = useRouter();
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [cart, setCart] = useState<CartSummary | null>(null);
  const [activeOrders, setActiveOrders] = useState<Order[]>([]);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [orderHistory, setOrderHistory] = useState<Order[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome",
      role: "assistant",
      content:
        "Namaste! I'm Genie, your Twiggy MCP assistant. Tell me what you're craving in English, Hinglish, or tap the mic to speak!",
    },
  ]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [listening, setListening] = useState(false);
  const [voiceLang, setVoiceLang] = useState<"en-IN" | "hi-IN">("en-IN");
  const [ttsEnabled, setTtsEnabled] = useState(false);
  const stopListenRef = useRef<(() => void) | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!getStoredToken()) {
      router.replace("/login");
      return;
    }
    Promise.all([getProfile(), getCart(), listOrders()])
      .then(([p, c, o]) => {
        setProfile(p);
        setCart(c);
        if (o.orders.length) {
          setActiveOrders(o.orders.filter(shouldShowOrder));
        }
      })
      .catch(() => router.replace("/login"));
  }, [router]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  useEffect(() => {
    const delivered = activeOrders.filter((o) => o.status === "DELIVERED");
    if (delivered.length === 0) return;

    const soonestMs = Math.min(...delivered.map(getDeliveredRemainingMs));
    if (soonestMs <= 0) {
      setActiveOrders((prev) => prev.filter(shouldShowOrder));
      return;
    }

    const timer = setTimeout(() => {
      setActiveOrders((prev) => prev.filter(shouldShowOrder));
    }, soonestMs);
    return () => clearTimeout(timer);
  }, [activeOrders]);

  const sendMessage = async (textOverride?: string) => {
    const content = (textOverride ?? input).trim();
    if (!content || streaming) return;
    setInput("");

    const userMsg: ChatMessage = { id: `u-${Date.now()}`, role: "user", content };
    const assistantId = `a-${Date.now()}`;
    const placeholder: ChatMessage = { id: assistantId, role: "assistant", content: "", tools: [], preview: null };

    const history = [...messages, userMsg]
      .filter((m) => m.id !== "welcome")
      .map((m) => ({ role: m.role, content: m.content }));

    setMessages((prev) => [...prev, userMsg, placeholder]);
    setStreaming(true);

    let fullText = "";
    const toolsCollected: ToolCallTrace[] = [];

    await streamChat(history, {
      onToolCall: (tool) => {
        toolsCollected.push(tool);
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantId ? { ...m, tools: [...toolsCollected] } : m))
        );
      },
      onText: (chunk) => {
        fullText += chunk;
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantId ? { ...m, content: fullText } : m))
        );
      },
      onPreview: (preview: OrderPreview) => {
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantId ? { ...m, preview } : m))
        );
      },
      onOrderPlaced: (order: Order) => {
        setActiveOrders((prev) => [order, ...prev.filter((o) => o.order_id !== order.order_id)]);
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantId ? { ...m, preview: null } : m))
        );
      },
      onDone: (payload) => {
        if (payload.cart) setCart(payload.cart);
        if (ttsEnabled && fullText) speakText(fullText, voiceLang);
      },
      onError: (errMsg) => {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? { ...m, content: `⚠️ ${errMsg}` }
              : m
          )
        );
      },
    });

    setStreaming(false);
  };

  const toggleVoice = () => {
    if (listening) {
      stopListenRef.current?.();
      setListening(false);
      return;
    }
    setListening(true);
    stopListenRef.current = startVoiceListening(
      voiceLang,
      (transcript) => setInput((prev) => (prev ? `${prev} ${transcript}` : transcript)),
      () => {},
      () => setListening(false)
    );
  };

  const handleOpenHistory = async () => {
    setHistoryOpen(true);
    setHistoryLoading(true);
    try {
      const res = await listOrders();
      setOrderHistory(res.orders || []);
    } catch {
      // keep existing list
    } finally {
      setHistoryLoading(false);
    }
  };

  const handleLogout = () => {
    clearStoredToken();
    router.push("/login");
  };

  return (
    <div className="flex h-screen flex-col bg-stone-50">
      {/* Top Navbar */}
      <header className="flex items-center justify-between border-b border-stone-200 bg-white px-4 py-3 sm:px-6">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-600 text-white shadow-sm">
            <Sparkles className="h-4 w-4" />
          </div>
          <div>
            <h1 className="text-sm font-bold text-stone-900">Twiggy Genie</h1>
            <p className="text-[11px] text-stone-500">MCP-powered · Hinglish &amp; Voice ready</p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {profile && (
            <div className="hidden items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-[11px] font-medium text-emerald-800 sm:flex">
              <ShieldCheck className="h-3.5 w-3.5" />
              {profile.city} · {profile.diet}
              {profile.allergens.length > 0 ? ` · no ${profile.allergens.join(", ")}` : ""}
            </div>
          )}
          <Link
            href="/profile"
            className="inline-flex items-center gap-1 rounded-lg border border-stone-200 px-2.5 py-1.5 text-xs font-medium text-stone-700 hover:bg-stone-50"
          >
            <UserIcon className="h-3.5 w-3.5" /> Profile
          </Link>
          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-1 rounded-lg border border-stone-200 px-2.5 py-1.5 text-xs font-medium text-stone-500 hover:bg-stone-50 hover:text-red-600"
          >
            <LogOut className="h-3.5 w-3.5" />
          </button>
        </div>
      </header>

      {/* Main Split Layout */}
      <main className="mx-auto grid w-full max-w-7xl flex-1 grid-cols-1 gap-4 overflow-hidden p-4 lg:grid-cols-3">
        {/* Chat Column */}
        <section className="flex flex-col overflow-hidden rounded-2xl border border-stone-200 bg-white shadow-sm lg:col-span-2">
          <div className="flex-1 space-y-4 overflow-y-auto p-4">
            {messages.map((m) => (
              <div key={m.id} className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}>
                <div
                  className={`max-w-[88%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed whitespace-pre-wrap ${
                    m.role === "user"
                      ? "bg-brand-600 text-white"
                      : "bg-stone-100 text-stone-900"
                  }`}
                >
                  {m.content
                    ? m.role === "assistant"
                      ? renderRichText(m.content)
                      : m.content
                    : streaming && m.role === "assistant"
                      ? "Thinking & checking MCP tools..."
                      : ""}
                </div>

                {m.role === "assistant" && m.tools && m.tools.length > 0 && (
                  <div className="w-full max-w-[88%]">
                    <ToolTrace tools={m.tools} />
                  </div>
                )}

                {m.preview && (
                  <div className="mt-2 w-full max-w-[88%] rounded-2xl border border-orange-200 bg-orange-50/80 p-3 text-xs">
                    <p className="font-semibold text-stone-900">
                      Order Preview ready (
                      {(m.preview.cart.restaurant_count ?? 1) > 1
                        ? `${m.preview.cart.restaurant_count} restaurants — separate orders`
                        : m.preview.cart.restaurant?.name}
                      )
                    </p>
                    <p className="text-stone-600">
                      Total: <strong>₹{m.preview.cart.total}</strong> · ETA: {m.preview.cart.eta_mins}m · Deliver to: {m.preview.delivery_address}
                    </p>
                    <p className="mt-1 font-mono text-[10px] text-stone-500">
                      confirmation_id: {m.preview.confirmation_id}
                    </p>
                    <button
                      type="button"
                      disabled={streaming}
                      onClick={() =>
                        sendMessage(
                          m.preview!.requires_high_value_confirm
                            ? `Yes, I explicitly confirm this high-value order of ₹${m.preview!.cart.total} (confirmation_id: ${m.preview!.confirmation_id}). Place it now.`
                            : `Yes, confirm and place the order (confirmation_id: ${m.preview!.confirmation_id}).`
                        )
                      }
                      className="mt-2 inline-flex items-center gap-1 rounded-xl bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      {m.preview.requires_high_value_confirm ? "Confirm High-Value Order" : "Confirm & Place Order"}
                    </button>
                  </div>
                )}
              </div>
            ))}
            <div ref={endRef} />
          </div>

          {/* Quick prompts + Input bar */}
          <div className="border-t border-stone-100 bg-stone-50/70 p-3">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-1.5">
                {QUICK_PROMPTS.map((q) => (
                  <button
                    key={q}
                    type="button"
                    disabled={streaming}
                    onClick={() => sendMessage(q)}
                    className="rounded-full border border-stone-200 bg-white px-2.5 py-1 text-[11px] text-stone-600 hover:border-brand-400 hover:text-brand-700"
                  >
                    {q}
                  </button>
                ))}
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setVoiceLang(voiceLang === "en-IN" ? "hi-IN" : "en-IN")}
                  className="rounded-md border border-stone-200 bg-white px-2 py-0.5 text-[10px] font-semibold text-stone-600"
                  title="Switch voice language"
                >
                  {voiceLang === "en-IN" ? "EN-IN" : "HI-IN"}
                </button>
                <button
                  type="button"
                  onClick={() => setTtsEnabled((v) => !v)}
                  className={`rounded-md border p-1 ${ttsEnabled ? "border-brand-400 bg-brand-50 text-brand-700" : "border-stone-200 bg-white text-stone-500"}`}
                  title="Toggle spoken replies (TTS)"
                >
                  {ttsEnabled ? <Volume2 className="h-3.5 w-3.5" /> : <VolumeX className="h-3.5 w-3.5" />}
                </button>
              </div>
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                sendMessage();
              }}
              className="flex items-center gap-2"
            >
              <button
                type="button"
                onClick={toggleVoice}
                className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border transition ${
                  listening
                    ? "animate-pulse border-red-400 bg-red-50 text-red-600"
                    : "border-stone-200 bg-white text-stone-600 hover:bg-stone-100"
                }`}
                title="Voice order (Speech-to-Text)"
              >
                {listening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
              </button>

              <input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder='Try "spicy veg under 300" or "kuch jain lunch dikhao"...'
                className="flex-1 rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm focus:border-brand-500 focus:outline-none"
              />

              <button
                type="submit"
                disabled={streaming || !input.trim()}
                className="flex h-10 items-center gap-1.5 rounded-xl bg-brand-600 px-4 text-sm font-semibold text-white transition hover:bg-brand-700 disabled:opacity-50"
              >
                <Send className="h-4 w-4" />
              </button>
            </form>
          </div>
        </section>

        {/* Right Sidebar: Live Cart + Placed Order Details + Order Tracker */}
        <aside className="space-y-4 overflow-y-auto">
          <CartPanel
            cart={cart}
            busy={streaming}
            onOpenHistory={handleOpenHistory}
            onUpdateQty={async (dishId, qty) => {
              const updated = await updateCartItem(dishId, qty);
              setCart(updated);
            }}
            onClear={async () => {
              const updated = await clearCart();
              setCart(updated);
            }}
            onAskPreview={() => sendMessage("Preview my order")}
          />

          {activeOrders.map((ord) => (
            <div key={ord.order_id} className="space-y-4">
              <div className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
                <div className="mb-3 flex items-center justify-between">
                  <div>
                    <h3 className="flex items-center gap-1.5 text-sm font-semibold text-stone-900">
                      <ReceiptText className="h-4 w-4 text-brand-600" />
                      Order Details
                    </h3>
                    <p className="text-[11px] text-stone-500">
                      {ord.order_id} · {ord.restaurant_name}
                    </p>
                  </div>
                  <span className="rounded-full bg-stone-100 px-2 py-0.5 text-[10px] font-semibold text-stone-700">
                    {ord.status.replaceAll("_", " ")}
                  </span>
                </div>

                <div className="space-y-1.5 border-b border-stone-100 pb-2.5 text-xs">
                  {ord.items.map((item) => (
                    <div key={item.dish_id} className="flex items-center justify-between gap-2">
                      <span className="text-stone-700">
                        {item.name} <span className="font-medium text-stone-500">× {item.quantity}</span>
                      </span>
                      <span className="font-medium text-stone-900">₹{item.line_total}</span>
                    </div>
                  ))}
                </div>

                <div className="mt-2.5 space-y-1 text-xs">
                  <div className="flex justify-between text-stone-500">
                    <span>Subtotal</span>
                    <span>₹{ord.subtotal}</span>
                  </div>
                  <div className="flex justify-between text-stone-500">
                    <span>Delivery fee</span>
                    <span>₹{ord.delivery_fee}</span>
                  </div>
                  <div className="flex justify-between pt-1 font-semibold text-stone-900">
                    <span>Total Paid</span>
                    <span>₹{ord.total}</span>
                  </div>
                </div>

                {ord.delivery_address && (
                  <p className="mt-2.5 border-t border-stone-100 pt-2 text-[11px] text-stone-500">
                    Deliver to: <span className="text-stone-700">{ord.delivery_address}</span>
                  </p>
                )}
              </div>

              <OrderTracker
                order={ord}
                onStatusChange={(updated) => {
                  setActiveOrders((prev) =>
                    prev.map((o) => (o.order_id === updated.order_id ? updated : o))
                  );
                }}
                onCancel={async (orderId) => {
                  const updated = await cancelOrder(orderId);
                  setActiveOrders((prev) =>
                    prev.map((o) => (o.order_id === updated.order_id ? updated : o))
                  );
                }}
              />
            </div>
          ))}
        </aside>
      </main>

      {historyOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
          onClick={() => setHistoryOpen(false)}
        >
          <div
            className="flex max-h-[80vh] w-full max-w-lg flex-col overflow-hidden rounded-2xl border border-stone-200 bg-white shadow-xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-stone-200 px-4 py-3">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-stone-900">
                <History className="h-4 w-4 text-brand-600" />
                Order History
              </h2>
              <button
                type="button"
                onClick={() => setHistoryOpen(false)}
                className="rounded-lg p-1 text-stone-500 hover:bg-stone-100 hover:text-stone-800"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 space-y-3 overflow-y-auto p-4">
              {historyLoading ? (
                <p className="py-8 text-center text-xs text-stone-500">Loading your orders...</p>
              ) : orderHistory.length === 0 ? (
                <p className="py-8 text-center text-xs text-stone-500">No orders placed yet.</p>
              ) : (
                orderHistory.map((ord) => {
                  const statusClass =
                    ord.status === "DELIVERED"
                      ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                      : ord.status === "CANCELLED"
                        ? "bg-red-50 text-red-700 border-red-200"
                        : "bg-orange-50 text-brand-700 border-orange-200";
                  return (
                    <div
                      key={ord.order_id}
                      className="rounded-xl border border-stone-200 bg-stone-50/50 p-3 text-xs"
                    >
                      <div className="mb-2 flex items-start justify-between gap-2">
                        <div>
                          <p className="font-semibold text-stone-900">
                            {ord.restaurant_name} · <span className="font-mono text-[11px]">{ord.order_id}</span>
                          </p>
                          <p className="text-[11px] text-stone-500">
                            {ord.created_at
                              ? new Date(/Z$|[+-]\d{2}:\d{2}$/.test(ord.created_at) ? ord.created_at : `${ord.created_at}Z`).toLocaleString()
                              : ""}
                          </p>
                        </div>
                        <span className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${statusClass}`}>
                          {ord.status.replaceAll("_", " ")}
                        </span>
                      </div>

                      <div className="space-y-1 border-t border-stone-200/70 pt-2">
                        {ord.items.map((it) => (
                          <div key={it.dish_id} className="flex justify-between text-stone-700">
                            <span>
                              {it.name} <span className="text-stone-500">× {it.quantity}</span>
                            </span>
                            <span>₹{it.line_total}</span>
                          </div>
                        ))}
                      </div>

                      <div className="mt-2 flex items-center justify-between border-t border-stone-200/70 pt-2 font-semibold text-stone-900">
                        <span>Total Paid</span>
                        <span>₹{ord.total}</span>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
