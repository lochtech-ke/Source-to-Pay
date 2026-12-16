import Link from "next/link";

export default function HomePage() {
  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 p-6">
      <div className="w-full max-w-2xl rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
        <div className="flex items-center justify-between border-b border-slate-200 pb-4">
          <div>
            <p className="text-xs font-semibold tracking-wider text-sky-700 uppercase">
              Procura Control Plane
            </p>
            <h1 className="mt-1 text-2xl font-semibold text-slate-900">
              Enterprise Agentic Procurement &amp; Financial Operations
            </h1>
          </div>
          <span className="rounded-full bg-amber-50 px-3 py-1 text-xs font-medium text-amber-800 border border-amber-200">
            MVP v1.0 · Sandbox Ready
          </span>
        </div>
        <p className="mt-4 text-sm leading-6 text-slate-600">
          Workspace initialised. Complete backend and console modules are wired incrementally through Sprints 1–6.
        </p>
        <div className="mt-6 flex gap-3">
          <Link
            href="/overview"
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
          >
            Open Operations Console
          </Link>
        </div>
      </div>
    </main>
  );
}
