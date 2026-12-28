"use client";
import { Loader2, CheckCircle2, XCircle, Clock, AlertTriangle } from "lucide-react";

type Variant = "primary" | "outline" | "ghost";
const btn: Record<Variant, string> = {
  primary: "bg-indigo-600 text-white hover:bg-indigo-700 disabled:bg-indigo-300",
  outline: "border border-neutral-300 bg-white text-neutral-700 hover:bg-neutral-50 disabled:opacity-50",
  ghost: "text-neutral-600 hover:bg-neutral-100 disabled:opacity-50",
};

export function Button({
  variant = "primary", className = "", ...p
}: { variant?: Variant } & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium transition-colors disabled:cursor-not-allowed ${btn[variant]} ${className}`}
      {...p}
    />
  );
}

export function Card({ className = "", ...p }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={`rounded-lg border border-neutral-200 bg-white ${className}`} {...p} />;
}

const STATUS: Record<string, { cls: string; Icon: typeof Clock; spin?: boolean }> = {
  queued: { cls: "bg-neutral-100 text-neutral-600 border-neutral-200", Icon: Clock },
  running: { cls: "bg-amber-50 text-amber-700 border-amber-200", Icon: Loader2, spin: true },
  done: { cls: "bg-emerald-50 text-emerald-700 border-emerald-200", Icon: CheckCircle2 },
  failed: { cls: "bg-rose-50 text-rose-700 border-rose-200", Icon: XCircle },
  skipped: { cls: "bg-neutral-100 text-neutral-500 border-neutral-200", Icon: AlertTriangle },
};

export function StatusPill({ status, stage }: { status: string; stage?: string | null }) {
  const s = STATUS[status] ?? STATUS.queued;
  const label = status === "running" && stage ? stage : status;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-xs font-medium capitalize ${s.cls}`}
    >
      <s.Icon className={`h-3 w-3 ${s.spin ? "animate-spin" : ""}`} />
      {label}
    </span>
  );
}

export function Spinner({ className = "" }: { className?: string }) {
  return <Loader2 className={`h-4 w-4 animate-spin ${className}`} />;
}

export const money = (n: number | null | undefined) =>
  n == null ? "—" : `$${Math.round(n).toLocaleString()}`;
