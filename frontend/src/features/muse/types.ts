export type MuseTab =
  | "cmo"
  | "onboarding"
  | "brands"
  | "studio"
  | "campaigns"
  | "autopilot"
  | "board"
  | "calendar"
  | "video"
  | "growth"
  | "analytics"
  | "activity"
  | "library"
  | "connections";

export interface ContentItem {
  id: string;
  campaign_id: string | null;
  sub_brand_id: string | null;
  voice_profile_id: string | null;
  voice_profile_version: number | null;
  title: string;
  content_type: string;
  language: string;
  platform: string;
  body: string;
  status: string;
  version: number;
  category: string;
  notes: string;
  reference_url: string | null;
  similarity_score: number | null;
  grounding_source: string | null;
  brand_check_score: number;
  forbidden_violations: string[];
  tracking_link: string | null;
  external_post_id: string | null;
  scheduled_for: string | null;
  published_at: string | null;
  failure_reason: string | null;
  is_simulated: boolean;
}

export interface VoiceProfile {
  id: string;
  language: string;
  version: number;
  is_active: boolean;
  tone: string;
  persona: string;
  target_audience: string;
  vocabulary: string[];
  preferred_phrases: string[];
  forbidden_phrases: string[];
  guidelines: string;
  sample_posts: string[];
  source: string;
}

export interface SubBrand {
  id: string;
  name: string;
  slug: string;
  description: string;
  is_default: boolean;
  colors: string[];
  social_handles: Record<string, string>;
  voices: VoiceProfile[];
}

export interface OnboardingRun {
  id: string;
  website_url: string;
  pages_fetched: number;
  status: string;
  profile: {
    business_name?: string;
    business_summary?: string;
    target_audience?: string;
    key_offerings?: string[];
  };
  voice_guide: {
    tone?: string;
    persona?: string;
    vocabulary?: string[];
    preferred_phrases?: string[];
    forbidden_phrases?: string[];
    guidelines?: string;
  };
  inferred_competitors: Array<{ name: string; positioning: string; confidence: string }>;
  channel_strategy_30d: Array<{ week: string; channel: string; focus: string; cadence: string; goal: string }>;
  seo_snapshot: { score?: number; issues?: string[]; title?: string; word_count?: number; pages_scanned?: number };
  is_simulated: boolean;
}

export interface CmoPlan {
  label: string;
  pipeline: Record<string, number>;
  next_best_actions: Array<{ priority: number; title: string; reason: string; target_tab: MuseTab }>;
}

export interface CmoMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  is_simulated?: boolean;
  created_at: string;
}

export interface CampaignSummary {
  id: string;
  name: string;
  description: string;
  channel: string;
  language: string;
  status: string;
  post_count: number;
  tracking_code: string;
}

export interface AutopilotConfig {
  id: string;
  name: string;
  channel: string;
  language: string;
  theme: string;
  daily_post_count: number;
  is_enabled: boolean;
  last_run_date: string | null;
  last_error: string | null;
}

export interface SocialPlatformStatus {
  platform: string;
  configured: boolean;
  supports_org_posting: boolean;
  mode: "live" | "demo_simulated" | "setup_required" | "not_available_yet";
  missing_env: string[];
  scopes: string[];
}

export interface SocialConnection {
  id: string;
  platform: string;
  account_type: string;
  account_id: string;
  account_name: string;
  status: string;
  last_error: string | null;
  expires_at: string | null;
  is_simulated: boolean;
}
