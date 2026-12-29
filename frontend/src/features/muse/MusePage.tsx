import { useEffect, useState } from "react";
import { Layout } from "../../components/Layout";
import { getProduct } from "../../config/products";
import { apiFetch } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { BrandsTab, CmoPlanTab, OnboardingTab } from "./MuseCmoTabs";
import { AutopilotTab, CampaignsTab, StudioTab } from "./MuseCreationTabs";
import { CalendarTab, ConnectionsTab, ContentBoardTab } from "./MuseOperationsTabs";
import { VideoTab } from "./MuseVideoTab";
import { GrowthChannelsTab } from "./MuseGrowthTab";
import { ActivityTab, AnalyticsTab, LibraryTab } from "./MuseInsightsTabs";
import { ContentItem, MuseTab, SubBrand } from "./types";

const TABS: Array<{ key: MuseTab; label: string }> = [
  { key: "cmo", label: "CMO Plan" },
  { key: "onboarding", label: "Onboarding" },
  { key: "brands", label: "Brands & Voice" },
  { key: "studio", label: "Studio" },
  { key: "video", label: "Video" },
  { key: "growth", label: "Growth" },
  { key: "campaigns", label: "Campaigns" },
  { key: "autopilot", label: "Autopilot" },
  { key: "board", label: "Content Board" },
  { key: "calendar", label: "Calendar" },
  { key: "analytics", label: "Analytics" },
  { key: "activity", label: "Activity" },
  { key: "library", label: "Library" },
  { key: "connections", label: "Connections" },
];

export function MusePage() {
  const muse = getProduct("muse");
  const { currentWorkspace } = useAuth();
  const [activeTab, setActiveTab] = useState<MuseTab>("board");
  const [items, setItems] = useState<ContentItem[]>([]);
  const [brands, setBrands] = useState<SubBrand[]>([]);
  const [error, setError] = useState("");

  const canWrite = currentWorkspace?.role === "owner" || currentWorkspace?.role === "editor";

  const loadCore = async () => {
    try {
      const [contentRows, brandRows] = await Promise.all([
        apiFetch<ContentItem[]>("/api/muse/items"),
        apiFetch<SubBrand[]>("/api/muse/brands"),
      ]);
      setItems(contentRows);
      setBrands(brandRows);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Muse data");
    }
  };

  useEffect(() => {
    loadCore();
  }, [currentWorkspace?.id]);

  return (
    <Layout title={muse.name} motive={muse.motive} accentColor={muse.accentColor}>
      <div className="space-y-5">
        {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}

        <div className="flex flex-wrap gap-1.5 border-b border-slate-200 dark:border-slate-800 pb-2" role="tablist" aria-label="Muse workspace sections">
          {TABS.map((t) => (
            <button
              key={t.key}
              type="button"
              role="tab"
              aria-selected={activeTab === t.key}
              onClick={() => setActiveTab(t.key)}
              className={`rounded-lg px-3 py-1.5 text-xs sm:text-sm font-medium transition-colors ${
                activeTab === t.key
                  ? "bg-[#8B5CF6] text-white"
                  : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        {activeTab === "cmo" && <CmoPlanTab canWrite={canWrite} onNavigateTab={setActiveTab} />}
        {activeTab === "onboarding" && <OnboardingTab canWrite={canWrite} onSaved={loadCore} />}
        {activeTab === "brands" && <BrandsTab brands={brands} canWrite={canWrite} onRefresh={loadCore} />}
        {activeTab === "studio" && <StudioTab brands={brands} canWrite={canWrite} onCreated={loadCore} />}
        {activeTab === "video" && <VideoTab canWrite={canWrite} onDistributed={loadCore} />}
        {activeTab === "growth" && <GrowthChannelsTab canWrite={canWrite} />}
        {activeTab === "campaigns" && <CampaignsTab canWrite={canWrite} onRefreshItems={loadCore} />}
        {activeTab === "autopilot" && <AutopilotTab canWrite={canWrite} onRefreshItems={loadCore} />}
        {activeTab === "board" && <ContentBoardTab items={items} canWrite={canWrite} onRefresh={loadCore} />}
        {activeTab === "calendar" && <CalendarTab canWrite={canWrite} />}
        {activeTab === "analytics" && <AnalyticsTab canWrite={canWrite} />}
        {activeTab === "activity" && <ActivityTab />}
        {activeTab === "library" && <LibraryTab />}
        {activeTab === "connections" && <ConnectionsTab canWrite={canWrite} />}
      </div>
    </Layout>
  );
}
