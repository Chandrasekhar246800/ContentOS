import { z } from "zod";

export type OnboardingStepKey =
  | "welcome"
  | "creator-info"
  | "niche"
  | "audience"
  | "content-preferences"
  | "platforms"
  | "goals";

export const ONBOARDING_STEPS: Array<{
  step: number;
  key: string;
  label: string;
  href: string;
  description: string;
}> = [
  {
    step: 1,
    key: "welcome",
    label: "Welcome",
    href: "/onboarding/welcome",
    description: "Overview & setup expectations",
  },
  {
    step: 2,
    key: "creator-info",
    label: "Creator Info",
    href: "/onboarding/creator-info",
    description: "Identity & primary languages",
  },
  {
    step: 3,
    key: "niche",
    label: "Niche",
    href: "/onboarding/niche",
    description: "Primary focus & hard exclusions",
  },
  {
    step: 4,
    key: "audience",
    label: "Audience",
    href: "/onboarding/audience",
    description: "Demographics, problems & outcomes",
  },
  {
    step: 5,
    key: "content-preferences",
    label: "Preferences",
    href: "/onboarding/content-preferences",
    description: "Styles, personality & capacity",
  },
  {
    step: 6,
    key: "platforms",
    label: "Platforms",
    href: "/onboarding/platforms",
    description: "Eligibility, manual baseline & inspirations",
  },
  {
    step: 7,
    key: "goals",
    label: "Goals",
    href: "/onboarding/goals",
    description: "Growth targets & horizon",
  },
  {
    step: 8,
    key: "persona-review",
    label: "Review Persona",
    href: "/onboarding/persona-review",
    description: "Inspect, lock & activate v1",
  },
  {
    step: 9,
    key: "complete",
    label: "Complete",
    href: "/onboarding/complete",
    description: "Activation summary",
  },
];

export const PLATFORMS = [
  "youtube",
  "instagram",
  "tiktok",
  "x",
  "linkedin",
  "podcast",
  "newsletter",
  "other",
] as const;

export const CONTENT_STYLES = [
  { key: "educational", label: "Educational" },
  { key: "entertainment", label: "Entertainment" },
  { key: "storytelling", label: "Storytelling" },
  { key: "news", label: "News" },
  { key: "tutorials", label: "Tutorials" },
  { key: "commentary", label: "Commentary" },
  { key: "reviews", label: "Reviews" },
  { key: "product_demonstrations", label: "Product Demonstrations" },
  { key: "interviews", label: "Interviews" },
] as const;

export const GOAL_OPTIONS = [
  { key: "follower_growth", label: "Follower Growth" },
  { key: "engagement", label: "Engagement" },
  { key: "brand_partnerships", label: "Brand Partnerships" },
  { key: "lead_generation", label: "Lead Generation" },
  { key: "product_sales", label: "Product Sales" },
  { key: "community_building", label: "Community Building" },
  { key: "authority_building", label: "Authority Building" },
] as const;

export const creatorInfoSchema = z.object({
  creator_name: z.string().trim().min(2, "Creator name is required (min 2 chars)").max(150),
  brand_name: z.string().trim().max(150).optional().nullable(),
  primary_language: z.string().trim().min(2, "Primary language is required").max(40),
  secondary_languages: z.array(z.string().trim().min(1)).max(10),
  country_code: z.string().trim().min(2, "Country code is required").max(10),
  target_geographies: z.array(z.string().trim().min(1)).min(1, "Add at least one target geography"),
  primary_content_platform: z.enum(PLATFORMS),
  active_platforms: z.array(z.enum(PLATFORMS)).min(1, "Select at least one active platform"),
  instagram_username: z.string().trim().max(100).optional().nullable(),
  youtube_channel_handle: z.string().trim().max(120).optional().nullable(),
});

