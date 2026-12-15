# ContentOS — Raw Application Structural Design Specification (`design.md`)

**Target Consumer:** External UI/UX Design Generation Engine  
**Implementation Status:** Consolidated Phase 0 Auth/App Shell (`/login`, `/register`, `/verify-email`, `/forgot-password`, `/reset-password`, `/invitations/accept`, `/app`, `/app/account/{profile,organization,team,security}`) complete; Consolidated Phase 1 Onboarding (`/onboarding/*`) & Persona (`/app/persona/*`) UI in active implementation; Phase 2+ discovery/workspace/revenue screens deferred.  
**Style Constraint:** This document specifies **structural information architecture, data contracts, interactions, states, and permissions only**. Visual styling (colors, typography, gradients, shadows, animations, exact spacing, brand visuals) is intentionally omitted and left to the design engine.

---

## 1. Global Application Shells & Navigation Architecture

### 1.1 Public Shell
- **Regions:** Top Navigation Bar, Main Content Area, Footer.
- **Navigation Elements:** Brand Logo Slot, Links (`Features` -> `/features`, `How It Works` -> `/how-it-works`, `Pricing` -> `/pricing`, `Contact` -> `/contact`), Auth Actions (`Login` -> `/login`, `Get Started` -> `/register`).
- **Responsive Behavior:** Collapses top links into a mobile menu drawer on narrow viewports.

### 1.2 Onboarding Shell
- **Regions:** Step Header (Progress Indicator + Save & Exit Trigger), Centered Step Content Area, Bottom Step Navigation Bar (`Back`, `Skip` where optional, `Save & Continue`).
- **Navigation Elements:** 9-step linear progress stepper.

### 1.3 Authenticated Application Shell
- **Regions:** Persistent Left Sidebar, Top Utility Bar, Main Workspace Content Area, Slide-over Drawer Container, Modal Overlay Container, Toast/Alert Region.
- **Top Utility Bar:** Workspace/Organization Switcher, Creator Profile Switcher (for multi-creator agencies), Global Search Trigger, Last Recommendation Refresh Timestamp Indicator, Notification Bell (unread badge + popover), User Account Menu (`Profile`, `Settings`, `Logout`).
- **Left Sidebar Navigation Groups:**
  1. **Overview:** `Dashboard` (`/app`)
  2. **Content Intelligence:** `Recommendations` (`/app/intelligence/recommendations`), `Discover` (`/app/intelligence/discover`), `Trending Topics` (`/app/intelligence/trends`), `Saved Topics` (`/app/intelligence/saved`), `Research Workspace` (`/app/intelligence/research`), `Script Workspace` (`/app/intelligence/scripts`), `Content Calendar` (`/app/intelligence/calendar`), `Published Content` (`/app/intelligence/published`), `Performance Analytics` (`/app/intelligence/analytics`)
  3. **Creator Persona:** `Persona Overview` (`/app/persona`), `Persona Editor` (`/app/persona/edit`), `Audience Profile` (`/app/persona/audience`), `Niche Preferences` (`/app/persona/niche`), `Style Preferences` (`/app/persona/style`), `Persona History` (`/app/persona/history`)
  4. **Revenue OS:** *(Hidden/gated when role lacks revenue read access)* `Revenue Dashboard` (`/app/revenue`), `Deals Pipeline` (`/app/revenue/deals`), `Deliverables` (`/app/revenue/deliverables`), `Brands` (`/app/revenue/brands`), `Agencies` (`/app/revenue/agencies`), `Invoices` (`/app/revenue/invoices`), `Payments` (`/app/revenue/payments`), `Reminders` (`/app/revenue/reminders`), `Financial Reports` (`/app/revenue/reports`)
  5. **Account:** `Profile` (`/app/account/profile`), `Organization` (`/app/account/organization`), `Team Members` (`/app/account/team`), `Connected Platforms` (`/app/account/integrations`), `Notifications` (`/app/account/notifications`), `Subscription` (`/app/account/subscription`), `Security` (`/app/account/security`), `Preferences` (`/app/account/preferences`)
  6. **Platform Admin:** *(Rendered ONLY for `platform_admin`)* `Tenant Overview` (`/admin/tenants`), `User Management` (`/admin/users`), `Connector Health` (`/admin/connectors`), `Background Jobs` (`/admin/jobs`), `AI Usage` (`/admin/ai-usage`), `System Logs` (`/admin/logs`), `Operational Metrics` (`/admin/metrics`)
- **Responsive Behavior:** Sidebar collapses into a toggleable drawer on tablet/mobile; tables convert to stacked summary cards or horizontal scroll containers with pinned primary columns.

---

## 2. Public Website Pages

### 2.1 Landing Page
- **Route:** `/`
- **Purpose:** Communicate ContentOS value proposition (Content Intelligence OS + Revenue OS) and convert visitors to registration or demo inquiry.
- **User Roles:** Public (unauthenticated), Authenticated (shows "Go to Dashboard" CTA).
- **Layout Regions:** Public Shell -> Hero Region, Module Overview Region, Workflow Preview Region, Trust/Principles Region, Final CTA Region.
- **Sections & Components:** Hero Banner (Headline, Subheadline, Primary CTA, Secondary CTA), Two-Column Module Summary (`Content Intelligence OS`, `Revenue OS`), Evidence-Based Principles List (no fabricated viral guarantees), FAQ Accordion.
- **Actions:** Navigate to `/register`, `/how-it-works`, `/pricing`, `/contact`.
- **States:** Static/SSR; graceful fallback if dynamic pricing summary endpoint unavailable.
- **Related Pages:** `/features`, `/how-it-works`, `/pricing`, `/register`, `/login`.

