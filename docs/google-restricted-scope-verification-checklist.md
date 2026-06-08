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

- [x] **1.1** App name set to `Health Dashboard`
- [x] **1.2** App logo uploaded (JPEG/PNG/BMP, max 1 MB, square recommended)
- [x] **1.3** Support email configured (a working email shown to users on consent screen)
- [x] **1.4** Homepage URL set to `https://findethics-health-dashboard.hf.space`
- [x] **1.5** Privacy policy URL set — `https://findethics-health-dashboard.hf.space/privacy`
- [ ] **1.6** Terms of service URL set (optional but recommended)
- [x] **1.7** Authorized domain `hf.space` added and verified
- [x] **1.8** All 4 fitness scopes + `openid`/`email`/`profile` listed under "Scopes"
- [x] **1.9** Scope justification text written for each sensitive scope (see Section 3)

---

## Section 2: Privacy Policy Page (must be live before submission)

The app currently has only an inline notice on the connect page. A standalone, publicly accessible privacy policy page is required.

- [x] **2.1** Create `/privacy` route in the React app — `frontend/src/pages/PrivacyPage.tsx`, route in App.tsx
- [x] **2.2** Privacy policy must cover:
  - [x] What data is collected (steps, heart rate, sleep, weight, workout sessions)
  - [x] How data is used (personal analytics dashboard only, no third-party sharing)
  - [x] How data is stored (encrypted in Supabase Postgres, server-side only, never sent to browser)
  - [x] Data retention policy (data persists until user deletes account via Settings)
  - [x] How users can delete their data (Settings → Delete My Data flow exists in app)
  - [x] Contact/support information
- [x] **2.3** Privacy policy URL is publicly reachable without login
- [x] **2.4** Add privacy policy link to the Connect page footer and Settings page
- [x] **2.5** Update Google Cloud Console with the live privacy policy URL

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

- [x] **4.1** OAuth tokens never sent to browser — all response models (`AuthStatusResponse` etc.) contain no token fields; tokens only stored encrypted in DB
- [x] **4.2** Tokens encrypted at rest — Fernet encryption (`app/services/encryption.py`); key loaded from `APP_ENCRYPTION_KEY` env var / HF Space secret
- [x] **4.3** HTTPS enforced end-to-end — HF Space terminates TLS; localhost dev uses HTTP (expected); no HTTP fallback in production path
- [x] **4.4** Session cookies are `httponly` and `secure` — fixed: both `oauth_state` and `health_session` now use `secure=settings.secure_cookies` (True in prod via HF Space secrets, False in local dev via `SECURE_COOKIES=false`)
- [x] **4.5** Token revocation endpoint wired — `disconnect()` calls `https://oauth2.googleapis.com/revoke` + sets `oauth_connections.status = 'revoked'` (`app/api/routers/auth.py`)
- [x] **4.6** User data deletion flow functional — `DELETE /api/auth/data` purges all health data tables; `DELETE /api/auth/account` cascades and deletes user + oauth_connections
- [x] **4.7** RLS policies active on all tables — migration `011b_rls_users_app_sessions.sql` applied: all 9 tables now have RLS enabled + `users_own_data` policy

---

## Section 5: Submission

- [x] **5.1** Switch OAuth consent screen from **Testing** → **In production** in Google Cloud Console — done 2026-06-07
- [x] **5.1a** App name updated to `Health Dashboard` in Google Cloud Console
- [ ] **5.1b** Authorised domain → `hf.space` (deferred — not needed for personal use)
- [ ] **5.2** Submit for verification — **deferred: personal use only; production mode active, unverified warning acceptable for single-user app**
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
| 1 — OAuth Consent Screen | 9 items | 8/9 complete (ToS URL optional/skipped) |
| 2 — Privacy Policy Page | 5 items | Complete |
| 3 — Scope Justification | 6 items | Drafted above; needs formal submission |
| 4 — Security Practices | 7 items | Complete (2 fixes applied: cookie secure flag, RLS on users+app_sessions) |
| 5 — Submission | 5 items | Ready — all prerequisites met |
| 6 — Personal app note | — | Decision: proceed with full verification |
