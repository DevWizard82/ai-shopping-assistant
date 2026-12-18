# Frontend

Status: **Scaffolded**. The Expo app is the stock starter template: it has two
tab screens and theming, but no shopping features, API client or authentication.

- [Stack](#stack)
- [Structure](#structure)
- [Screens and navigation](#screens-and-navigation)
- [Theming](#theming)
- [What is not implemented](#what-is-not-implemented)
- [Running the app](#running-the-app)

---

## Stack

From [`frontend/package.json`](../../frontend/package.json):

| Area | Technology |
| --- | --- |
| Runtime | Expo SDK ~58, React Native 0.88, React 19.3 |
| Routing | `expo-router` (file-based) with native tabs and web tabs |
| UI | React Native primitives, `expo-image`, `expo-symbols`, `expo-glass-effect` |
| Animation | `react-native-reanimated`, `react-native-worklets` |
| Language | TypeScript ~6.0, `strict: true` |
| Platforms | Android, iOS and web (React Native Web) |

The `@/*` path alias maps to `frontend/src/*` and `@/assets/*` to
`frontend/assets/*` (`tsconfig.json`).

## Structure

```text
frontend/
├── app.json                 Expo configuration (scheme "frontend", typed routes)
├── package.json
├── tsconfig.json
├── scripts/reset-project.js  Starter reset helper
├── assets/images/           Icons, splash and starter images
└── src/
    ├── app/                 expo-router file-based routes
    │   ├── _layout.tsx      Theme provider, splash overlay, tab navigator
    │   ├── index.tsx        Home tab
    │   └── explore.tsx      Explore tab
    ├── components/
    │   ├── app-tabs.tsx     Native tab bar (iOS/Android)
    │   ├── app-tabs.web.tsx Custom web tab bar
    │   ├── animated-icon.tsx / .web.tsx / .module.css
    │   ├── external-link.tsx
    │   ├── hint-row.tsx
    │   ├── themed-text.tsx
    │   ├── themed-view.tsx
    │   ├── web-badge.tsx
    │   └── ui/              Reusable starter UI pieces
    ├── constants/theme.ts   Colors, fonts, spacing
    ├── hooks/               Color scheme and theme hooks
    └── global.css           Web font variables
```

## Screens and navigation

- `src/app/_layout.tsx` wraps the app in `ThemeProvider`, shows an animated
  splash overlay, and renders `AppTabs`.
- **Home** (`index.tsx`): the Expo welcome screen with hints for editing
  `src/app/index.tsx`, opening dev tools and resetting the project.
- **Explore** (`explore.tsx`): Expo starter documentation cards and external links.
- Two tab implementations exist: `app-tabs.tsx` uses `expo-router/native-tabs`
  for native platforms, and `app-tabs.web.tsx` uses `expo-router/ui` for the web.
  Expo Router selects the platform-specific file.

## Theming

- `constants/theme.ts` defines light and dark palettes, platform fonts and a
  spacing scale.
- `hooks/use-theme.ts` resolves the active color scheme to a palette.
- `ThemedText` and `ThemedView` apply palette colors by semantic type
  (`text`, `background`, `backgroundElement`, `backgroundSelected`,
  `textSecondary`).
- The app follows the device color scheme automatically.

## What is not implemented

- No API client, fetch calls or backend base URL.
- No authentication, token storage or user screens.
- No products, listings, search, comparison, cart or shopping session UI.
- No state management or data-fetching library.
- No tests or lint configuration beyond `expo lint`.

The backend is fully functional on its own; the app simply does not talk to it
yet. See the [API reference](../api/README.md) for the available endpoints.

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

The backend runs separately (see the [root README](../../README.md)); the app
does not need it today because it makes no requests.