### 2.2 Features Page
- **Route:** `/features`
- **Purpose:** Detailed breakdown of Content Intelligence OS, Revenue OS, and Multi-Tenant Security capabilities.
- **User Roles:** Public.
- **Sections & Components:** Feature Category Tabs (`Intelligence`, `Workspace`, `Revenue & GST`, `Security & Multi-Tenancy`), Capability Cards (Title, Description, Supported Data Fields).
- **Actions:** Switch feature tab, navigate to `/register`.
- **Related Pages:** `/`, `/how-it-works`, `/pricing`.

### 2.3 Pricing Page
- **Route:** `/pricing`
- **Purpose:** Present commercial SaaS tiers, module entitlements, and creator/agency limits (noting trial/waitlist status when live billing is inactive).
- **User Roles:** Public.
- **Sections & Components:** Billing Cycle Toggle (`Monthly` / `Annual`), Plan Comparison Cards (`Starter Creator`, `Pro Creator`, `Agency / Studio`), Feature Entitlement Matrix Table, FAQ Accordion.
- **Data Fields:** `plan_name`, `price_inr`, `price_usd`, `creator_seats`, `monthly_ai_credits`, `discovery_sources`, `revenue_os_included`.
- **Actions:** Toggle billing period, select plan -> `/register?plan=...`, contact sales -> `/contact`.
- **Loading/Error/Empty States:** Skeleton cards while fetching plan catalog; fallback static catalog message on error.
- **Related Pages:** `/register`, `/contact`, `/app/account/subscription`.

### 2.4 How It Works Page
- **Route:** `/how-it-works`
- **Purpose:** Explain the end-to-end intelligence pipeline (Onboarding -> 6-Day Discovery -> Decision & Validator -> Daily Top 10 -> Workspace -> Continuous Learning) and Revenue OS loop.
- **User Roles:** Public.
- **Sections & Components:** Numbered Stage Timeline, Pipeline Flow Summary, Transparency & Data-Ethics Callout.
- **Related Pages:** `/features`, `/register`.

### 2.5 Contact Page
- **Route:** `/contact`
- **Purpose:** Capture agency/creator inquiries and support requests.
- **User Roles:** Public.
- **Forms:** Contact Inquiry Form (`full_name` required, `email` required, `organization_name` optional, `inquiry_type` select: `Agency Demo | Creator Access | Support | Partnership`, `message` required min 20 chars).
- **Actions:** Submit inquiry.
- **States:** Submitting spinner on button; inline field validation errors; submission confirmation banner; server error retry alert.
- **Related Pages:** `/`, `/pricing`.

### 2.6 Login Page
- **Route:** `/login`
- **Purpose:** Authenticate existing users via email/password and redirect to active workspace or onboarding.
- **User Roles:** Unauthenticated.
- **Forms:** Login Form (`email` required valid email, `password` required, `remember_device` checkbox).
- **Actions:** Submit login, click "Forgot Password" (opens Password Reset Request Modal), navigate to `/register`.
- **Modals:** Forgot Password Modal (`email` input, submit reset link).
- **States:** Submitting state; invalid credential banner (generic message without user enumeration); rate-limit cooldown warning.
- **Related Pages:** `/register`, `/app`, `/onboarding/welcome`.

### 2.7 Registration Page
- **Route:** `/register`
- **Purpose:** Create user account, initial Organization, and default Workspace, then route into Onboarding.
- **User Roles:** Unauthenticated.
- **Forms:** Registration Form (`full_name` required, `email` required, `password` required min 12 chars + strength meter, `organization_name` required, `account_type` select: `Solo Creator | Agency / Network`, `accept_terms` checkbox required).
- **Actions:** Register & Start Onboarding, navigate to `/login`.
- **States:** Field-level Zod validation; duplicate-email error; loading state during org provisioning.
- **Related Pages:** `/login`, `/onboarding/welcome`.

---

## 3. Onboarding Flow Pages (`/onboarding/*`)

**Shared Roles:** `org_owner`, `org_admin`, `creator`, `manager`.  
**Shared Error/Loading/Empty States:** Step autosave indicator (`Saving...` / `Saved`), validation summary on failed Next, resume-from-last-step recovery on reload.

### 3.1 Welcome
- **Route:** `/onboarding/welcome`
- **Purpose:** Orient user, confirm creator profile creation vs team setup, and explain how onboarding powers the Persona Engine.
- **Components:** Overview Checklist, Estimated Time Indicator, Primary Action (`Start Setup`), Secondary Action (`Skip to Dashboard` — creates minimal draft persona).
- **Related Pages:** `/onboarding/creator-info`.

### 3.2 Creator Information
- **Route:** `/onboarding/creator-info`
- **Purpose:** Collect Identity fields for the creator persona.
- **Forms:** `creator_name` (required), `brand_name` (optional), `primary_language` (select, required), `secondary_languages` (multi-select), `country_code` (select, required), `target_geographies` (multi-select), `primary_content_platform` (select: `YouTube | Instagram | LinkedIn | X | Podcast | Multi-platform`), `active_platforms` (checkbox group), `instagram_username` (optional handle).
- **Actions:** Validate & Save Step -> `/onboarding/niche`.

### 3.3 Niche Selection
- **Route:** `/onboarding/niche`
- **Purpose:** Define core topical territory and strict topic exclusions.
- **Forms:** `primary_niche` (searchable select + custom, required), `secondary_niches` (multi-tag, max 5), `topics_of_interest` (tag list), `topics_to_avoid` (tag list — treated as hard exclusion filter), `areas_of_expertise` (tag list), `preferred_categories` (multi-select).
- **Actions:** Back, Save & Continue -> `/onboarding/audience`.

