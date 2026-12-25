"use client";

import { useState } from "react";
import { ChevronDown, ChevronRight, ShieldAlert, ShieldCheck, Wrench } from "lucide-react";
import type { ToolCallTrace } from "@/lib/types";

export function ToolTrace({ tools }: { tools: ToolCallTrace[] }) {
  const [openIdx, setOpenIdx] = useState<number | null>(null);
  if (!tools.length) return null;

  return (
    <div className="mt-2 space-y-1.5">
      {tools.map((tool, idx) => {
        const isOpen = openIdx === idx;
        const blocked = !tool.ok;
        return (
          <div
            key={`${tool.name}-${idx}`}
            className={`rounded-lg border text-xs ${
              blocked
                ? "border-red-200 bg-red-50/70"
                : "border-stone-200 bg-stone-50"
            }`}
          >
            <button
              type="button"
              onClick={() => setOpenIdx(isOpen ? null : idx)}
              className="flex w-full items-center justify-between px-2.5 py-1.5 text-left"
            >
              <span className="flex items-center gap-1.5 font-mono font-medium text-stone-700">
                {isOpen ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                <Wrench className="h-3 w-3 text-brand-600" />
                {tool.name}
                <span className="text-[10px] text-stone-400">{tool.duration_ms}ms</span>
              </span>
              <span
                className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                  blocked ? "bg-red-100 text-red-700" : "bg-emerald-100 text-emerald-700"
                }`}
              >
                {blocked ? <ShieldAlert className="h-3 w-3" /> : <ShieldCheck className="h-3 w-3" />}
                {blocked ? tool.error_code || "BLOCKED" : "OK"}
              </span>
            </button>
            {isOpen && (
              <div className="space-y-1 border-t border-stone-200 px-2.5 py-2 font-mono text-[10px] text-stone-600">
                <div>
                  <span className="font-semibold text-stone-800">args: </span>
                  {JSON.stringify(tool.args)}
                </div>
                <div className="max-h-40 overflow-auto whitespace-pre-wrap break-all">
                  <span className="font-semibold text-stone-800">result: </span>
                  {JSON.stringify(tool.result, null, 2)}
                </div>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
