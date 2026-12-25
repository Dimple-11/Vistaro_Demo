import React, { useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import {
  Compass,
  Eye,
  Sparkles,
  Users,
  ShoppingBag,
  BarChart3,
  ShieldCheck,
  Settings,
  Database,
  TrendingUp,
  Menu,
  X,
  Sun,
  Moon,
  LogOut,
  ChevronDown,
  LayoutDashboard,
} from "lucide-react";
import { PRODUCTS, ProductConfig, TAGLINE } from "../config/products";
import { useAuth } from "../lib/auth";
import { useTheme } from "../lib/theme";

const PRODUCT_ICONS: Record<ProductConfig["key"], React.ComponentType<{ className?: string }>> = {
  orbit: Compass,
  lens: Eye,
  dream: Sparkles,
  lead_master: Users,
  store_manager: ShoppingBag,
  engagement: BarChart3,
  sentinel: ShieldCheck,
};

export function Layout({
  title,
  motive,
  accentColor,
  children,
}: {
  title: string;
  motive?: string;
  accentColor?: string;
  children: React.ReactNode;
}) {
  const { user, workspaces, currentWorkspace, switchWorkspace, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const location = useLocation();

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      {/* Mobile overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 transform bg-white dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800 flex flex-col transition-transform duration-200 lg:static lg:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
        aria-label="Primary navigation"
      >
        <div className="flex items-center justify-between px-4 py-4 border-b border-slate-200 dark:border-slate-800">
          <Link to="/app/dashboard" className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-lg bg-[#1E3A5F] text-white flex items-center justify-center font-bold text-sm">
              V
            </div>
            <div>
              <div className="font-bold text-base leading-tight">Vistaro</div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400">Business OS</div>
            </div>
          </Link>
          <button
            type="button"
            className="lg:hidden p-1.5 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation menu"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Workspace switcher */}
        <div className="px-3 py-3 border-b border-slate-200 dark:border-slate-800">
          <label htmlFor="workspace-select" className="block text-[11px] font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400 mb-1">
            Workspace
          </label>
          <div className="relative">
            <select
              id="workspace-select"
              value={currentWorkspace?.id || ""}
              onChange={(e) => switchWorkspace(e.target.value)}
              className="w-full appearance-none rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-1.5 pr-8 text-sm font-medium focus:outline-none focus:ring-2 focus:ring-sky-500"
            >
              {workspaces.map((ws) => (
                <option key={ws.id} value={ws.id}>
                  {ws.name} ({ws.role})
                </option>
              ))}
            </select>
            <ChevronDown className="pointer-events-none absolute right-2.5 top-2.5 h-4 w-4 text-slate-400" />
          </div>
        </div>

        {/* Product navigation */}
        <nav className="flex-1 overflow-y-auto px-3 py-3 space-y-1">
          <NavLink
            to="/app/dashboard"
            onClick={() => setSidebarOpen(false)}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                isActive
                  ? "bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-white"
                  : "text-slate-600 dark:text-slate-300 hover:bg-slate-100/70 dark:hover:bg-slate-800/60"
              }`
            }
          >
            <LayoutDashboard className="h-4 w-4 shrink-0" />
            <span>Vistaro Dashboard</span>
          </NavLink>
          {PRODUCTS.map((product) => {
            const Icon = PRODUCT_ICONS[product.key];
            const active = location.pathname.startsWith(product.route);
            return (
              <NavLink
                key={product.key}
                to={product.route}
                onClick={() => setSidebarOpen(false)}
                className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  active
                    ? "bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-white"
                    : "text-slate-600 dark:text-slate-300 hover:bg-slate-100/70 dark:hover:bg-slate-800/60"
                }`}
              >
                <span
                  className="h-2.5 w-2.5 rounded-full shrink-0"
                  style={{ backgroundColor: product.accentColor }}
                  aria-hidden="true"
                />
                <Icon className="h-4 w-4 shrink-0" />
                <span className="truncate">{product.name}</span>
              </NavLink>
            );
          })}

          <div className="pt-3 mt-3 border-t border-slate-200 dark:border-slate-800 space-y-1">
            <NavLink
              to="/app/memory"
              onClick={() => setSidebarOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-white"
                    : "text-slate-600 dark:text-slate-300 hover:bg-slate-100/70 dark:hover:bg-slate-800/60"
                }`
              }
            >
              <Database className="h-4 w-4 shrink-0" />
              <span>Business Memory</span>
            </NavLink>
            <NavLink
              to="/app/pilot"
              onClick={() => setSidebarOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-white"
                    : "text-slate-600 dark:text-slate-300 hover:bg-slate-100/70 dark:hover:bg-slate-800/60"
                }`
              }
            >
              <TrendingUp className="h-4 w-4 shrink-0" />
              <span>Pilot Metrics</span>
            </NavLink>
            <NavLink
              to="/app/settings"
              onClick={() => setSidebarOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-white"
                    : "text-slate-600 dark:text-slate-300 hover:bg-slate-100/70 dark:hover:bg-slate-800/60"
                }`
              }
            >
              <Settings className="h-4 w-4 shrink-0" />
              <span>Settings &amp; Members</span>
            </NavLink>
          </div>
        </nav>

        {/* Footer controls */}
        <div className="p-3 border-t border-slate-200 dark:border-slate-800 space-y-2">
          <div className="flex items-center justify-between px-2 py-1">
            <div className="min-w-0">
              <div className="text-xs font-medium truncate">{user?.full_name}</div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate">{user?.email}</div>
            </div>
            <button
              type="button"
              onClick={toggleTheme}
              className="p-1.5 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800"
              aria-label={`Switch to ${theme === "light" ? "dark" : "light"} mode`}
              title={`Switch to ${theme === "light" ? "dark" : "light"} mode`}
            >
              {theme === "light" ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
            </button>
          </div>
          <button
            type="button"
            onClick={() => logout()}
            className="w-full flex items-center justify-center gap-2 rounded-lg border border-slate-200 dark:border-slate-700 px-3 py-1.5 text-xs font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <LogOut className="h-3.5 w-3.5" />
            Log out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-20 bg-white/90 dark:bg-slate-900/90 backdrop-blur border-b border-slate-200 dark:border-slate-800 px-4 sm:px-6 py-3">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <button
                type="button"
                className="lg:hidden p-2 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800"
                onClick={() => setSidebarOpen(true)}
                aria-label="Open navigation menu"
              >
                <Menu className="h-5 w-5" />
              </button>
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  {accentColor && (
                    <span
                      className="h-3 w-3 rounded-full shrink-0"
                      style={{ backgroundColor: accentColor }}
                      aria-hidden="true"
                    />
                  )}
                  <h1 className="text-lg sm:text-xl font-bold truncate">{title}</h1>
                </div>
                {motive && (
                  <p className="text-xs sm:text-sm text-slate-600 dark:text-slate-400 truncate">{motive}</p>
                )}
              </div>
            </div>
            <div className="hidden md:block text-xs text-slate-500 dark:text-slate-400 italic truncate">
              {TAGLINE}
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 max-w-7xl w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