### 3.4 Audience Definition
- **Route:** `/onboarding/audience`
- **Purpose:** Structure target viewer demographics, knowledge level, pain points, and outcomes.
- **Forms:** `target_age_groups` (multi-select checkboxes: `13-17`, `18-24`, `25-34`, `35-44`, `45+`), `audience_geographies` (multi-select), `audience_languages` (multi-select), `audience_interests` (tag list), `audience_knowledge_level` (radio: `Beginner | Intermediate | Advanced | Mixed`), `audience_problems` (repeatable text/tag list, min 1), `desired_outcomes` (repeatable text/tag list, min 1).
- **Actions:** Back, Save & Continue -> `/onboarding/content-preferences`.

### 3.5 Content Preferences (Style, Personality & Constraints)
- **Route:** `/onboarding/content-preferences`
- **Purpose:** Capture weighted content formats, creator personality traits, and realistic production constraints.
- **Sections & Forms:**
  - *Section A — Content Style (multi-select with 1–5 priority ranker):* `Educational`, `Entertainment`, `Storytelling`, `News`, `Tutorials`, `Commentary`, `Reviews`, `Product Demonstrations`, `Interviews`.
  - *Section B — Creator Personality:* `communication_style` (select), `humor_preference` (radio: `None | Subtle | Witty | High-Energy`), `storytelling_style` (select), `technical_depth` (slider/radio 1–5), `preferred_hooks` (multi-select), `emotional_tone` (multi-select), `presentation_preferences` (multi-select: `Talking Head | Screen Share | B-Roll Voiceover | Whiteboard | Skit`), `content_values` (tag list).
  - *Section C — Production Constraints:* `videos_per_week` (number), `avg_video_length_minutes` (number), `editing_capacity` (select: `Solo Basic | Solo Advanced | Dedicated Editor | Team`), `research_capacity` (select), `available_equipment` (multi-select), `team_size` (number), `production_budget_tier` (select).
- **Actions:** Back, Save & Continue -> `/onboarding/platforms`.

### 3.6 Platform Connection
- **Route:** `/onboarding/platforms`
- **Purpose:** Connect authorized Instagram/YouTube accounts via OAuth or upload manual analytics baseline, and optionally add inspiration/competitor references.
- **Sections & Components:**
  - *Authorized Connections:* Instagram Connect Card (OAuth trigger + account-type eligibility note), YouTube Connect Card (OAuth trigger).
  - *Manual Fallback:* "Import Analytics Manually" Drawer Trigger (CSV/JSON upload).
  - *Competitors & Inspirations:* Repeatable List (`creator_name`, `platform`, `profile_url_or_handle`, `why_admired`).
- **Drawers:** Manual Import Drawer (file dropzone, platform selector, column mapping preview).
- **States:** OAuth pending spinner; OAuth denied/error banner with manual fallback CTA; empty competitor list state.
- **Actions:** Connect OAuth, Upload Manual File, Add/Remove Competitor, Back, Save & Continue -> `/onboarding/goals`.

### 3.7 Goals
- **Route:** `/onboarding/goals`
- **Purpose:** Rank creator business & growth objectives.
- **Forms:** `primary_goal` (required select) & `secondary_goals` (ranked multi-select from: `Follower Growth`, `Engagement`, `Brand Partnerships`, `Lead Generation`, `Product Sales`, `Community Building`, `Authority Building`), `target_horizon_months` (select: `3 | 6 | 12`), `custom_goal_notes` (textarea optional).
- **Actions:** Back, Generate Initial Persona & Continue -> `/onboarding/persona-review`.

### 3.8 Persona Review
- **Route:** `/onboarding/persona-review`
- **Purpose:** Display the generated structured `CreatorPersona` v1 and allow immediate manual corrections or field locking before activation.
- **Components:** Structured Persona Preview Cards (Identity, Niche, Audience, Style, Storytelling, Restrictions, Production Capacity, Goals), Inline Edit Triggers, Lock Field Toggles ("Prevent AI auto-refinement from changing this field").
- **Loading State:** Multi-step progress status while generating Persona v1 + vector embedding.
- **Error State:** Retry generation button; option to save raw answers and finish later.
- **Actions:** Edit Section, Toggle Lock, Approve & Activate Persona -> `/onboarding/complete`.

### 3.9 Completion
- **Route:** `/onboarding/complete`
- **Purpose:** Confirm Persona v1 activation and trigger initial recommendation snapshot generation.
- **Components:** Setup Summary Card, Initial Discovery Status Indicator ("Generating first Top 10 recommendations"), Primary CTA (`Go to Dashboard` -> `/app`), Secondary CTA (`Explore Content Discovery` -> `/app/intelligence/discover`).

---

## 4. Main Application Pages (`/app/*`)

### 4.1 Dashboard
- **Route:** `/app`
- **Purpose:** Central daily command center combining Content Intelligence highlights, Revenue OS snapshot, deadlines, and alerts.
- **User Roles:** `org_owner`, `org_admin`, `creator`, `manager`, `finance_manager`, `viewer` (Revenue widget hidden for `viewer` or roles without finance read).
- **Layout Regions:** Top Refresh/Summary Strip, Two-Column Primary Grid (Left: Top 10 Recommendations + Trending Topics; Right: Content Performance Summary + Revenue Summary + Upcoming Deadlines + Recent Notifications).
- **Components & Data Fields:**
  - *Refresh Header:* `last_refreshed_at`, `window_hours` badge (`144h` default), `eligible_count` badge (e.g., `8 of 10` if fewer passed validator), Manual Refresh button (disabled with cooldown timer when recently refreshed).
  - *Top 10 Recommendations Compact List:* `rank`, `topic_title`, `platform_source`, `trend_score`, `validation_score`, `persona_match_pct`, `suggested_angle`, `confidence_level`, quick actions (`Save`, `Dismiss`, `Generate Outline`, `Open Detail`).
  - *Trending Topics Widget:* Top 5 clusters (`cluster_label`, `platforms_present`, `momentum_indicator`).
  - *Content Performance Summary Card:* `published_last_30d`, `median_views`, `avg_normalized_ratio_vs_baseline`.
  - *Revenue Summary Card (Permission-gated):* Strictly separated values: `contracted_month`, `invoiced_month`, `collected_month`, `outstanding_total` (never merged).
  - *Upcoming Deadlines Widget:* Deliverable due dates + Invoice due dates sorted chronologically.
  - *Notifications Preview:* Unread items list + "View All".
