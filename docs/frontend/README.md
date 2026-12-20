# Frontend

Status: **Implemented MVP**. The Expo app has five tabs, JWT authentication and a
typed API client for the existing catalogue and user APIs. It does not yet use
the normalization, matching or retailer-ingestion endpoints.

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
    │   ├── _layout.tsx      SafeArea + theme + AppProvider + tabs
    │   ├── index.tsx        Discover
    │   ├── catalog.tsx      Catalogue
    │   ├── sessions.tsx     Sessions
    │   ├── wishlist.tsx     Wishlist
    │   └── account.tsx      Account and API connection
    ├── components/          UI kit, tabs, themed primitives, price history
    ├── constants/theme.ts   colors, fonts, radii, spacing
    ├── context/AppContext.tsx
    ├── hooks/               color scheme, theme, responsive
    ├── lib/                 storage, JWT decoding, formatting
    └── global.css
```

## Screens

| Tab | File | Functionality |
| --- | --- | --- |
| Discover | `src/app/index.tsx` | Product/offer browsing, text search, wishlist toggles, shopping-session creation, demo-market seeding |
| Catalogue | `src/app/catalog.tsx` | Product, retailer, listing and price-history management, wishlist, filtered lists |
| Sessions | `src/app/sessions.tsx` | Shopping-session CRUD/status, search-result and agent-run detail and creation |
| Wishlist | `src/app/wishlist.tsx` | Saved products, add/remove |
| Account | `src/app/account.tsx` | Login/register, profile update, shipping-profile CRUD/default, API base URL and health check |

The app does **not** render normalized attributes, matching results or retailer search/ingestion yet.

## Design system

`src/constants/theme.ts` defines light/dark palettes, platform fonts, radii and
spacing. `src/components/ui/basic.tsx` provides the reusable primitives
(`ScreenShell`, `Card`, `Button`, `Field`, `Badge`, `SegmentedControl`,
`Banner`, `EmptyState`, `LoadingState`, `PriceText`, `MonoText`, `Divider`);
`ui/price-history.tsx` adds the price chart. Screens use these rather than
one-off styling. Accessibility metadata is currently sparse (few labels/roles),
which is a known weakness.

## Navigation and state

- Expo Router file-based tabs; `app-tabs.tsx` for native and
  `app-tabs.web.tsx` for web (responsive sidebar on desktop).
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
- The API origin must be explicitly trusted. A persisted API URL is not
  trusted automatically, and the token is bound to the origin it
  authenticated against. Changing the origin clears authentication before
  any request goes to the new origin.
- Secure native storage does not remove browser XSS exposure: malicious
  JavaScript in an active web page can still read an in-memory token. A
  future HttpOnly-cookie/BFF design would be needed for stronger isolation.
- `endpoints.ts` covers health, auth, users, products, retailers, listings,
  price history, shopping sessions, search results, wishlist, shipping profiles
  and agent runs.

## What is not implemented

- Normalized catalogue read UI (`/products/{id}/normalized`, `/offers`).
- Matching UI (`/matching/product`).
- Retailer search/ingestion UI (`/retailers/{id}/search`, `/ingest`).
- Role-aware UI (the backend now returns `role`, but no curation screen uses it beyond catalogue guards).
- Automated frontend tests.
- A web token strategy that resists XSS (for example HttpOnly cookies/BFF).

## Running the app

From `frontend/`:

```bash
npm install
npm start        # Expo dev server
npm run web      # web
npm run android  # Android
npm run ios      # iOS
npm run lint     # expo lint
```

The backend runs separately (see the [root README](../../README.md)). For Expo
Web the backend must allow the web origin through CORS; for a physical device
set the API URL to the computer's LAN address.
