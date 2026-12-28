"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { FileSpreadsheet, LayoutGrid } from "lucide-react";

const NAV = [
  { href: "/", label: "Dashboard", Icon: LayoutGrid },
  { href: "/preprocess", label: "Pre-processing", Icon: FileSpreadsheet },
];

export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  return (
    <div className="flex min-h-screen bg-neutral-50 text-neutral-900">
      <aside className="hidden w-56 shrink-0 flex-col border-r border-neutral-200 bg-white md:flex">
        <div className="flex items-center gap-2 px-5 py-4">
          <span className="grid h-7 w-7 place-items-center rounded-md bg-indigo-600 text-sm font-bold text-white">
            B
          </span>
          <span className="text-sm font-semibold tracking-tight">Burette</span>
        </div>
        <nav className="flex flex-col gap-0.5 px-3 py-2 text-sm">
          {NAV.map(({ href, label, Icon }) => {
            const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={`flex items-center gap-2.5 rounded-md px-3 py-2 font-medium ${
                  active
                    ? "bg-neutral-100 text-neutral-900"
                    : "text-neutral-600 hover:bg-neutral-100"
                }`}
              >
                <Icon className={`h-4 w-4 ${active ? "text-neutral-500" : "text-neutral-400"}`} />
                {label}
              </Link>
            );
          })}
        </nav>
        <div className="mt-auto px-5 py-4 text-[11px] text-neutral-400">
          Procurement spend consolidation
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <main className="flex-1 px-8 py-6">{children}</main>
      </div>
    </div>
  );
}
