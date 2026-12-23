import { Link } from "react-router-dom";
import { PRODUCTS, TAGLINE } from "../../config/products";

export function LandingPage() {
  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      <header className="border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
        <div className="max-w-6xl mx-auto px-4 py-4 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-lg bg-[#1E3A5F] text-white flex items-center justify-center font-bold text-sm">
              V
            </div>
            <span className="font-bold text-lg">Vistaro</span>
          </div>
          <div className="flex items-center gap-3">
            <Link to="/login" className="text-sm font-medium hover:underline">Log in</Link>
            <Link to="/signup" className="rounded-lg bg-[#1E3A5F] hover:bg-[#162d4a] text-white px-4 py-2 text-sm font-medium">
              Get Started
            </Link>
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 py-12 space-y-14">
        {/* Hero */}
        <section className="text-center max-w-3xl mx-auto space-y-4">
          <p className="text-xs font-semibold uppercase tracking-widest text-sky-600 dark:text-sky-400">
            AI Business Operating Ecosystem for India
          </p>
          <h1 className="text-3xl sm:text-5xl font-bold tracking-tight">
            {TAGLINE}
          </h1>
          <p className="text-base text-slate-600 dark:text-slate-400">
            Small businesses, creators and online educators juggle disconnected tools and chase every lead by hand.
            Vistaro gives you a connected team of AI agents that plans, drafts, follows up and reports — while
            you approve every public action.
          </p>
          <div className="pt-2 flex flex-wrap justify-center gap-3">
            <Link to="/signup" className="rounded-lg bg-[#1E3A5F] hover:bg-[#162d4a] text-white px-6 py-3 text-sm font-medium">
              Create Free Workspace
            </Link>
            <Link to="/login" className="rounded-lg border border-slate-300 dark:border-slate-700 px-6 py-3 text-sm font-medium hover:bg-slate-100 dark:hover:bg-slate-800">
              Open Demo Login
            </Link>
          </div>
        </section>

        {/* Seven Products */}
        <section className="space-y-6">
          <h2 className="text-2xl font-bold text-center">Seven Connected Products</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {PRODUCTS.map((p) => (
              <div key={p.key} className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm space-y-2">
                <div className="flex items-center gap-2 font-bold text-base">
                  <span className="h-3 w-3 rounded-full" style={{ backgroundColor: p.accentColor }} aria-hidden="true" />
                  {p.name}
                </div>
                <p className="text-sm text-slate-600 dark:text-slate-400">{p.motive}</p>
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {p.agents.map((ag) => (
                    <span key={ag} className="rounded bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-[11px] font-medium">
                      {ag}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* How it works */}
        <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 sm:p-8 shadow-sm text-center space-y-3">
          <h2 className="text-xl font-bold">How One Connected Campaign Works</h2>
          <p className="text-sm text-slate-600 dark:text-slate-400 max-w-3xl mx-auto">
            Goal → Autopilot Plan → Lens Brand &amp; AI Visibility → Dream Drafts → Engagement Forecast → Sentinel Approval →
            Publish / Send → Lead Master Capture &amp; Nurture → Store Manager Order → Orbit Report &amp; Next Step.
          </p>
        </section>
      </main>
    </div>
  );
}
