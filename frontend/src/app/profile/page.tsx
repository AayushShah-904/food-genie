"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, Save, ShieldCheck } from "lucide-react";
import { getProfile, getStoredToken, updateProfile } from "@/lib/api";
import { ALL_ALLERGENS, ALL_CITIES, ALL_DIETS, type UserProfile } from "@/lib/types";

export default function ProfilePage() {
  const router = useRouter();
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!getStoredToken()) {
      router.replace("/login");
      return;
    }
    getProfile()
      .then(setProfile)
      .catch(() => router.replace("/login"));
  }, [router]);

  if (!profile) {
    return <div className="p-8 text-center text-sm text-stone-500">Loading profile...</div>;
  }

  const toggleAllergen = (a: string) => {
    const next = profile.allergens.includes(a)
      ? profile.allergens.filter((x) => x !== a)
      : [...profile.allergens, a];
    setProfile({ ...profile, allergens: next });
    setSaved(false);
  };

  const onSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSaved(false);
    try {
      const updated = await updateProfile({
        name: profile.name,
        city: profile.city,
        address: profile.address,
        diet: profile.diet,
        allergens: profile.allergens,
        default_budget: profile.default_budget,
      });
      setProfile(updated);
      setSaved(true);
    } catch (err: any) {
      setError(err?.message || "Failed to save profile");
    }
  };

  return (
    <div className="mx-auto max-w-xl p-6">
      <Link href="/" className="mb-4 inline-flex items-center gap-1.5 text-xs font-medium text-stone-600 hover:text-stone-900">
        <ArrowLeft className="h-3.5 w-3.5" /> Back to Genie
      </Link>

      <div className="rounded-3xl border border-stone-200 bg-white p-6 shadow-sm">
        <div className="mb-5 flex items-center gap-2">
          <ShieldCheck className="h-5 w-5 text-emerald-600" />
          <div>
            <h1 className="text-lg font-bold text-stone-900">Safety &amp; Delivery Profile</h1>
            <p className="text-xs text-stone-500">Guardrails enforce these preferences in server code on every MCP call.</p>
          </div>
        </div>

        <form onSubmit={onSave} className="space-y-4 text-xs">
          <div>
            <label className="mb-1 block font-medium text-stone-700">Name</label>
            <input
              value={profile.name}
              onChange={(e) => setProfile({ ...profile, name: e.target.value })}
              className="w-full rounded-xl border border-stone-200 px-3 py-2"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block font-medium text-stone-700">City</label>
              <select
                value={profile.city}
                onChange={(e) => setProfile({ ...profile, city: e.target.value })}
                className="w-full rounded-xl border border-stone-200 px-3 py-2"
              >
                {ALL_CITIES.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
            <div>
              <label className="mb-1 block font-medium text-stone-700">Diet</label>
              <select
                value={profile.diet}
                onChange={(e) => setProfile({ ...profile, diet: e.target.value })}
                className="w-full rounded-xl border border-stone-200 px-3 py-2"
              >
                {ALL_DIETS.map((d) => <option key={d.value} value={d.value}>{d.label}</option>)}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div className="col-span-2">
              <label className="mb-1 block font-medium text-stone-700">Delivery Address</label>
              <input
                value={profile.address}
                onChange={(e) => setProfile({ ...profile, address: e.target.value })}
                className="w-full rounded-xl border border-stone-200 px-3 py-2"
              />
            </div>
            <div>
              <label className="mb-1 block font-medium text-stone-700">Default Budget (₹)</label>
              <input
                type="number"
                min={50}
                value={profile.default_budget}
                onChange={(e) => setProfile({ ...profile, default_budget: Number(e.target.value) })}
                className="w-full rounded-xl border border-stone-200 px-3 py-2"
              />
            </div>
          </div>

          <div>
            <label className="mb-1.5 block font-medium text-stone-700">Allergens (hard-blocked)</label>
            <div className="flex flex-wrap gap-2">
              {ALL_ALLERGENS.map((a) => {
                const active = profile.allergens.includes(a);
                return (
                  <button
                    key={a}
                    type="button"
                    onClick={() => toggleAllergen(a)}
                    className={`rounded-full border px-3 py-1.5 text-xs font-medium capitalize transition ${
                      active ? "border-red-400 bg-red-50 text-red-700" : "border-stone-200 text-stone-600"
                    }`}
                  >
                    {a.replace("_", " ")}
                  </button>
                );
              })}
            </div>
          </div>

          {error && <p className="rounded-lg bg-red-50 px-3 py-2 text-red-700">{error}</p>}
          {saved && <p className="rounded-lg bg-emerald-50 px-3 py-2 text-emerald-700">Profile saved!</p>}

          <button
            type="submit"
            className="inline-flex items-center gap-1.5 rounded-xl bg-brand-600 px-4 py-2.5 text-xs font-semibold text-white hover:bg-brand-700"
          >
            <Save className="h-3.5 w-3.5" /> Save Changes
          </button>
        </form>
      </div>
    </div>
  );
}
