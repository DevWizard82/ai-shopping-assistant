# Frontend

Status: **Implemented MVP**. The Expo app has five primary destinations (Home,
Explore, Ask AI, My List, Profile) plus onboarding and authentication screens,
JWT authentication and a typed API client for the existing catalogue and user
APIs, including the email-OTP password recovery flow and Google Sign-In. The Explore/catalogue experience consumes the normalized catalogue read
endpoints, the product matching endpoint, the retailer search/ingestion workflow
and the landed-cost estimate/insight APIs. No
production retailer adapter is registered, so real retailer searches currently
report an unavailable adapter. The production customs registry and FX provider
are also empty, so landed-cost estimates are partial or unavailable rather than
complete.

- [Stack](#stack)
- [Structure](#structure)
- [Screens](#screens)
- [Design system](#design-system)
- [Navigation and state](#navigation-and-state)
- [API integration](#api-integration)
- [What is not implemented](#what-is-not-implemented)
- [Running the app](#running-the-app)

---

## Stack

| Area | Technology |
| --- | --- |
| Runtime | Expo SDK ~58, React Native 0.88, React 19.3 |
| Routing | `expo-router` (file-based, typed routes) with native tabs and a web tab/sidebar variant |
| UI | React Native primitives, `lucide-react-native`, `react-native-svg`, `expo-image`, `expo-symbols` |
| Animation | `react-native-reanimated`, `react-native-worklets` |
| Language | TypeScript ~6.0, `strict: true` |
| Platforms | Android, iOS and web (React Native Web) |

`@/*` maps to `frontend/src/*`; `@/assets/*` maps to `frontend/assets/*`.

## Structure

```text
frontend/
├── app.json                 Expo configuration (typed routes, react compiler)
├── .env.example             EXPO_PUBLIC_* template (API URL + Google client IDs)
├── package.json
├── tsconfig.json
├── assets/images/           Icons, splash and starter images
└── src/
    ├── api/
    │   ├── client.ts        fetch wrapper, base URL, bearer token, ApiError
    │   ├── endpoints.ts     typed resource groups
    │   ├── types.ts         request/response interfaces
    │   └── index.ts
    ├── app/
    │   ├── _layout.tsx      SafeArea + theme + AppProvider + navigation
    │   ├── index.tsx        Home
    │   ├── catalog.tsx      Explore/catalogue
    │   ├── sessions.tsx     Ask AI
    │   ├── wishlist.tsx     My List
    │   ├── account.tsx      Profile and API connection
    │   ├── sign-in.tsx      Sign in
    │   ├── sign-up.tsx      Registration
    │   ├── login.tsx        Alternate login route
    │   ├── welcome-carousel.tsx
    │   ├── forgot-password.tsx
    │   ├── reset-password.tsx
    │   └── search.tsx       Search and filters
    ├── components/          UI kit, navigation, themed primitives, auth/search
    │                        patterns, price history, normalized product,
    │                        matching, retailer ingestion and landed-cost
    │                        form/result/history/insight panels
    ├── constants/theme.ts   colors, fonts, radii, spacing
    ├── context/AppContext.tsx
    ├── hooks/               color scheme, theme, responsive, Google sign-in hook
    ├── lib/                 storage, JWT decoding, formatting, Google auth
    │                        helpers/tests, normalized attribute, matching
    │                        result, retailer integration and landed-cost formatting
    └── global.css
```

## Screens

| Destination | File | Functionality |
| --- | --- | --- |
| Home | `src/app/index.tsx` | Hero/search, featured deals, brand browsing, wishlist toggles, shopping-session entry points and demo-market seeding |
| Explore Deals | `src/app/catalog.tsx` | Product, retailer, listing and price-history management; Deals, Offers and My Estimates segments; normalized attributes, offers, matching, retailer search/ingestion, landed-cost forms/history and the owner-only landed-cost insight panel |
| Ask AI | `src/app/sessions.tsx` | Authenticated read-only catalogue assistant backed exclusively by real backend execution (`POST /agent-runs/`, `POST /agent-runs/{run_id}/execute`, `GET /agent-runs/session/{session_id}`, `GET /agent-runs/{run_id}/steps`, via pure helpers in `src/lib/agent-execution.ts`). Renders persisted answers, statuses, `agent_run_steps`, tool evidence, resolved `product_ids` (and their stored offers), evidence-backed HTTP(S) sources, limitations, and explicit failure/empty/auth-required states. Does not perform client-side keyword search, listing fallbacks, fabricated traces, or client-generated `search_results` writes. External live retailer search is not yet implemented. |
| My List | `src/app/wishlist.tsx` | Saved products, add/remove |
| Profile | `src/app/account.tsx` | Sign in/register, profile update, shipping-profile CRUD/default, biometric opt-in, API base URL and health check |
| Notifications | `src/app/notifications.tsx` | Owner-scoped deal inbox; alerts stay unread until the user chooses “Mark all read” |

Additional routes: `welcome-carousel`, `sign-in`, `sign-up`, `login`,
`forgot-password`, `reset-password` and `search`.

`sign-in` and `sign-up` render a **Continue with Google** action alongside
email/password. It is configured from the platform `EXPO_PUBLIC_GOOGLE_*`
client ID, opens Google via Expo AuthSession, and exchanges the Google ID token
plus nonce for the normal application JWT at `POST /auth/google`. Cancellation,
missing configuration, backend rejection, network and storage errors appear in
the existing inline notice area. Apple/Passkey actions remain unimplemented and
display a notice instead of opening a provider.

`forgot-password` implements the email → 6-digit OTP → new password → success
flow against the real API and offers a "Continue to sign in" action.
`reset-password` is retained for the legacy link-based reset flow. Neither route
receives or displays the OTP from the API; the code only arrives by email.

Native biometric unlock is opt-in. The preference is stored with
`expo-secure-store`; when enabled, a valid saved session is not restored until
biometric authentication succeeds. Devices without biometric hardware or
enrollment remain signed out and can use the regular password form. Cancelling
or failing biometric authentication does not restore the saved session. Web
does not enable biometric unlock.

The notifications inbox combines persisted owner-scoped deal alerts with
explicitly labeled local demo alerts when demo products are present. Loading
the inbox does not mark either kind as read; only the explicit “Mark all read”
action changes their read state.

The app renders normalized attributes and offers, runs product matching between two persisted products, exposes retailer search plus curator-only ingestion, and creates/opens landed-cost estimates. Without a registered retailer adapter, search and ingestion report the backend's unavailable-adapter error instead of returning simulated results. Landed-cost results are shown as complete, partial or unavailable exactly as the backend reports them.

## Design system

`src/constants/theme.ts` defines light/dark palettes, platform fonts, radii and
spacing. `src/components/ui/basic.tsx` provides the reusable primitives
(`ScreenShell`, `Card`, `Button`, `Field`, `Badge`, `SegmentedControl`,
`Banner`, `EmptyState`, `LoadingState`, `PriceText`, `MonoText`, `Divider`);
`ui/price-history.tsx` adds the price chart. Screens use these rather than
one-off styling. Accessibility metadata is currently sparse (few labels/roles),
which is a known weakness.

## Navigation and state

- Expo Router file-based routes: five primary destinations plus onboarding and
  auth screens; `app-tabs.tsx` for native and `app-tabs.web.tsx` for web
  (responsive sidebar on desktop).
- One React context (`AppContext`) holds API base URL, token, user, bootstrap
  and health state. Screens use local state and manual async loading; there is
  no React Query/Redux.
- Consequences: simple and dependency-light, but no shared cache, retry or
  request deduplication.

## API integration

- `src/api/client.ts` defaults to `http://localhost:8000/api/v1`, overridable by
  `EXPO_PUBLIC_API_URL` or the Account screen.
- A bearer token is attached when present; FastAPI `detail` errors become
  `ApiError`; a 401 invokes the logout handler.
- Authentication storage is platform-specific: native platforms use
  `expo-secure-store`; web keeps the token in memory only. Web tokens are
  **not** written to `localStorage`, `sessionStorage` or IndexedDB, so a full
  browser reload requires signing in again.
- On native, biometric opt-in is also persisted in `expo-secure-store`. A saved
  session with that preference enabled stays locked until biometric
  authentication succeeds; unavailable or unenrolled biometrics leave the
  password sign-in form available instead of restoring the token.
- The API origin must be explicitly trusted. A persisted API URL is not
  trusted automatically, and the token is bound to the origin it
  authenticated against. Changing the origin clears authentication before
  any request goes to the new origin.
- Secure native storage does not remove browser XSS exposure: malicious
  JavaScript in an active web page can still read an in-memory token. A
  future HttpOnly-cookie/BFF design would be needed for stronger isolation.
- `endpoints.ts` covers health, auth (including Google Sign-In, legacy reset
  link and OTP password recovery), users, products (including
  `GET /products/{id}/normalized` and `GET /products/{id}/offers`), product
  matching (`POST /matching/product`), retailers, listings, price history,
  shopping sessions, search results, wishlist, shipping profiles and agent runs.
- Google Sign-In reads the platform client ID from `EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID`,
  `EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID` or `EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID`
  (template in `frontend/.env.example`; see the root README's
  [Google Sign-In setup](../../README.md#google-sign-in-setup)). Client IDs are
  public identifiers, not secrets; no client secret is stored in the app. The
  hook `useIdTokenAuthRequest` runs the Google flow with a random nonce from
  `expo-crypto` (rotated after each sign-in attempt settles), and
  `completeGoogleLogin` sends only `{id_token, nonce}` to
  `POST /auth/google`. On web the popup's root layout calls
  `WebBrowser.maybeCompleteAuthSession()` (via `completeWebAuthSession`) before
  any route redirect, so Expo validates the same-origin callback, delivers it to
  the opener and closes the popup; the main window performs the token exchange
  and owns the auth state. The returned application JWT goes through the existing
  `authStorage`/`AppContext`/origin-binding path; the raw Google token is not
  persisted or logged. Missing client ID, user cancellation, provider rejection,
  blocked popups, backend errors and network failures surface as inline notices.
- Password recovery calls `POST /auth/password-reset/request`,
  `POST /auth/password-reset/verify` and `POST /auth/password-reset/complete`.
  The flow shows the server's expiry, counts down from `resend_after_seconds`,
  keeps the reset token only in component state, and surfaces API/network
  errors inline. Request responses are intentionally generic, so a suppressed
  email (unknown account, cooldown, rate limit or SMTP failure) looks the same
  as a successful send; the user can retry after the cooldown.
- Product matching is available to any signed-in active user, matching the
  backend authorization. It is read-only: the UI never merges or edits products.
- Retailer search (`POST /retailers/{id}/search`) is available to any signed-in
  active user. Ingestion (`POST /retailers/{id}/ingest`) is rendered only for
  curators/admins, matching the backend `CuratorUser` dependency. The frontend
  never scrapes retailer sites or bypasses the ingestion service.
- Price history stays currency-isolated: each observation keeps its own currency,
  the UI groups by currency, and amounts are compared with exact integer decimal
  arithmetic rather than JavaScript floats. The listing history endpoint supports
  bounded pagination and `from`/`to` observation-time filters.
- The retailer read API does not expose `adapter_slug`, so adapter availability
  is only known from the search/ingestion response. The UI shows the backend's
  422 unavailable-adapter error rather than guessing a retailer's status.
- Landed-cost methods call `POST /landed-cost/estimates`,
  `GET /landed-cost/estimates/{id}`, `GET /landed-cost/estimates?skip=&limit=`
  and `POST /landed-cost/insights`.
  All require a bearer token and history is owner-scoped. Monetary values stay
  decimal strings end to end; the UI formats them without parsing to `Number`.
- Landed-cost forms send only factual amounts, currencies, import regime and
  optional HS/origin values. FX rates, customs outcomes, rule versions and
  totals are never sent by the client.
- With the empty customs registry and FX provider, duty/VAT are `unknown` and
  results are `partial` or `unavailable`. A partial total is labelled as such
  and is never presented as a final purchase price.
- Curator/admin roles are still required for catalogue mutations.

## What is not implemented

- Real retailer search results until a production adapter is registered in the backend registry.
- A dedicated review screen for ingestion outcomes; results are shown inline in the Catalogue retailer card.
- Price statistics, trend classification and deal evaluation (A4.3+); the current panel shows history only.
- A complete Moroccan landed-cost total until verified customs rules and FX rates exist; the UI reports the backend's partial/unavailable result instead of inventing one.
- Automated UI/component tests. `node:test` covers storage, origin handling,
  biometric-session decisions, normalized attribute formatting, matching
  result formatting, retailer integration formatting, landed-cost formatting,
  mocked Google auth helpers (`src/lib/google-auth.test.ts`) and the Expo
  WebBrowser popup callback protocol (`src/lib/google-auth-web.test.ts`,
  exercising the real `expo-web-browser` web implementation in a DOM harness)
  only; it does not render screens or exchange real Google tokens.
- Native Google Sign-In setup is manual: `app.json` has no `ios.bundleIdentifier` or `android.package` yet, so iOS/Android OAuth clients and a dev/production build must be configured before live native login can work.
- Account linking for an existing password email is intentionally not implemented (the backend returns `409`); no in-session link flow exists.
- A web token strategy that resists XSS (for example HttpOnly cookies/BFF).
- Session revocation after a password reset: existing access tokens remain valid until expiry because the backend has no revocation/refresh layer.

## Running the app

From `frontend/`:

```bash
npm install
npm start        # Expo dev server
npm run web      # web
npm run android  # Android
npm run ios      # iOS
npm run lint     # expo lint
node --test src/lib/*.test.ts   # unit tests (Node type stripping)
```

The backend runs separately (see the [root README](../../README.md)). Copy
`frontend/.env.example` to `frontend/.env` and set the platform Google client
IDs to enable Google Sign-In; restart with `npx expo start -c` after changing
`EXPO_PUBLIC_*` values (Expo inlines them at build time). For Expo Web the
backend must allow the web origin through CORS; for a physical device set the
API URL to the computer's LAN address.
