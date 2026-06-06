# Google Restricted Scope Verification — Prep Checklist

**App:** Health Dashboard  
**Live URL:** https://findethics-health-dashboard.hf.space  
**Current OAuth mode:** Testing (limited to explicitly added test users)

---

## Background

All four Google Fitness API scopes used by this app are classified as **sensitive/restricted** by Google. Apps using restricted scopes must complete Google's OAuth app verification before arbitrary users can connect. Until verified, the app is limited to test users explicitly added in Google Cloud Console, and refresh tokens expire after 7 days.

> **Note:** The Google Fit REST API is deprecated and closed to new developers as of May 1, 2024. This checklist covers the verification process for maintaining access with existing credentials. Consider a future migration to Health Connect.

---

## Scopes Requiring Verification

| Scope | Classification | Purpose |
|-------|---------------|---------|
| `fitness.activity.read` | Sensitive | Steps count + workout sessions |
| `fitness.sleep.read` | Sensitive | Sleep session duration and timing |
| `fitness.heart_rate.read` | Sensitive | Resting HR, HR range, intraday samples |
| `fitness.body.read` | Sensitive | Body weight measurements |
| `openid`, `email`, `profile` | Non-sensitive | User identity / session linkage |

---

## Section 1: Google Cloud Console — OAuth Consent Screen

- [ ] **1.1** App name set to `Health Dashboard`
- [ ] **1.2** App logo uploaded (JPEG/PNG/BMP, max 1 MB, square recommended)
- [ ] **1.3** Support email configured (a working email shown to users on consent screen)
- [ ] **1.4** Homepage URL set to `https://findethics-health-dashboard.hf.space`
- [ ] **1.5** Privacy policy URL set (see Section 2 — must be live before submitting)
- [ ] **1.6** Terms of service URL set (optional but recommended)
- [ ] **1.7** Authorized domain `hf.space` added and verified
- [ ] **1.8** All 4 fitness scopes + `openid`/`email`/`profile` listed under "Scopes"
- [ ] **1.9** Scope justification text written for each sensitive scope (see Section 3)

---

## Section 2: Privacy Policy Page (must be live before submission)

The app currently has only an inline notice on the connect page. A standalone, publicly accessible privacy policy page is required.

- [ ] **2.1** Create `/privacy` route in the React app (or host at a stable public URL)
- [ ] **2.2** Privacy policy must cover:
  - [ ] What data is collected (steps, heart rate, sleep, weight, workout sessions)
  - [ ] How data is used (personal analytics dashboard only, no third-party sharing)
  - [ ] How data is stored (encrypted in Supabase Postgres, server-side only, never sent to browser)
  - [ ] Data retention policy (data persists until user deletes account via Settings)
  - [ ] How users can delete their data (Settings → Delete My Data flow exists in app)
  - [ ] Contact/support information
- [ ] **2.3** Privacy policy URL is publicly reachable without login
- [ ] **2.4** Add privacy policy link to the Connect page footer and Settings page
- [ ] **2.5** Update Google Cloud Console with the live privacy policy URL

---

## Section 3: Scope Justification Document

Prepare written justification for each sensitive scope. Google will ask why each scope is needed.

- [ ] **3.1** `fitness.activity.read`  
  _Justification:_ Required to retrieve daily step counts and workout sessions. Steps data populates the Steps page (daily bar chart, 7-day/30-day averages, intraday drill-down). Workout sessions populate the Workouts page (weekly load chart, type distribution, session list).

- [ ] **3.2** `fitness.sleep.read`  
  _Justification:_ Required to retrieve sleep sessions (start time, end time, duration). Sleep data populates the Sleep page (duration trend, bedtime scatter, weekday comparisons). No sleep stage breakdown is requested.

- [ ] **3.3** `fitness.heart_rate.read`  
  _Justification:_ Required to retrieve resting heart rate and intraday heart rate samples. Heart data populates the Heart Rate page (resting HR trend, HR range band, intraday drill-down) and is used in the AI assistant context for health summaries.

- [ ] **3.4** `fitness.body.read`  
  _Justification:_ Required to retrieve body weight measurements. Weight data populates the Weight page (raw scatter plot, 7-day moving average, rate-of-change chart).

- [ ] **3.5** Confirm in justification: **no write-back** to Google Fitness API (all scopes are read-only)
- [ ] **3.6** Confirm in justification: data is used solely for the authenticated user's own personal dashboard — not aggregated, not shared, not sold

---

## Section 4: Security Practices — Verify and Document

These are already implemented; verify each is in place before submission.

- [ ] **4.1** OAuth tokens never sent to browser — confirm by inspecting network tab: no token in API response bodies
- [ ] **4.2** Tokens encrypted at rest — Fernet encryption (`app/services/encryption.py`); encryption key stored in HF Space secrets, not in code
- [ ] **4.3** HTTPS enforced end-to-end — HF Space provides HTTPS; confirm no HTTP redirect fallback
- [ ] **4.4** Session cookies are `httponly` and `secure` — check cookie flags in auth router (`app/api/routers/auth.py`)
- [ ] **4.5** Token revocation endpoint wired — disconnect flow calls `https://oauth2.googleapis.com/revoke` and sets `oauth_connections.status = 'revoked'`
- [ ] **4.6** User data deletion flow functional — Settings → Delete My Data purges `users`, `oauth_connections`, `daily_metrics`, `raw_health_events`, `sync_runs`, `samples` rows for the authenticated user
- [ ] **4.7** RLS policies active on all tables — verify in Supabase dashboard (migration `010_enable_rls.sql` applied)

---

## Section 5: Submission

- [ ] **5.1** Switch OAuth consent screen from **Testing** → **In production** in Google Cloud Console  
  _(Only after Sections 1–4 are complete)_
- [ ] **5.2** Submit for verification via the "Submit for verification" button on the OAuth consent screen page
- [ ] **5.3** In the verification submission form, provide:
  - [ ] Description of how each sensitive scope is used (use Section 3 text)
  - [ ] Demo video or screenshots showing the OAuth flow and how fitness data is displayed
  - [ ] Link to live app: `https://findethics-health-dashboard.hf.space`
  - [ ] Link to privacy policy
- [ ] **5.4** Respond promptly to any follow-up from Google's verification team (typically 24–72 hours, can take up to 4–6 weeks for sensitive scopes)
- [ ] **5.5** After approval: verify refresh tokens no longer expire at 7 days

---

## Section 6: Single-User Personal App Note

Because this app is personal-use (single Google account), **full public verification may not be strictly required**. Options:

| Option | Requirement | Tradeoff |
|--------|------------|----------|
| Stay in Testing mode | Add yourself as test user | Refresh tokens expire every 7 days — must re-auth weekly |
| Internal app (Workspace domain) | Requires Google Workspace org | Not applicable for personal HF Space |
| Complete public verification | Full checklist above | One-time process; permanent refresh tokens; app can scale |

**Recommendation:** Complete verification (Sections 1–5) to eliminate the 7-day refresh token expiry. Even for personal use, the unverified warning and token expiry are operational friction.

---

## Status Summary

| Section | Items | Status |
|---------|-------|--------|
| 1 — OAuth Consent Screen | 9 items | Partially complete (name/URL done; logo/support email/privacy URL missing) |
| 2 — Privacy Policy Page | 5 items | Not started |
| 3 — Scope Justification | 6 items | Drafted above; needs formal submission |
| 4 — Security Practices | 7 items | Implemented; needs final verification pass |
| 5 — Submission | 5 items | Blocked on Sections 1–4 |
| 6 — Personal app note | — | Decision: proceed with full verification |