export const nicheSchema = z.object({
  primary_niche: z.string().trim().min(2, "Primary niche is required").max(120),
  secondary_niches: z
    .array(z.string().trim().min(1))
    .max(5, "Maximum 5 secondary niches allowed"),
  topics_of_interest: z.array(z.string().trim().min(1)).min(1, "Add at least one topic of interest"),
  topics_to_avoid: z.array(z.string().trim().min(1)).max(30),
  areas_of_expertise: z.array(z.string().trim().min(1)).min(1, "Add at least one area of expertise"),
  preferred_categories: z.array(z.string().trim().min(1)).max(20),
});

export const audienceSchema = z.object({
  target_age_groups: z.array(z.string().trim().min(1)).min(1, "Select at least one age group"),
  audience_geographies: z.array(z.string().trim().min(1)).min(1, "Add at least one audience region"),
  audience_languages: z.array(z.string().trim().min(1)).min(1, "Add at least one audience language"),
  audience_interests: z.array(z.string().trim().min(1)).min(1, "Add at least one audience interest"),
  audience_knowledge_level: z.enum(["beginner", "intermediate", "advanced", "mixed"]),
  audience_problems: z.array(z.string().trim().min(1)).min(1, "Add at least one audience problem"),
  desired_outcomes: z.array(z.string().trim().min(1)).min(1, "Add at least one desired outcome"),
});

export const contentPreferencesSchema = z.object({
  content_styles: z
    .array(
      z.object({
        style: z.enum([
          "educational",
          "entertainment",
          "storytelling",
          "news",
          "tutorials",
          "commentary",
          "reviews",
          "product_demonstrations",
          "interviews",
        ]),
        priority: z.number().int().min(1).max(5),
      })
    )
    .min(1, "Keep at least one content style preference"),
  personality: z.object({
    communication_style: z.string().trim().min(2, "Communication style is required").max(120),
    humor_preference: z.enum(["none", "subtle", "dry_wit", "high_energy", "satirical"]),
    storytelling_style: z.string().trim().min(2, "Storytelling style is required").max(120),
    technical_depth: z.enum(["accessible", "balanced", "deep_dive"]),
    preferred_hooks: z.array(z.string().trim().min(1)).min(1, "Add at least one preferred hook"),
    emotional_tone: z.string().trim().min(2, "Emotional tone is required").max(120),
    presentation_preferences: z
      .array(z.string().trim().min(1))
      .min(1, "Add at least one presentation preference"),
    content_values: z.array(z.string().trim().min(1)).min(1, "Add at least one content value"),
  }),
  production_constraints: z.object({
    videos_per_week: z.number().int().min(1).max(35),
    avg_video_length_minutes: z.number().int().min(1).max(180),
    editing_capacity: z.enum(["solo_minimal", "part_time", "dedicated", "studio_team"]),
    research_capacity: z.enum(["solo_minimal", "part_time", "dedicated", "studio_team"]),
    available_equipment: z.array(z.string().trim().min(1)).max(20),
    team_size: z.number().int().min(1).max(100),
    production_budget_tier: z.enum(["zero_budget", "lean", "growth", "production_studio"]),
  }),
});

export const platformsSchema = z.object({
  youtube_connection_mode: z.enum(["not_connected", "manual_import_only"]),
  instagram_connection_mode: z.enum(["not_connected", "manual_import_only"]),
  competitors: z.array(
    z.object({
      name: z.string().trim().min(1, "Creator name required"),
      platform: z.enum(PLATFORMS),
      handle_or_url: z.string().trim().min(2, "Handle or URL required"),
      notes: z.string().trim().optional().nullable(),
    })
  ),
});

export const goalsSchema = z.object({
  primary_goal: z.enum([
    "follower_growth",
    "engagement",
    "brand_partnerships",
    "lead_generation",
    "product_sales",
    "community_building",
    "authority_building",
  ]),
  secondary_goals: z.array(
    z.object({
      goal: z.enum([
        "follower_growth",
        "engagement",
        "brand_partnerships",
        "lead_generation",
        "product_sales",
        "community_building",
        "authority_building",
      ]),
      rank: z.number().int().min(1).max(7),
    })
  ),
  target_horizon_months: z.number().int().min(1).max(60),
  custom_goal_notes: z.string().trim().max(1000).optional().nullable(),
});
