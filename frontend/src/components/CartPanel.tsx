"use client";

import { AlertTriangle, Clock, History, Minus, Plus, ShoppingBag, Trash2 } from "lucide-react";
import type { CartSummary } from "@/lib/types";

interface CartPanelProps {
  cart: CartSummary | null;
  onUpdateQty: (dishId: string, qty: number) => void;
  onClear: () => void;
  onAskPreview: () => void;
  onOpenHistory?: () => void;
  busy?: boolean;
}

export function CartPanel({ cart, onUpdateQty, onClear, onAskPreview, onOpenHistory, busy }: CartPanelProps) {
  return (
    <div className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-stone-900">
          <ShoppingBag className="h-4 w-4 text-brand-600" />
          Live Cart
        </h2>
        <div className="flex items-center gap-1">
          {onOpenHistory && (
            <button
              type="button"
              onClick={onOpenHistory}
              className="inline-flex items-center gap-1 rounded-md border border-stone-200 bg-white px-2 py-1 text-[11px] font-medium text-stone-600 hover:bg-stone-50 hover:text-brand-700"
            >
              <History className="h-3.5 w-3.5" />
              Order History
            </button>
          )}
          {cart && !cart.empty && (
            <button
              type="button"
              onClick={onClear}
              disabled={busy}
              className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs text-stone-500 hover:bg-stone-100 hover:text-red-600"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Clear
            </button>
          )}
        </div>
      </div>

      {!cart || cart.empty ? (
        <div className="rounded-xl bg-stone-50 px-4 py-8 text-center text-xs text-stone-500">
          Your cart is empty. Ask Genie to find something delicious!
        </div>
      ) : (
        <div className="space-y-3">
          {(() => {
            const groups =
              cart.groups && cart.groups.length > 0
                ? cart.groups
                : cart.restaurant
                  ? [
                      {
                        restaurant: cart.restaurant,
                        items: cart.items,
                        subtotal: cart.subtotal,
                        delivery_fee: cart.delivery_fee,
                        total: cart.total,
                        eta_mins: cart.eta_mins,
                      },
                    ]
                  : [];
            const isMulti = groups.length > 1;
            return groups.map((group) => (
              <div key={group.restaurant.id} className="space-y-2">
                <div className="flex items-center justify-between rounded-lg bg-orange-50 px-3 py-2 text-xs">
                  <div>
                    <p className="font-semibold text-stone-900">{group.restaurant.name}</p>
                    <p className="text-stone-500">
                      {group.restaurant.city} · {group.restaurant.distance_km} km
                    </p>
                  </div>
                  <span className="inline-flex items-center gap-1 rounded-full bg-white px-2 py-0.5 font-medium text-brand-700 shadow-sm">
                    <Clock className="h-3 w-3" /> {group.eta_mins}m
                  </span>
                </div>

                <div className="space-y-2">
                  {group.items.map((item) => (
                    <div
                      key={item.dish_id}
                      className="flex items-center justify-between gap-2 rounded-lg border border-stone-100 px-2.5 py-2"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-xs font-medium text-stone-900">{item.name}</p>
                        <p className="text-[11px] text-stone-500">
                          ₹{item.unit_price} ·{" "}
                          {item.veg_type === "veg" ? "Veg" : item.veg_type === "egg" ? "Egg" : "Non-Veg"}
                          {item.jain_friendly ? " · Jain" : ""}
                        </p>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => onUpdateQty(item.dish_id, item.quantity - 1)}
                          className="rounded border border-stone-200 p-1 text-stone-600 hover:bg-stone-100"
                        >
                          <Minus className="h-3 w-3" />
                        </button>
                        <span className="w-5 text-center text-xs font-semibold">{item.quantity}</span>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => onUpdateQty(item.dish_id, item.quantity + 1)}
                          className="rounded border border-stone-200 p-1 text-stone-600 hover:bg-stone-100"
                        >
                          <Plus className="h-3 w-3" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>

                {isMulti && (
                  <div className="flex items-center justify-between px-1 text-[11px] text-stone-500">
                    <span>
                      Order subtotal ₹{group.subtotal} + ₹{group.delivery_fee} delivery
                    </span>
                    <span className="font-semibold text-stone-800">₹{group.total}</span>
                  </div>
                )}
              </div>
            ));
          })()}

          <div className="space-y-1 border-t border-stone-100 pt-2 text-xs">
            <div className="flex justify-between text-stone-500">
              <span>{(cart.restaurant_count ?? 1) > 1 ? "Combined subtotal" : "Subtotal"}</span>
              <span>₹{cart.subtotal}</span>
            </div>
            <div className="flex justify-between text-stone-500">
              <span>
                {(cart.restaurant_count ?? 1) > 1
                  ? `Delivery fees (${cart.restaurant_count} orders)`
                  : "Delivery fee"}
              </span>
              <span>₹{cart.delivery_fee}</span>
            </div>
            <div className="flex justify-between pt-1 text-sm font-semibold text-stone-900">
              <span>{(cart.restaurant_count ?? 1) > 1 ? "Grand Total" : "Total"}</span>
              <span>₹{cart.total}</span>
            </div>
          </div>

          {cart.requires_high_value_confirm && (
            <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-2 text-[11px] text-amber-800">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>High-value order (&gt; ₹2,000). Explicit re-confirmation required before placing.</span>
            </div>
          )}
          {!cart.requires_high_value_confirm && cart.over_budget && (
            <div className="flex items-start gap-2 rounded-lg border border-orange-200 bg-orange-50 p-2 text-[11px] text-orange-800">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>Above your default budget (₹{cart.budget}).</span>
            </div>
          )}

          <button
            type="button"
            disabled={busy}
            onClick={onAskPreview}
            className="w-full rounded-xl bg-brand-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-brand-700 disabled:opacity-50"
          >
            Preview Order with Genie
          </button>
        </div>
      )}
    </div>
  );
}
