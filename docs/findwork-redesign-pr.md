# Find Work redesign (creator side)

The page reads the API shape directly (`features/findwork/useFindWork.js`), not the workspace store. The old page went
through `features/workspace/adapters.js:47`, which kept only `genres[0]`, joined deliverables into a string and renamed
`budget_amount`, `venue_name`, `starts_at`, `is_paid` and `requires_approval`.

## API
- `GET /creators/{id}/opportunities` with no parameters returns the old `{briefs, events}` shape. With parameters it runs
  `findwork_search.py`. That module uses the `discover_search.py` patterns: a filter registry with TRUE/FALSE/NULL
  results, Strict or Flexible, Preferred (rank only), AND/OR groups (depth 4, 25 conditions), `parse_query`, `blocker`,
  `no_data`, per-value option counts, and per item `match`, `fit`, `eligibility`, `my_status` and `pay_per_creator`.
- `findwork_routes.py` adds options, brief and event detail, brand files, saved searches (CRUD, duplicate, alerts,
  alerts/seen), the last 20 recent searches and pitch templates. `creator_findwork.py` adds saved events, hidden
  brands, "not interested", the waitlist and waitlist promotion on leave. `GET /brief-options` serves the brand forms.
- `for_creator()` drops `owner_name` and `online_url`. The online link is added back only for confirmed guests.
  Applications return `shortlisted_at` and the attached `work`.
- Migration `0130`: indexes (`brief_genres(genre_id)`, trigram on `briefs.description`, `briefs(deadline) WHERE open`
  and others), option, sort and limit rows, `deliverable_formats`, `brief_deliverables.format` and
  `event_deliverables.format`, `briefs.compensation` / `location_mode` / `location_city` / `language`, saved and recent
  searches, hidden brands, dismissed briefs, pitch templates, `application_work`, `creator_saved_events`, the
  `waitlisted` registration status and an updated `fn_registration_guard`.
- The brand forms gain inputs for every new field: the brief create and edit forms, and the event create and edit
  forms (verified only, minimum followers, address, online link, genres, expected content).
- All permission gates are unchanged. Binding actions still go through `require_creator`, so the Ask me first queue
  (202) applies.

## Performance (measured)
Measured with Playwright and Chromium against a scratch seeded database with 220 extra briefs. Values come from Event
Timing (INP) and layout-shift entries.
- Interaction to next paint, worst case: tab switch 56 ms, filter toggle 16 ms, Save 32 ms.
- Scrolling with 204 cards loaded: 59.3 fps, worst frame 50 ms. No windowing was needed (`content-visibility: auto` plus
  `React.memo` cards).
- CLS (web-vitals session window): 0.013.
- API: one page of 12 out of 254 briefs, with facets, takes 156 ms on a local Postgres
  (`test_a_page_of_250_briefs_is_fast`).
- Find Work is its own chunk (86 kB, 28 kB gzip). Detail, Apply and Compare load lazily.
- Layout checked at 360, 768 and 1280 px: no horizontal overflow. The rails show when the content area is at least
  960 px wide.

## Unverified or deliberate
- Layout: the app shell's 240 px sidebar and `max-w-6xl` limit the content area to about 990 px at a 1280 px window. The
  rails therefore use 220 and 260 px, and the feed is about 500 px at 1280 (680 px from about 1500 px). Below a 960 px
  content width the page shows the feed and the filter drawer only.
- Alerts are counted on demand (left rail badges). Push notifications are behind `module_limits.findwork_alert_push`
  (0). Creators have no notification centre page yet.
- `shortlisted_at` is shown to creators as the brief asked, but the brand UI calls it an "internal shortlist".
  Confirm with the product owner.
- Saving events, hiding brands and pitch templates reuse `creator.findwork.briefs.save`, so no new permission key was
  added.
- "Pays at least my rate" is approximate: without a deliverable format it uses the lowest rate on that platform.
- The brand rating is averaged over all reviews of the organisation. `v_org_rating_summary` is per branch.
- "Pays on time" counts milestones released by the due date plus one day.
- Usage rights and distance filters were not built: no data exists for them.
- Clash days use UTC dates. Event time of day uses the branch timezone.
- The brand applicant view does not display `work` yet; the API already returns it.
- 10 API tests fail on unmodified HEAD as well (payout account, payment release, attachment scan). This change does not
  touch them.

## Dependencies
None added. Platform icons are named imports from `react-icons`, which was already a dependency, because lucide-react
1.x has no brand icons.

## Filtering follow-up (Advanced rules and creator directories)
- Find Work Advanced: unfinished conditions and groups stay on the page while you build them (they used to disappear),
  and switching Briefs/Events drops conditions that do not apply to that tab instead of a 422. Added NOT on conditions
  and groups (
egate in the API rule; NOT (x IS TRUE), so unknown data is included), a plain-language rule summary,
  grouped condition picker, duplicate buttons, one-tap yes/no conditions, and starter rules. dvSentence,
  dvForKind and dvToApi are in eatures/findwork/model.js; indwork_search.group_sql/leaf_sql apply NOT.
- Creator Network (Discover tab) and agency Find Creators now use the same filter bar as Discover: search, quick
  filters, applied chips, sort, the full FiltersPanel with Must / Nice to have and Advanced AND/OR. Both call the
  existing discover_search.search through directory_search.py, which limits them to public filters
  (genre, platform, city, followers, segment, language, verification, account, joined) and a fixed visibility scope.
  discover_search.search gained optional scope/scope_params; existing Discover behaviour and tests are unchanged.
- Browser checks: Add condition + nested group + NOT in Find Work Advanced, summary, template, Show results, and
  Briefs -> Events with a brief-only chip (no 422); Network search + Advanced; agency search + Advanced. No console
  errors from these pages. The agency workspace load still logs unrelated 404s for brand-only endpoints.