- **Empty States:** Fewer than 10 validated items (displays exact count + `shortfall_reason`); No connected/published analytics yet; No active deals yet.
- **Loading/Error States:** Independent per-widget skeletons and isolated widget error retries (Revenue failure does not break Recommendations).
- **Related Pages:** `/app/intelligence/recommendations`, `/app/revenue`, `/app/intelligence/calendar`.

---

### 4.2 Content Intelligence Pages (`/app/intelligence/*`)

#### 4.2.1 Discover
- **Route:** `/app/intelligence/discover`
- **Purpose:** Browse and filter raw/normalized content opportunities ingested across authorized sources within configurable freshness windows.
- **User Roles:** `org_owner`, `org_admin`, `creator`, `manager`, `viewer`.
- **Filters:** `window_hours` (`6h | 12h | 24h | 72h | 144h` default `144h`), `platform` (multi-select), `language`, `topic_tag`, `min_evidence_confidence`, `search_query`.
- **Components:** Filter Bar, "Import External URL" Button (for TikTok/X/articles), Paginated Candidate Feed Cards (`title`, `platform`, `author_name`, `published_at`, `observed_metrics` with explicit `N/A` for unavailable fields, `evidence_confidence`, `source_url`), Topic Detail Drawer Trigger.
- **Modals:** Import External Reference Modal (`url` required, `platform` select, `title` optional, `notes` optional, `observed_views_manual` optional).
- **Actions:** Filter, Load More (cursor pagination), Save to Workspace, Send to Research, Open Source URL (external), Open Detail Drawer.
- **Empty/Loading/Error States:** No matches for selected 6h window (suggest expanding to 6 days); cursor skeleton list; connector degradation banner when a source is rate-limited.

#### 4.2.2 Trending Topics
- **Route:** `/app/intelligence/trends`
- **Purpose:** Explore clustered emerging themes and cross-platform momentum rather than isolated posts.
- **User Roles:** `org_owner`, `org_admin`, `creator`, `manager`, `viewer`.
- **Filters:** `window_hours`, `min_platforms_count`, `saturation_level` (`Low | Medium | High`), `persona_relevance_min`.
- **Components:** Topic Cluster Cards/Table (`cluster_label`, `platforms_present`, `item_count`, `velocity_trend`, `saturation_score`, `persona_relevance_score`), Cluster Detail Link.
- **Actions:** Inspect Topic Details (`/app/intelligence/trends/:clusterId`), Save Cluster, Start Draft from Cluster.

#### 4.2.3 Topic Details
- **Route:** `/app/intelligence/trends/:id` (and `/app/intelligence/topics/:id`)
- **Purpose:** Deep-dive evidence view for a specific topic cluster or discovered candidate.
- **User Roles:** `org_owner`, `org_admin`, `creator`, `manager`, `viewer`.
- **Sections & Data Fields:**
  - *Header:* `title`, `platform_or_platforms`, `published_at`, `discovered_at`, `last_observed_at`, `evidence_confidence`.
  - *Observed Metrics Table:* `views`, `likes`, `comments`, `shares`, `engagement_velocity`, `author_audience_size` (each explicitly tagged `Observed` or `Unavailable`).
  - *Scoring Breakdown:* All 7 weighted factors (`Persona relevance`, `Engagement velocity`, `Freshness`, `Audience relevance`, `Cross-platform momentum`, `Content differentiation`, `Production feasibility`) + `scoring_version`.
  - *Validator Assessment:* `score` (`/10`), `approved`, `confidence`, `reasons[]`, `risks[]`, `recommended_angle`.
  - *Related Cross-Platform Evidence List:* Linked source URLs and summaries.
- **Actions:** Save Topic, Dismiss, Request Alternative Angle, Generate Outline, Open in Research Workspace, Open in Script Workspace.

#### 4.2.4 Recommendation Feed (Daily Top 10)
- **Route:** `/app/intelligence/recommendations`
- **Purpose:** Dedicated view of the active ranked Top ≤10 recommendations with full explainability and workflow actions.
- **User Roles:** `org_owner`, `org_admin`, `creator`, `manager`, `viewer` (read-only for `viewer`).
- **Filters:** `status` (`Active | Saved | Dismissed | Planned | Published`), `confidence_level` (`High | Medium | Low`), `platform_source`.
- **Components:** Snapshot Metadata Bar (`generated_at`, `shortlisted_evaluated_count` [100], `eligible_count`, `shortfall_reason` if <10, Refresh CTA), Ranked Recommendation Cards (`rank`, `topic_title`, `short_description`, `platform_source`, `original_url`, `published_at`, `available_engagement_evidence`, `trend_score`, `validation_score`, `persona_match`, `suggested_angle`, `suggested_hook`, `storytelling_approach`, `recommended_language`, `estimated_effort`, `why_selected`, `confidence_level`).
- **Actions:** `Save`, `Dismiss` (opens optional reason popover), `Request Alternative Angle` (calls AI gateway), `Generate Outline`, `Generate Script`, `Mark as Planned`, `Mark as Published` (opens Link Publication Modal).
- **Modals:** Alternative Angle Modal (shows newly generated angle + apply button); Link Publication Modal (`platform`, `post_url`, `published_at`).
- **Empty State:** Explicit explanation if fewer than 10 or 0 of the 100 Validator-evaluated candidates scored strictly above 5.0.

