# Graph Report - ai-shopping-assistant  (2026-12-14)

## Corpus Check
- Corpus is ~14,413 words - fits in a single context window. You may not need a graph.

## Summary
- 752 nodes · 1934 edges · 38 communities (29 shown, 9 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 148 edges (avg confidence: 0.89)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Retailer Domain Layer
- Listing Domain Layer
- Shipping Profile Domain
- Frontend Dependencies
- Expo Screens and Theming
- Search Results API
- User Domain Layer
- Product Domain Layer
- Shopping Sessions
- Agent Runs
- Wishlist
- Price History
- Pydantic Schemas
- App Bootstrap and Errors
- Expo App Configuration
- README Concepts
- Expo App Shell
- Expo Router Navigation
- Project Reset Script
- Animated Icon Web
- pgAdmin Service
- PostgreSQL Service
- Compose Networks and Volumes
- Backend Compose Service
- TypeScript Configuration
- Backend Environment Config
- Frontend npm Scripts
- Postgres Healthcheck
- Postgres Dependencies
- Backend Project Metadata

## God Nodes (most connected - your core abstractions)
1. `NotFoundError` - 50 edges
2. `ORMBaseSchema` - 35 edges
3. `ListingService` - 23 edges
4. `ConflictError` - 21 edges
5. `ShippingProfileService` - 21 edges
6. `ListingRepository` - 20 edges
7. `UserRepository` - 20 edges
8. `ProductRepository` - 19 edges
9. `RetailerService` - 19 edges
10. `UserService` - 19 edges

## Surprising Connections (you probably didn't know these)
- `register_exception_handlers()` --uses--> `ConflictError`  [INFERRED]
  backend/app/api/exception_handlers.py → backend/app/core/exceptions.py
- `register_exception_handlers()` --uses--> `NotFoundError`  [INFERRED]
  backend/app/api/exception_handlers.py → backend/app/core/exceptions.py
- `update_agent_execution()` --uses--> `AgentRunExecutionUpdate`  [INFERRED]
  backend/app/api/routes/agent.py → backend/app/schemas/agent.py
- `record_price()` --uses--> `PriceHistoryCreate`  [INFERRED]
  backend/app/api/routes/price_history.py → backend/app/schemas/price_history.py
- `create_search_result()` --uses--> `SearchResultCreate`  [INFERRED]
  backend/app/api/routes/search_result.py → backend/app/schemas/search_result.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Docker Compose Deployment Stack** — readme_docker_compose, readme_fastapi_backend, readme_postgresql, readme_pgadmin, readme_shopping_network [EXTRACTED 1.00]
- **Layered Backend Request Flow** — readme_fastapi_backend, readme_layered_architecture, readme_rest_api, readme_commerce_data_model, readme_postgresql [EXTRACTED 1.00]
- **Environment Configuration Chain** — readme_pydantic_settings, readme_database_url, readme_postgres_password_urlencoded, readme_docker_compose [EXTRACTED 1.00]

## Communities (38 total, 9 thin omitted)

### Community 0 - "Retailer Domain Layer"
Cohesion: 0.07
Nodes (20): create_retailer(), delete_retailer(), get_retailer(), get_retailer_service(), get_retailers(), update_retailer(), Base, Retailer (+12 more)

### Community 1 - "Listing Domain Layer"
Cohesion: 0.12
Nodes (13): create_listing(), delete_listing(), get_listing(), get_listing_service(), get_listings(), get_product_listings(), search_listings(), update_listing() (+5 more)

### Community 2 - "Shipping Profile Domain"
Cohesion: 0.14
Nodes (13): create_shipping_profile(), delete_shipping_profile(), get_default_shipping_profile(), get_shipping_profiles(), get_shipping_service(), set_default_shipping_profile(), update_shipping_profile(), NotFoundError (+5 more)

### Community 3 - "Frontend Dependencies"
Cohesion: 0.06
Nodes (43): dependencies, expo@~58.1.3, expo-constants@~58.0.16, expo-device@~58.0.5, expo-font@~58.0.12, expo-glass-effect@~58.0.6, expo-linking@~58.0.17, expo-router@~58.1.0 (+35 more)

### Community 4 - "Expo Screens and Theming"
Cohesion: 0.14
Nodes (25): styles, TabTwoScreen(), getDevMenuHint(), HomeScreen(), styles, HintRow(), HintRowProps, styles (+17 more)

### Community 5 - "Search Results API"
Cohesion: 0.10
Nodes (9): create_search_result(), delete_search_result(), get_search_result(), get_search_result_service(), get_session_search_results(), get_db(), SearchResult, SearchResultRepository (+1 more)

### Community 6 - "User Domain Layer"
Cohesion: 0.12
Nodes (11): create_user(), delete_user(), get_user(), get_user_service(), update_user(), ConflictError, User, UserRepository (+3 more)

### Community 7 - "Product Domain Layer"
Cohesion: 0.12
Nodes (11): create_product(), delete_product(), get_product(), get_product_service(), get_products(), update_product(), Product, ProductRepository (+3 more)

### Community 8 - "Shopping Sessions"
Cohesion: 0.12
Nodes (10): create_shopping_session(), delete_shopping_session(), get_shopping_service(), get_shopping_session(), get_shopping_sessions(), update_shopping_session_status(), ShoppingSession, ShoppingSessionRepository (+2 more)

### Community 9 - "Agent Runs"
Cohesion: 0.13
Nodes (10): create_agent_run(), delete_agent_run(), get_agent_run(), get_agent_run_service(), get_session_agent_runs(), update_agent_execution(), AgentRun, AgentRunRepository (+2 more)

### Community 10 - "Wishlist"
Cohesion: 0.13
Nodes (9): add_to_wishlist(), get_wishlist(), get_wishlist_service(), remove_from_wishlist(), WishlistItem, WishlistRepository, WishlistItemCreate, WishlistItemRead (+1 more)

### Community 11 - "Price History"
Cohesion: 0.13
Nodes (8): delete_price_history_record(), get_listing_price_history(), get_price_history_record(), get_price_history_service(), record_price(), PriceHistory, PriceHistoryRepository, PriceHistoryService

### Community 12 - "Pydantic Schemas"
Cohesion: 0.18
Nodes (15): AgentRunExecutionUpdate, AgentRunRead, MessageResponse, ORMBaseSchema, ListingBase, ListingRead, PriceHistoryCreate, PriceHistoryRead (+7 more)

### Community 13 - "App Bootstrap and Errors"
Cohesion: 0.11
Nodes (7): register_exception_handlers(), health_check(), get_settings(), Settings, BusinessRuleError, ForbiddenError, UnauthorizedError

### Community 14 - "Expo App Configuration"
Cohesion: 0.08
Nodes (24): backgroundColor, backgroundImage, foregroundImage, monochromeImage, adaptiveIcon, predictiveBackGestureEnabled, reactCompiler, typedRoutes (+16 more)

### Community 15 - "README Concepts"
Cohesion: 0.12
Nodes (20): Agent Run Records, AI Agent Layer (Scaffolded), AI Shopping Assistant, Authentication Not Implemented, Commerce Data Model, DATABASE_URL, Docker Compose Stack, Expo (React Native) Frontend (+12 more)

### Community 16 - "Expo App Shell"
Cohesion: 0.14
Nodes (13): expo-splash-screen@~58.0.15, react-native-worklets@0.13.0, TabLayout(), AnimatedIcon(), AnimatedSplashOverlay(), glowKeyframe, keyframe, logoKeyframe (+5 more)

### Community 17 - "Expo Router Navigation"
Cohesion: 0.18
Nodes (13): expo-symbols@~58.0.5, AppTabs(), CustomTabList(), styles, TabButton(), TabButtonProps, ExternalLink(), Props (+5 more)

### Community 18 - "Project Reset Script"
Cohesion: 0.15
Nodes (8): exampleAssets, exampleDirPath, fs, oldDirs, path, readline, rl, root

### Community 19 - "Animated Icon Web"
Cohesion: 0.18
Nodes (8): expo-image@~58.0.19, react-native-reanimated@4.7.1, glowKeyframe, keyframe, logoKeyframe, styles, expo-image, react-native-reanimated

### Community 20 - "pgAdmin Service"
Cohesion: 0.20
Nodes (10): PGADMIN_DEFAULT_EMAIL, PGADMIN_DEFAULT_PASSWORD, environment, image, networks, ports, profiles, restart (+2 more)

### Community 21 - "PostgreSQL Service"
Cohesion: 0.20
Nodes (10): POSTGRES_DB, POSTGRES_PASSWORD, POSTGRES_USER, environment, image, networks, ports, restart (+2 more)

### Community 22 - "Compose Networks and Volumes"
Cohesion: 0.22
Nodes (8): name, networks, shopping-network, services, driver, volumes, pgadmin_data, postgres_data

### Community 23 - "Backend Compose Service"
Cohesion: 0.22
Nodes (9): build, command, init, networks, ports, restart, context, dockerfile (+1 more)

### Community 24 - "TypeScript Configuration"
Cohesion: 0.25
Nodes (7): compilerOptions, paths, strict, extends, include, @/assets/*, expo/tsconfig.base

### Community 25 - "Backend Environment Config"
Cohesion: 0.29
Nodes (7): environment, API_V1_PREFIX, APP_NAME, APP_VERSION, DATABASE_URL, ENVIRONMENT, OPENAI_API_KEY

### Community 26 - "Frontend npm Scripts"
Cohesion: 0.29
Nodes (7): scripts, android, ios, lint, reset-project, start, web

### Community 27 - "Postgres Healthcheck"
Cohesion: 0.33
Nodes (6): interval, retries, start_period, test, timeout, healthcheck

### Community 28 - "Postgres Dependencies"
Cohesion: 0.50
Nodes (4): depends_on, postgres, depends_on, condition

## Knowledge Gaps
- **10 isolated node(s):** `backend`, `expo/tsconfig.base`, `Expo (React Native) Frontend`, `LangGraph and OpenAI SDK Dependencies`, `Health Check Endpoint` (+5 more)
  These have ≤1 connection - possible missing edges. (Counts symbols only; 216 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **9 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `NotFoundError` connect `Shipping Profile Domain` to `Retailer Domain Layer`, `Listing Domain Layer`, `Search Results API`, `User Domain Layer`, `Product Domain Layer`, `Shopping Sessions`, `Agent Runs`, `Wishlist`, `Price History`, `App Bootstrap and Errors`?**
  _High betweenness centrality (0.079) - this node is a cross-community bridge._
- **Are the 11 inferred relationships involving `NotFoundError` (e.g. with `register_exception_handlers()` and `AgentRunService`) actually correct?**
  _`NotFoundError` has 11 INFERRED edges - model-reasoned connections that need verification._
- **What connects `backend`, `expo/tsconfig.base`, `Expo (React Native) Frontend` to the rest of the system?**
  _10 weakly-connected nodes found - possible missing edges._
- **Should `Retailer Domain Layer` be split into smaller, more focused modules?**
  _Cohesion score 0.074034902168165 - nodes in this community are weakly interconnected._
- **Why does `ORMBaseSchema` connect `Pydantic Schemas` to `Retailer Domain Layer`, `Listing Domain Layer`, `Shipping Profile Domain`, `User Domain Layer`, `Product Domain Layer`, `Shopping Sessions`, `Agent Runs`, `Wishlist`?**
  _High betweenness centrality (0.024) - this node is a cross-community bridge._
- **Are the 4 inferred relationships involving `ListingService` (e.g. with `ConflictError` and `NotFoundError`) actually correct?**
  _`ListingService` has 4 INFERRED edges - model-reasoned connections that need verification._
- **Should `Listing Domain Layer` be split into smaller, more focused modules?**
  _Cohesion score 0.1191919191919192 - nodes in this community are weakly interconnected._