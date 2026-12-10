# ContentOS — External Integrations & Discovery Feasibility Matrix

**Purpose:** Evaluate technical, legal/TOS, rate-limit, and cost feasibility for all requested platforms before committing implementation effort.  
**Policy:** No unauthorized scraping, no CAPTCHA/anti-bot bypass, no password collection, no fabricated engagement metrics.

---

## 1. Summary Matrix

| Source / Platform | Official API Availability | Auth Requirement | Engagement Metrics Available | Cost & Quota Reality | MVP Tier | Fallback Strategy |
|---|---|---|---|---|---|---|
| **YouTube** | Yes — YouTube Data API v3 + YouTube Analytics API | API Key (public search/videos) + OAuth 2.0 (creator channel analytics) | Views, likes, comments (public); watch time, retention, subs gained (OAuth owner) | 10,000 quota units/day free (`search.list` = 100 units, `videos.list` = 1 unit) | **Tier 1 (MVP)** | Batch `videos.list` (50 IDs/call); prefer `playlistItems` / channel uploads over expensive `search.list` |
| **Reddit** | Yes — Official Reddit Data API (OAuth2) | OAuth 2.0 App Credentials | Upvotes, score, upvote ratio, comments, awards/flairs | 100 QPM (free non-commercial/limited); **commercial SaaS access requires verified Reddit commercial API licensing** | **Tier 1 (Gated)** | Cache subreddit feeds; **do not enable for commercial multi-tenant SaaS until Reddit commercial licensing is verified and approved** |
| **Hacker News** | Yes — Official Firebase/Algolia HN API | None (public read-only) | Points (score), comment count, timestamp, author | Generous public limits; free | **Tier 1 (MVP)** | Standard HTTP polling with conditional caching |
| **RSS / Tech News** | Yes — Standard RSS 2.0 / Atom feeds | None (or publisher API keys) | Publication timestamp, title, summary, categories (usually no view/like counts) | Free; zero API cost | **Tier 1 (MVP)** | ETags / `If-Modified-Since` conditional GETs; evidence confidence reflects missing view counts |
| **Product Hunt** | Yes — Official GraphQL API v2 | OAuth 2.0 Developer Token | Votes, comments, topics, makers, launch date | Rate-limited GraphQL complexity budget; free tier available | **Tier 1 (MVP)** | Poll daily/6h intervals; store canonical post IDs |
| **Instagram (Connected Creator)** | Yes — Meta Instagram Graph API | Meta OAuth 2.0 (Business or Creator account linked to FB Page, or Instagram Login API) | Profile metrics, media, captions, reach, impressions, likes, comments, saves (owner only) | Free within Meta app review & rate limits (200 calls/user/hr) | **Tier 1 (MVP - Connected)** | Manual CSV/JSON analytics import when account is Personal or Meta App Review is pending |
| **Instagram (Public Competitors)** | Very Limited — Business Discovery API only | Owner OAuth + target must be Business/Creator account | Public follower count, media count, basic post likes/comments (no reach/saves/velocity without polling) | Shares owner's Graph API quota; prohibited from bulk scraping | **Tier 2 / Constrained** | Explicit user-added competitor handle lookup via Business Discovery API + Manual URL Import |
| **Google Trends** | No official public REST API (Google Trends Alpha API is restricted/limited); unofficial libraries break/rate-limit | Restricted partner access or authorized SERP/Trends data provider | Relative search interest (0–100 index), rising queries | Official access restricted; third-party SERP APIs cost \$25–\$100+/mo | **Tier 2 (Provider/Manual)** | Use approved third-party Trends data provider (e.g., SerpApi/DataForSEO) if budgeted, or RSS Trends feed (`trends.google.com/trending/rss`) with strict rate limits |
| **X (Twitter)** | Yes — X API v2, but severely paywalled | OAuth 2.0 Bearer / User Token | Impressions (owner), likes, reposts, replies, bookmarks | Free tier: write-only / tiny read; Basic tier ~\$200/mo (limited reads); Pro ~\$5,000/mo | **Deferred (Tier 2 / Manual)** | Defer paid automated discovery; preserve Manual URL Import in MVP |
| **TikTok** | Restricted — TikTok Display API & Research API | OAuth 2.0 (Display: own user only); Research API requires academic/non-profit approval | Own videos/views/likes (Display API); public discovery unavailable for commercial SaaS | Research API unavailable for commercial SaaS; regional restrictions (e.g., India ban considerations) | **Deferred (Tier 3 / Manual)** | Defer automated discovery; preserve Manual URL/Metrics Import in MVP |