#### 4.2.5 Saved Topics
- **Route:** `/app/intelligence/saved`
- **Purpose:** Manage bookmarked opportunities queued for future content production.
- **User Roles:** `org_owner`, `org_admin`, `creator`, `manager`.
- **Tables/Lists:** Saved Items Table (`topic_title`, `source_platform`, `saved_at`, `validation_score`, `recommended_language`, `status`, `actions`).
- **Actions:** Move to Research, Generate Outline, Remove from Saved, Mark Planned.

#### 4.2.6 Research Workspace
- **Route:** `/app/intelligence/research` (supports `?draftId=...` or `?topicId=...`)
- **Purpose:** Synthesize source references, key facts, audience questions, and angle notes before drafting a script.
- **User Roles:** `org_owner`, `org_admin`, `creator`, `manager`.
- **Layout Regions:** Left Source Evidence Panel, Center Structured Research Notes Editor, Right AI Research Assistant Panel.
- **Data Fields:** `title`, `linked_recommendation_id`, `source_references[]` (`url`, `title`, `key_takeaways`), `target_audience_pain_point`, `fact_check_notes`, `angle_summary`.
- **Actions:** Add Source Reference URL, Summarize Evidence (cited), Generate Talking Points, Promote to Script Workspace.

#### 4.2.7 Script Workspace
- **Route:** `/app/intelligence/scripts` (and `/app/intelligence/scripts/:draftId`)
- **Purpose:** Draft original hooks, outlines, full scripts, and CTAs adapted to the creator's active Persona language and storytelling format.
- **User Roles:** `org_owner`, `org_admin`, `creator`, `manager`.
- **Layout Regions:** Draft List Sidebar/Switcher, Main Editor (`Outline` / `Script` / `Hooks & CTAs` tabs), Right Context Panel (Active `PersonaVersion` summary, `language` selector e.g. Telugu/English/Hindi, `storytelling_style`, Source Citations reminder, Anti-Copy attribution notice).
- **Forms:** Draft Editor (`title`, `target_platform`, `language`, `hook_structure_tag`, `storytelling_format`, `topic_category`, `target_duration_seconds`, `status`, `hooks[]`, `outline_sections[]`, `script_body`, `cta_options[]`, `scheduled_for`).
- **Actions:** Generate Hooks, Generate Outline, Draft Original Script, Adapt Language/Tone, Save Draft, Schedule on Calendar, Mark Published.
- **Loading/Error States:** Streaming/SSE progress indicator during generation; AI budget limit exceeded alert with remaining quota display.

#### 4.2.8 Content Calendar
- **Route:** `/app/intelligence/calendar`
- **Purpose:** Visual schedule of planned, scripted, and published content alongside active sponsorship deliverable deadlines.
- **User Roles:** `org_owner`, `org_admin`, `creator`, `manager`.
- **Filters:** `month_or_week_view`, `platform`, `status`, `include_deal_deliverables` toggle.
- **Components:** Calendar Grid (Month / Week toggle), Unscheduled Drafts Drawer, Calendar Event Cards (`title`, `platform`, `status`, `scheduled_for`, `linked_deal_badge`).
- **Actions:** Reschedule date/time, Open Draft, Create New Planned Slot, Mark Published.

#### 4.2.9 Published Content
- **Route:** `/app/intelligence/published`
- **Purpose:** Registry of published videos/posts linked back to recommendations and drafts, tracking captured metrics.
- **User Roles:** `org_owner`, `org_admin`, `creator`, `manager`, `viewer`.
- **Tables:** Published Content Table (`title`, `platform`, `published_at`, `duration_seconds`, `hook_structure_tag`, `storytelling_format`, `topic_category`, `linked_recommendation`, `views`, `likes`, `comments`, `shares`, `saves`, `avg_retention_pct`, `normalized_ratio`, `data_source: API|Manual`, `actions`).
- **Modals:** Log Published Content Modal (`title`, `platform`, `post_url`, `published_at`, `duration_seconds`, `hook_structure_tag`, `storytelling_format`, `topic_category`, `draft_id` optional); Update Manual Metrics Modal (`views`, `likes`, `comments`, `shares`, `saves`, `reach`, `watch_time_minutes`, `avg_retention_pct`, `audience_size_at_publish`).
- **Actions:** Sync Account Metrics, Manually Log Publication, Enter/Update Manual Metrics, View Performance Detail.

#### 4.2.10 Performance Analytics
- **Route:** `/app/intelligence/analytics`
- **Purpose:** Evaluate creator-specific normalized content performance against creator baselines and surface Continuous Learning insights.
- **User Roles:** `org_owner`, `org_admin`, `creator`, `manager`, `viewer`.
- **Filters:** `date_range`, `platform`, `content_format`, `language`, `duration_bucket`, `topic_category`, `recommendation_origin` (`All | From ContentOS | Organic`).
- **Components:** KPI Summary Row (`total_published`, `median_normalized_performance`, `avg_retention_pct`, `avg_save_share_rate`, `engagement_per_follower`, `outperformed_rate`, `recommendation_hit_rate`), Normalized Performance Trend Chart (Recharts), Creator Affinity Breakdown Charts (`Hook Structures`, `Storytelling Formats`, `Language`, `Duration Buckets`, `Topic Categories`), Outcome Evaluation Table (`title`, `baseline_views`, `actual_views`, `retention_pct`, `shares_saves`, `normalized_ratio`, `outcome_tier`), Pending Learning Proposals Banner (links to human-approved scoring review), Feedback Notes Drawer.
- **Empty State:** Shown when fewer than 3 published records have captured metrics.

---

### 4.3 Creator Persona Pages (`/app/persona/*`)

**User Roles:** `org_owner`, `org_admin`, `creator`, `manager` (`viewer` read-only).

