export interface ProductConfig {
  key: "orbit" | "lens" | "dream" | "lead_master" | "store_manager" | "engagement" | "sentinel";
  name: string;
  motive: string;
  accentColor: string;
  badgeClass: string;
  borderClass: string;
  route: string;
  agents: string[];
}

export const TAGLINE = "One connected business. Specialised intelligence. Coordinated action.";

export const PRODUCTS: ProductConfig[] = [
  {
    key: "orbit",
    name: "Orbit",
    motive: "Tell me your goal and I will get the work moving.",
    accentColor: "#1E3A5F",
    badgeClass: "bg-[#1E3A5F] text-white",
    borderClass: "border-[#1E3A5F]",
    route: "/app/orbit",
    agents: ["Autopilot Goal Agent", "Business Ops Agent"],
  },
  {
    key: "lens",
    name: "Lens",
    motive: "Know how your brand looks to people and to AI.",
    accentColor: "#EC4899",
    badgeClass: "bg-[#EC4899] text-white",
    borderClass: "border-[#EC4899]",
    route: "/app/lens",
    agents: ["Brand Audit", "AI Visibility Agent", "Competitor & Market Watch"],
  },
  {
    key: "dream",
    name: "Dream",
    motive: "Create on-brand content without a content team.",
    accentColor: "#8B5CF6",
    badgeClass: "bg-[#8B5CF6] text-white",
    borderClass: "border-[#8B5CF6]",
    route: "/app/dream",
    agents: ["Content and Campaign Agent"],
  },
  {
    key: "lead_master",
    name: "Lead Master",
    motive: "Never let an enquiry go cold.",
    accentColor: "#14B8A6",
    badgeClass: "bg-[#14B8A6] text-white",
    borderClass: "border-[#14B8A6]",
    route: "/app/leads",
    agents: ["Lead Scoring", "Lead Nurture and Follow-up Agent"],
  },
  {
    key: "store_manager",
    name: "Store Manager",
    motive: "Sell, and answer buyers quickly.",
    accentColor: "#F97316",
    badgeClass: "bg-[#F97316] text-white",
    borderClass: "border-[#F97316]",
    route: "/app/store",
    agents: ["Store Operations", "Customer Support Agent"],
  },
  {
    key: "engagement",
    name: "Engagement Tracking",
    motive: "Know what will work and what did.",
    accentColor: "#0EA5E9",
    badgeClass: "bg-[#0EA5E9] text-white",
    borderClass: "border-[#0EA5E9]",
    route: "/app/engagement",
    agents: ["Predictive and Experiment Agent"],
  },
  {
    key: "sentinel",
    name: "Sentinel",
    motive: "Nothing public happens without your control.",
    accentColor: "#1E3A5F",
    badgeClass: "bg-[#1E3A5F] text-white",
    borderClass: "border-[#1E3A5F]",
    route: "/app/sentinel",
    agents: ["Policy, Approval and Audit Layer"],
  },
];

export function getProduct(key: ProductConfig["key"]): ProductConfig {
  const found = PRODUCTS.find((p) => p.key === key);
  if (!found) throw new Error(`Unknown product key: ${key}`);
  return found;
}
