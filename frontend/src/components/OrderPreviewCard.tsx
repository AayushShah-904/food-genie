"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, ShoppingBag, X } from "lucide-react";
import type { OrderPreview } from "@/lib/types";

export function OrderPreviewCard({
  preview,
  disabled,
  onConfirm,
}: {
  preview: OrderPreview;
  disabled?: boolean;
  onConfirm: (message: string) => void;
}) {
  const [step, setStep] = useState<"place" | "confirm">("place");

  const isHighValue = preview.requires_high_value_confirm;
  const isOverBudget = !isHighValue && preview.cart.over_budget;
  const total = preview.cart.total;
  const budget = preview.cart.budget;
  const threshold = preview.high_value_threshold || 2000;

  const handleFinalConfirm = () => {
    if (isHighValue) {
      onConfirm(
        `Yes, I explicitly confirm this high-value order of ₹${total} (above ₹${threshold}). Place it now.`
      );
    } else if (isOverBudget) {
      onConfirm(
        `Yes, I confirm placing this order of ₹${total} even though it is above my ₹${budget} budget. Place it now.`
      );
    } else {
      onConfirm(`Yes, confirm and place the order for ₹${total}.`);
    }
  };

  return (
    <div
      className={`mt-2 w-full max-w-[88%] rounded-2xl border p-3 text-xs ${
        step === "confirm" && (isHighValue || isOverBudget)
          ? "border-amber-300 bg-amber-50/90"
          : "border-orange-200 bg-orange-50/80"
      }`}
    >
      <p className="font-semibold text-stone-900">
        Order Preview ready (
        {(preview.cart.restaurant_count ?? 1) > 1
          ? `${preview.cart.restaurant_count} restaurants — separate orders`
          : preview.cart.restaurant?.name}
        )
      </p>
      <p className="text-stone-600">
        Total: <strong>₹{total}</strong> · ETA: {preview.cart.eta_mins}m · Deliver to:{" "}
        {preview.delivery_address}
      </p>

      {step === "place" ? (
        <div className="mt-2.5 flex flex-wrap items-center gap-2">
          {isHighValue && (
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
              <AlertTriangle className="h-3 w-3" /> Above ₹{threshold}
            </span>
          )}
          {isOverBudget && (
            <span className="inline-flex items-center gap-1 rounded-full bg-orange-100 px-2 py-0.5 text-[10px] font-semibold text-orange-800">
              <AlertTriangle className="h-3 w-3" /> Above ₹{budget} budget
            </span>
          )}
          <button
            type="button"
            disabled={disabled}
            onClick={() => setStep("confirm")}
            className="inline-flex items-center gap-1.5 rounded-xl bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-brand-700 disabled:opacity-50"
          >
            <ShoppingBag className="h-3.5 w-3.5" />
            Place Order
          </button>
        </div>
      ) : (
        <div className="mt-2.5 space-y-2 rounded-xl border border-stone-200/80 bg-white/90 p-2.5">
          <div
            className={`flex items-start gap-1.5 text-[11px] font-medium ${
              isHighValue
                ? "text-amber-900"
                : isOverBudget
                  ? "text-orange-900"
                  : "text-stone-800"
            }`}
          >
            {(isHighValue || isOverBudget) && (
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
            )}
            <span>
              {isHighValue
                ? `High-value order: ₹${total} is above ₹${threshold}. Are you sure you want to confirm and place this order?`
                : isOverBudget
                  ? `Budget alert: ₹${total} is above your ₹${budget} budget. Confirm to place this order anyway?`
                  : `Confirm placing your order for ₹${total}?`}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={disabled}
              onClick={handleFinalConfirm}
              className={`inline-flex items-center gap-1 rounded-xl px-3 py-1.5 text-xs font-semibold text-white transition disabled:opacity-50 ${
                isHighValue
                  ? "bg-amber-600 hover:bg-amber-700"
                  : "bg-emerald-600 hover:bg-emerald-700"
              }`}
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              {isHighValue
                ? `Confirm ₹${total} Order`
                : isOverBudget
                  ? "Confirm Over-Budget Order"
                  : "Confirm Order"}
            </button>
            <button
              type="button"
              disabled={disabled}
              onClick={() => setStep("place")}
              className="inline-flex items-center gap-1 rounded-xl border border-stone-200 px-2.5 py-1.5 text-xs font-medium text-stone-600 hover:bg-stone-50"
            >
              <X className="h-3.5 w-3.5" />
              Cancel
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