#### 4.3.1 Persona Overview
- **Route:** `/app/persona`
- **Purpose:** Display active `CreatorPersona` summary, version number, locked fields, and performance baseline.
- **Components:** Active Version Header (`version_number`, `updated_at`, `source_reason`), Section Summary Cards (Identity, Niche, Audience, Style, Storytelling, Restrictions, Production Capacity, Goals, Baseline), "Request AI Refinement Suggestion" Action (opens Diff Preview Modal — never auto-overwrites locked fields).
- **Modals:** AI Refinement Diff Modal (side-by-side current vs suggested changes, respecting `locked_fields`, explicit `Approve New Version` or `Discard`).

#### 4.3.2 Persona Editor
- **Route:** `/app/persona/edit`
- **Purpose:** Full structured editor across all persona categories with field-level lock toggles.
- **Forms:** Tabbed or sectioned form covering Identity, Restrictions, Production Capacity, Goals, and Competitors/Inspirations, with per-section Lock Toggle and `change_summary` note on save.
- **Actions:** Save as New Version, Cancel.

#### 4.3.3 Audience Profile
- **Route:** `/app/persona/audience`
- **Purpose:** Focused editor for audience demographics, knowledge level, problems, and desired outcomes.
- **Forms:** Same fields as Onboarding Audience step + Lock toggle.

#### 4.3.4 Niche Preferences
- **Route:** `/app/persona/niche`
- **Purpose:** Manage primary/secondary niches, expertise areas, priority topics, and hard-excluded topics.
- **Forms:** Same fields as Onboarding Niche step + Exclude-Topic Impact Preview ("X active recommendations match removed topics").

#### 4.3.5 Style Preferences
- **Route:** `/app/persona/style`
- **Purpose:** Manage content format priority weights, storytelling style, humor, technical depth, hooks, and presentation mode.
- **Forms:** Style Priority Ranker + Personality controls + Lock toggle.

#### 4.3.6 Persona History
- **Route:** `/app/persona/history`
- **Purpose:** Audit and compare historical `PersonaVersion` snapshots and restore prior versions.
- **Tables:** Version History Table (`version_number`, `created_at`, `edited_by`, `source_reason`, `change_summary`, `actions`).
- **Drawers:** Version Diff Drawer (compares selected version vs active version field-by-field).
- **Actions:** Inspect Version, Compare Diff, Restore as New Active Version (with confirmation modal).

---

### 4.4 Revenue OS Pages (`/app/revenue/*`)

**Permission Gate:** Accessible to `org_owner`, `org_admin`, `finance_manager`, `manager` (CRM/Deals), `creator` (configurable read/own deals). `viewer` receives Permission Denied state.

#### 4.4.1 Revenue Dashboard
- **Route:** `/app/revenue`
- **Purpose:** Executive financial overview with strict separation of revenue categories and upcoming payment obligations.
- **Components:**
  - *5 Strictly Separated Metric Cards:* `Contracted Revenue`, `Invoiced Revenue`, `Collected Revenue`, `Outstanding Receivables`, `Forecasted Revenue (with confidence range)`.
  - *Charts (Recharts):* Monthly Collected vs Invoiced Bar Chart, Pipeline Stage Value Breakdown.
  - *Action Queues:* Overdue Invoices Table, Pending Reminder Drafts List, Upcoming Deliverables Due.
- **Filters:** `period` (`This Month | This Quarter | FY | Custom`), `currency`.
- **Actions:** Navigate to Deals, Create Deal, Review Reminder Drafts, Open Financial Reports.

#### 4.4.2 Brand Directory
- **Route:** `/app/revenue/brands`
- **Purpose:** Manage sponsor brands, GSTIN/billing details, and per-brand revenue history.
- **Filters:** `search`, `industry`, `has_active_deals`.
- **Tables:** Brands Table (`name`, `industry`, `gstin`, `state_code`, `primary_contact`, `total_deals`, `collected_revenue`, `outstanding_balance`, `actions`).
- **Drawers/Modals:** Create/Edit Brand Modal (`name` required, `industry`, `website`, `gstin` validated format, `state_code`, `billing_address`, `notes`); Brand Detail Drawer (linked contacts, deals, invoices).

#### 4.4.3 Agency Directory
- **Route:** `/app/revenue/agencies`
- **Purpose:** Manage talent/media agencies, default payment terms, and historical payment punctuality.
- **Tables:** Agencies Table (`name`, `default_payment_terms_days`, `primary_contact`, `active_deals_count`, `avg_days_to_pay`, `late_payment_rate`, `actions`).
- **Modals/Drawers:** Create/Edit Agency Modal, Agency Detail Drawer (payment behavior history).

#### 4.4.4 Deals Pipeline
- **Route:** `/app/revenue/deals`
- **Purpose:** Manage sponsorship deals across stages (`Lead` -> `Negotiation` -> `Confirmed` -> `Production` -> `Submitted` -> `Published` -> `Invoiced` -> `Payment Due` -> `Paid` + `Cancelled | Disputed | Partially Paid | Overdue`).
- **Filters:** `view_mode` (`Board | Table`), `stage` (multi-select), `brand_id`, `agency_id`, `creator_id`, `date_range`.
- **Components:** Stage Pipeline View (accessible stage move buttons + drag/reorder fallback) and Deals Table (`title`, `brand`, `agency`, `stage`, `deal_value`, `currency`, `gst_mode`, `payment_terms_days`, `due_date`, `actions`).
- **Modals:** Create Deal Modal (`title`, `brand_id`, `agency_id`, `creator_id`, `deal_value` decimal, `currency`, `gst_applicable`, `gst_mode`, `gst_rate`, `payment_terms_days`, `contract_date`, `campaign_dates`).
- **Actions:** Create Deal, Transition Stage (validated with confirmation for `Cancelled`/`Disputed`), Open Deal Details.

