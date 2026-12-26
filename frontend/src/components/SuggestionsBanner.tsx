"use client";

import { useState } from "react";
import { Clock, Cloud, CloudRain, Sparkles, Sun, Wind, X } from "lucide-react";
import type { SuggestionDish, SuggestionsResponse } from "@/lib/types";

function WeatherIcon({ icon }: { icon: string }) {
  if (icon === "rain") return <CloudRain className="h-3.5 w-3.5 text-sky-600" />;
  if (icon === "cloud") return <Cloud className="h-3.5 w-3.5 text-stone-500" />;
  if (icon === "wind") return <Wind className="h-3.5 w-3.5 text-teal-600" />;
  if (icon === "sun") return <Sun className="h-3.5 w-3.5 text-amber-500" />;
  return <Clock className="h-3.5 w-3.5 text-brand-600" />;
}

export function SuggestionsBanner({
  data,
  disabled,
  onPickDish,
}: {
  data: SuggestionsResponse | null;
  disabled?: boolean;
  onPickDish: (dish: SuggestionDish) => void;
}) {
  const [dismissed, setDismissed] = useState(false);

  if (!data || dismissed || data.dishes.length === 0) return null;

  return (
    <div className="border-b border-stone-100 bg-gradient-to-r from-amber-50/80 via-orange-50/60 to-sky-50/60 px-4 py-2.5">
      <div className="mb-2 flex items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="inline-flex items-center gap-1 rounded-full border border-white/80 bg-white px-2.5 py-0.5 font-semibold text-stone-800 shadow-sm">
            <WeatherIcon icon={data.weather.icon} />
            {data.weather.available && data.weather.temp_c !== null
              ? `${Math.round(data.weather.temp_c)}°C · ${data.weather.label}`
              : data.meal_label}
            <span className="text-stone-400">·</span>
            {data.city}
          </span>
          <span className="inline-flex items-center gap-1 text-[11px] font-medium text-stone-600">
            <Sparkles className="h-3 w-3 text-brand-500" />
            {data.greeting}
          </span>
        </div>
        <button
          type="button"
          onClick={() => setDismissed(true)}
          className="rounded-md p-1 text-stone-400 hover:bg-white/80 hover:text-stone-600"
          title="Dismiss suggestions"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>

      <div className="flex flex-wrap gap-2">
        {data.dishes.map((d) => (
          <button
            key={d.dish_id}
            type="button"
            disabled={disabled}
            onClick={() => onPickDish(d)}
            className="group flex items-center gap-2 rounded-xl border border-stone-200/80 bg-white px-2.5 py-1.5 text-left text-[11px] shadow-sm transition hover:border-brand-400 hover:bg-orange-50/40 disabled:opacity-50"
          >
            <div>
              <p className="font-semibold text-stone-900 group-hover:text-brand-700">
                {d.name}
              </p>
              <p className="text-[10px] text-stone-500">
                {d.restaurant_name} · ₹{d.price} · {d.eta_mins}m
              </p>
            </div>
          </button>
        ))}
      </div>
    </div>
  );
}
