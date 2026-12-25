"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Clock, PackageCheck, XCircle } from "lucide-react";
import { API_URL, getStoredToken } from "@/lib/api";
import type { Order } from "@/lib/types";

const STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];

export function OrderTracker({
  order: initialOrder,
  onCancel,
  onStatusChange,
}: {
  order: Order | null;
  onCancel: (orderId: string) => void;
  onStatusChange?: (order: Order) => void;
}) {
  const [order, setOrder] = useState<Order | null>(initialOrder);

  useEffect(() => {
    setOrder(initialOrder);
  }, [initialOrder]);

  useEffect(() => {
    if (!order || order.status === "DELIVERED" || order.status === "CANCELLED") return;
    const token = getStoredToken();
    if (!token) return;

    const es = new EventSource(`${API_URL}/api/orders/${order.order_id}/stream?token=${encodeURIComponent(token)}`);
    es.onmessage = (evt) => {
      try {
        const updated = JSON.parse(evt.data);
        setOrder(updated);
        onStatusChange?.(updated);
      } catch {
        // ignore
      }
    };
    es.onerror = () => es.close();
    return () => es.close();
  }, [order?.order_id, order?.status]);

  if (!order) return null;

  const isCancelled = order.status === "CANCELLED";
  const isDelivered = order.status === "DELIVERED";
  const currentIdx = STEPS.indexOf(order.status);
  const canCancel = order.status === "PLACED" || order.status === "ACCEPTED";

  return (
    <div className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
      <div className="mb-3 flex items-center justify-between">
        <div>
          <h3 className="flex items-center gap-1.5 text-sm font-semibold text-stone-900">
            <PackageCheck className="h-4 w-4 text-emerald-600" />
            Live Order · {order.order_id}
          </h3>
          <p className="text-[11px] text-stone-500">
            {order.restaurant_name} · ₹{order.total} · ETA {order.eta_mins}m
          </p>
        </div>
        {canCancel && (
          <button
            type="button"
            onClick={() => onCancel(order.order_id)}
            className="rounded-lg border border-red-200 px-2 py-1 text-[11px] font-medium text-red-600 hover:bg-red-50"
          >
            Cancel
          </button>
        )}
      </div>

      {isCancelled ? (
        <div className="flex items-center gap-2 rounded-lg bg-red-50 px-3 py-2 text-xs font-medium text-red-700">
          <XCircle className="h-4 w-4" /> Order Cancelled
        </div>
      ) : (
        <div className="space-y-2">
          {STEPS.map((step, idx) => {
            const done = idx <= currentIdx;
            const active = idx === currentIdx && !isDelivered;
            return (
              <div key={step} className="flex items-center gap-2.5 text-xs">
                {done ? (
                  <CheckCircle2 className={`h-4 w-4 shrink-0 ${active ? "text-brand-600" : "text-emerald-600"}`} />
                ) : (
                  <Clock className="h-4 w-4 shrink-0 text-stone-300" />
                )}
                <span className={done ? "font-semibold text-stone-900" : "text-stone-400"}>
                  {step.replaceAll("_", " ")}
                </span>
              </div>
            );
          })}
          {isDelivered && (
            <div className="mt-3 flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-700">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
              Order delivered successfully! Enjoy your meal.
            </div>
          )}
        </div>
      )}
    </div>
  );
}