#### 4.4.5 Deal Details
- **Route:** `/app/revenue/deals/:dealId`
- **Purpose:** Single-deal command center for contract details, deliverables, linked invoices, payments, and audit trail.
- **Sections & Components:**
  - *Deal Header:* `title`, `brand`, `agency`, `stage` selector, `deal_value`, `currency`.
  - *Contract & Terms Card:* `contact_person`, `email`, `phone`, `contract_date`, `campaign_start`, `campaign_end`, `payment_terms_days`, `gst_configuration`, `contract_attachment` upload/download.
  - *Deliverables Sub-table:* `title`, `platform`, `format`, `due_date`, `status`, `published_url` + Add/Edit Deliverable action.
  - *Linked Invoices & Payments Card:* Invoice statuses, `Create Invoice from Deal` action.
  - *Notes & Activity Audit Log.*

#### 4.4.6 Deliverables
- **Route:** `/app/revenue/deliverables`
- **Purpose:** Cross-deal operational tracker for all sponsorship deliverables and due dates.
- **Filters:** `status` (`Pending | In Progress | Submitted | Approved | Published`), `platform`, `due_window`, `brand_id`.
- **Tables:** Deliverables Table (`deliverable_title`, `deal_title`, `brand`, `platform`, `due_date`, `status`, `published_url`, `actions`).
- **Actions:** Update Status, Attach Published URL, Jump to Deal.

#### 4.4.7 Invoices
- **Route:** `/app/revenue/invoices` (and Detail `/app/revenue/invoices/:invoiceId`)
- **Purpose:** Create, calculate GST, issue immutable invoices, issue credit notes, download PDFs, and track source-of-truth balances.
- **Filters:** `status` (`Draft | Issued | Partially Paid | Paid | Overdue | Cancelled | Disputed`), `tax_type`, `brand_id`, `date_range`.
- **Tables:** Invoices Table (`invoice_number`, `brand`, `deal_title`, `issue_date`, `due_date`, `tax_type`, `subtotal_amount`, `total_tax`, `total_amount`, `credit_notes_applied`, `cash_received_total`, `tds_deducted_total`, `balance_due`, `status`, `actions`); Credit Notes Sub-Table on Detail (`credit_note_number`, `issue_date`, `reason`, `total_amount`, `pdf_download`).
- **Forms (Create/Edit Draft Invoice Modal or Page):** `deal_id` (optional prefill), `brand_id`, `agency_id`, `invoice_number` (auto-sequenced editable before issue), `issue_date`, `payment_terms_days` (`15 | 30 | 40 | 45 | 60 | Custom`), calculated `due_date`, `creator_is_gst_registered` toggle, `tax_pricing_mode` (`Exclusive | Inclusive`), `tax_type` (`CGST+SGST | IGST | None`), Line Items Repeater (`description`, `hsn_sac_code`, `quantity`, `unit_price`, `gst_rate`), Live Decimal Summary (`subtotal`, `cgst`, `sgst`, `igst`, `total`), Manual Tax Override Toggle (requires `override_reason` text). Issued invoices lock editing (`balance_due` updates solely from payment ledger & credit notes).
- **Modals:** Issue Credit Note Modal (`invoice_id`, `credit_note_number`, `issue_date`, `reason` required, `line_adjustments[]` / `subtotal_amount`, auto-calculated GST reversal); Cancel/Void Invoice Modal (`cancellation_reason` required — permitted only prior to payment settlement; otherwise requires Credit Note).
- **Actions:** Preview GST Math, Save Draft, Issue Invoice (locks immutability & writes audit event), Issue Credit Note, Download PDF, Record Payment, Cancel/Void Invoice.

#### 4.4.8 Payments
- **Route:** `/app/revenue/payments`
- **Purpose:** Maintain the source-of-truth payment ledger separating cash received from TDS deducted, supporting partial payments and explicit payment reversals/refunds.
- **Filters:** `date_range`, `entry_type` (`Payment | Reversal | Refund`), `method`, `brand_id`, `agency_id`.
- **Tables:** Payments Ledger Table (`payment_date`, `entry_type`, `invoice_number`, `brand`, `agency`, `cash_received`, `tds_deducted`, `total_settled`, `method`, `reference_number`, `recorded_by`, `actions`).
- **Modals:** Record Payment Modal (`invoice_id` required, `cash_received` decimal >= 0, `tds_deducted` decimal >= 0 with `cash_received + tds_deducted > 0` and `<= balance_due`, `payment_date`, `method`, `reference_number`, `notes`); Record Reversal / Refund Modal (`parent_payment_id` required, `entry_type`: `Reversal | Refund`, `cash_reversed`, `tds_reversed`, `reversal_date`, `reversal_reason` required).
- **Actions:** Record Payment, Record Reversal/Refund, View Linked Invoice.

#### 4.4.9 Reminders
- **Route:** `/app/revenue/reminders`
- **Purpose:** Configure payment reminder rules, review generated reminder drafts, and audit sent reminder history.
- **Sections & Components:**
  - *Reminder Rules Config:* `before_due_days[]`, `on_due_enabled`, `overdue_cadence_days[]`, `auto_send_external_emails` toggle (disabled unless verified sender configured + explicit org-owner opt-in).
  - *Pending Reminder Drafts Queue:* `invoice_number`, `brand`, `recipient_email`, `days_overdue`, `subject`, `body_preview`, Actions (`Edit Draft`, `Approve & Send`, `Dismiss`).
  - *Reminder History Table:* `sent_at`, `invoice_number`, `channel` (`In-App | Email Draft | Email Sent`), `recipient_email`, `status`, `idempotency_key`.
- **Modals:** Edit & Confirm Send Email Modal (explicit human confirmation step).