---

## 2. Critical Integration Findings & Mitigations

### 2.1 YouTube Quota Budget & Optimization (Crucial)
- **Default Daily Quota:** **10,000 units/day** per Google Cloud project.
  - `search.list` = **100 units/call** (100 calls exhausts 100% of the daily quota).
  - `playlistItems.list` = **1 unit/call** (returns up to 50 recent channel uploads).
  - `videos.list` = **1 unit/call** (batches up to 50 video IDs for view/like/comment/duration metadata).
  - `channels.list` = **1 unit/call** (batches up to 50 channel IDs for subscriber baseline context).
- **Budget Allocation Strategy (10,000 units/day envelope):**
  1. **Watchlist Ingestion (`~5,000 units/day`):** Maintain shared niche `channel_watchlist` tables (`playlistItems.list` + batched `videos.list` across 50 IDs/call), yielding thousands of fresh video evaluations per day at ~2–3 units per 50 videos.
  2. **Targeted Discovery (`~3,000 units/day`):** Cap `search.list` strictly to <= 30 high-value shared niche/keyword queries/day, cached across all tenants sharing a niche.
  3. **Creator OAuth Analytics & Reserve (`~2,000 units/day`):** Dedicated headroom for connected creator channel syncs and manual query retries.
  4. Apply for an official YouTube Data API quota audit/extension before commercial multi-tenant scaling.

### 2.2 Reddit Commercial API Licensing Gate
- Reddit's Data API permits limited free/non-commercial usage, while commercial multi-tenant SaaS products require explicit **Reddit commercial API licensing/agreement**.
- **Eligibility Rule:** Reddit ingestion may be prototyped/evaluated strictly within Reddit's permitted developer terms, but **must remain disabled for commercial SaaS tenants until Reddit commercial licensing is verified and approved**.

### 2.3 Instagram / Meta App Review Lead Time
- Meta requires **App Review** for permissions like `instagram_basic`, `instagram_manage_insights`, and `pages_show_list` before non-test users can connect accounts.
- **Mitigation:**
  1. Start Meta App Review preparation during Phase 2/4 using Nightclub's internal test accounts.
  2. Preserve the **Manual Analytics Import** pipeline (CSV/JSON upload or manual post metrics entry) alongside OAuth so creators are never blocked while awaiting App Review or using Personal accounts.

### 2.4 Deferred Paid/Restricted Sources (X, TikTok, Google Trends) & Manual Imports
- Building automated scrapers or headless browser stealth scripts violates Section 10 & 34 constraints and creates severe legal/operational fragility.
- **Policy:**
  1. Launch MVP automated discovery strictly on **YouTube (within 10k quota) + Hacker News + Product Hunt + RSS/Tech News + Connected Instagram** (plus Reddit only once licensing compliance is confirmed).
  2. **Defer X and TikTok automated integrations** due to prohibitive pricing (X Basic/Pro) and commercial API restrictions (TikTok Research API).
  3. **Preserve Manual URL & Analytics Imports** as first-class workflows so creators can manually submit X threads, TikTok links, articles, or CSV/JSON metrics into the Discovery and Analytics pipelines without scraping.

### 2.4 Cross-Platform Metric Normalization
- A Hacker News post has points and comments (no view count). An RSS article has only a timestamp and title. A YouTube video has views, likes, comments, and channel subscriber count.
- **Mitigation:** Never impute missing fields (e.g., never estimate views from RSS). Every `discovered_content` record stores:
  - `observed_metrics`: exact raw metrics returned by the source.
  - `metric_completeness`: fraction/flags indicating which signals are present.
  - `evidence_confidence`: penalized when velocity or engagement signals are absent.
  - `platform_percentile_score`: normalized *within* the same platform and time cohort before cross-platform ranking.