#### 4.4.10 Financial Reports
- **Route:** `/app/revenue/reports`
- **Purpose:** Answer strategic revenue questions (best month, top quarter, brand/agency rankings, payment aging, historical forecast).
- **Filters:** `granularity` (`Monthly | Quarterly | Yearly`), `fiscal_year`, `brand_id`, `agency_id`.
- **Sections & Components:**
  - *Period Comparison Charts (Recharts):* Monthly/Quarterly Revenue Trend (Contracted vs Invoiced vs Collected series), Best/Worst Month Callout Cards.
  - *Brand Performance Table:* `brand`, `deals_count`, `avg_deal_value`, `collected_total`, `outstanding`.
  - *Agency Payment Behavior Table:* `agency`, `invoices_count`, `avg_days_to_pay`, `overdue_count`, `late_payment_pct`.
  - *Payment Aging Table:* Buckets (`Current | 1-15 Days | 16-30 Days | 31-60 Days | 60+ Days`) with invoice counts & sums.
  - *Forecast Breakdown:* Weighted active pipeline + historical baseline + confidence interval & methodology tooltip.
- **Actions:** Export Report CSV (permission-checked + audited).

---

### 4.5 Account Pages (`/app/account/*`)

- **Profile (`/app/account/profile`):** User `full_name`, `email`, timezone, avatar upload (size/type validated).
- **Organization (`/app/account/organization`):** `organization_name`, `slug`, `gstin`, `state_code`, `default_currency`, `invoice_number_prefix`, verified email sender configuration, workspace list & create workspace modal. (`org_owner`/`org_admin`)
- **Team Members (`/app/account/team`):** Members Table (`name`, `email`, `organization_role` [`org_owner | org_admin | finance_manager | member`], `workspace_assignments` [`workspace + creator | manager | viewer`], `status`), Invite Member Modal (`email`, `organization_role`, `workspace_assignments[]`), Change Role / Revoke Membership actions. (`org_owner`/`org_admin`)
- **Connected Platforms (`/app/account/integrations`):** Connected Social Accounts Table (`platform`, `username`, `connection_mode`, `sync_status`, `last_synced_at`), Connect Instagram/YouTube OAuth actions, Disconnect confirmation, Manual Analytics Import trigger.
- **Notifications (`/app/account/notifications`):** Full Notification Feed + Channel Preferences Form (In-app vs Email digest for recommendations, deal deadlines, payment reminders).
- **Subscription (`/app/account/subscription`):** Current Plan Card, Entitlement Usage Meters (`creators`, `ai_tokens_month`, `discovery_watchlists`), Upgrade/Contact Sales trigger (notes Phase 12 live billing status).
- **Security (`/app/account/security`):** Change Password Form, Active Sessions Table (`device`, `ip_masked`, `last_active`, `Revoke` action), Organization Audit Log Table (`timestamp`, `actor`, `action`, `resource`).
- **Preferences (`/app/account/preferences`):** Default Discovery Window (`6h–144h`), Default Language for Script Generation, Notification Digest Cadence.

---

### 4.6 Platform Administration Pages (`/admin/*`)

**Strict Permission Gate:** Accessible ONLY when `user.is_platform_admin === true`. Non-admins receive `404` or `403` and routes are omitted from navigation.

- **Tenant Overview (`/admin/tenants`):** Organizations Table (`name`, `plan`, `active_users`, `creators_count`, `status`, `created_at`), Inspect Quota/Entitlement Modal.
- **User Management (`/admin/users`):** Global User Search Table (`email`, `org_count`, `is_active`, `last_login_at`), Suspend/Reactivate User action (audited).
- **Connector Health (`/admin/connectors`):** Connector Status Grid (`platform`, `enabled`, `last_run_at`, `success_rate_24h`, `quota_used_pct`, `rate_limit_errors`), Pause/Resume Connector Toggle.
- **Background Jobs (`/admin/jobs`):** Celery Queue Depth Table (`queue_name`, `pending_count`, `active_workers`, `dlq_count`), Failed/DLQ Jobs Table (`task_name`, `correlation_id`, `error_summary`, `retries`, `Retry` / `Purge` actions).
- **AI Usage (`/admin/ai-usage`):** Local Ollama Runtime Status & 6-Task Model Routing Table (`task_type`, `provider`, `model_name`, `model_version`, `availability`), Per-Tenant & Per-Agent Usage Table (`organization`, `task_type`, `model`, `model_version`, `prompt_version`, `inference_duration_ms`, `tokens_in`, `tokens_out`, `estimated_cost_usd`, `budget_pct`), Scoring Version Management Table (compare evaluation metrics & activate approved `ScoringVersion`).
- **System Logs (`/admin/logs`):** Structured Log Viewer filtered by `correlation_id`, `severity`, `service`, `time_range` (PII/secrets scrubbed).
- **Operational Metrics (`/admin/metrics`):** System Health Summary (API P95 latency, DB connections, Redis memory, Disk headroom, Backup last-verified timestamp).

---

## 5. Cross-Cutting UI States Summary

| State Category | Required Global Behavior |
|---|---|
| **Loading States** | Structural skeleton placeholders matching target layout geometry; non-blocking inline spinners for mutations; streaming progress indicator for AI script generation. |
| **Empty States** | Clear explanation of why data is empty (e.g., *"Only 6 of 10 recommendations met the Validator >5.0 threshold"* or *"No deals in Production stage"*), paired with the single primary corrective action. |
| **Error States** | Non-destructive inline/banner error messages with `correlation_id` reference for support and a single-click `Retry` action; explicit **AI Unavailable** degraded-mode banner when local Ollama is offline (non-AI workflows remain usable); forms preserve unsaved user input on failure. |
| **Permission States** | Unauthorized sidebar items hidden; direct URL navigation renders an explicit Access Restricted view stating required role (`Finance Manager`, `Organization Admin`, etc.) without leaking entity existence. |
| **Data Provenance Badges** | Every intelligence metric visually distinguishes `Observed` (API), `Manual` (user-entered), `Unavailable` (`N/A`), and `AI-Suggested` (never blended silently). |
