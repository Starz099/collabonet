# Requirements Document

## Introduction

The AI Search Assistant lets a user type a natural-language description into the existing Discover search bar, for example "fitness creators in Mumbai with 50k to 200k followers who speak Hindi". The system sends the prompt to an LLM through OpenRouter (using a Gemini model for testing). The LLM maps the prompt onto the filters the platform already supports. The system applies those filters to the existing filter panel and shows the normal search results. The user can remove or change any applied filter afterwards.

This is not a chat assistant. Each prompt is a single stateless request that produces a set of filters. The LLM never queries data, never sees creator records, and never writes SQL. The existing search endpoint, permission checks and result ranking stay the source of truth.

The assistant also decides how much of the prompt is a description and how much is a name. A prompt that is a specific name (for example an event title) stays a plain keyword search. A prompt that is purely descriptive becomes filters. A prompt that mixes both uses the name as a keyword and the description as filters that rank results instead of excluding them, so the user gets a blend of exact and similar matches.

Scope: every search that has a filter system and a search bar. The shared interpreter takes a per-search Filter_Catalog. Catalogs for this spec are brand Discover creators (`discover_search.py`), agency Find Creators and creator Network (the same creator search), and creator Find Work briefs and events (`findwork_search.py`, `kind` = `briefs` or `events`). Brand-side event management lists have few filters and are out of scope.

## Glossary

- **AI_Search_Service**: The API module that receives a prompt, calls the LLM and returns validated filters.
- **Search_Bar**: The Discover search input in the web app that currently performs keyword search.
- **Filter_Panel**: The existing Discover filter UI that holds the applied filters.
- **Filter_Catalog**: The set of filter names, types, ranges and allowed option values the platform supports, read from `FilterFields` and the `discover_filter_options` data.
- **Interpretation**: The result of one prompt, containing validated filters, optional leftover keywords, optional sort, and a list of unmatched phrases.
- **LLM_Provider**: OpenRouter, called through its chat completions API with a configurable Gemini model.
- **Applied_Filter_Chip**: A removable chip in the web app showing one active filter. A chip from an Interpretation looks and behaves the same as a chip the user set by hand.
- **Viewer**: The signed-in user running the search in a given organization.
- **Unmatched_Phrase**: A part of the prompt that the LLM could not map to any supported filter.
- **Search_Surface**: One searchable page with its own Filter_Catalog: Discover creators, Find Creators, Network, Find Work briefs, Find Work events.
- **Intent**: The classification of a prompt as `keyword` (a specific name), `filters` (a description) or `hybrid` (a name plus a description).
- **Name_Guard**: A cheap check that runs before the LLM and detects when the prompt exactly matches an entity name on the Search_Surface.
- **Ranking_Filter**: A filter listed in `preferred`, which raises a result's rank when matched but does not exclude non-matching results.

## Requirements

### Requirement 1: Natural-language prompt entry

**User Story:** As a brand user, I want to describe the creators I need in plain language, so that I do not have to configure many filters by hand.

#### Acceptance Criteria

1. WHEN a Viewer submits text in the Search_Bar, THE Search_Bar SHALL send the text to the AI_Search_Service when the AI search enable flag is on.
2. THE Search_Bar SHALL keep the existing keyword search available and unchanged.
3. IF the submitted text is empty or longer than 500 characters, THEN THE AI_Search_Service SHALL reject the request with a validation error.
4. WHILE an Interpretation request is in progress, THE Search_Bar SHALL show a loading state and prevent a duplicate submission.

### Requirement 2: LLM interpretation through OpenRouter

**User Story:** As a product owner, I want the prompt interpreted by an LLM, so that user intent maps to our filters.

#### Acceptance Criteria

1. WHEN the AI_Search_Service receives a valid prompt, THE AI_Search_Service SHALL call the LLM_Provider with the prompt and the Filter_Catalog.
2. THE AI_Search_Service SHALL read the OpenRouter API key, model name and an enable flag from environment variables.
3. THE AI_Search_Service SHALL request a JSON response that follows a schema derived from the Filter_Catalog.
4. THE AI_Search_Service SHALL send only the prompt text and the Filter_Catalog to the LLM_Provider.
5. IF the LLM_Provider call fails, times out after 15 seconds, or returns unparseable output, THEN THE AI_Search_Service SHALL return an error and THE web app SHALL run a keyword search on the typed text without showing an error or notice.
6. WHERE the AI search enable flag is off, THE AI_Search_Service SHALL reject requests and THE Search_Bar SHALL run keyword search only.

### Requirement 3: Filter validation and mapping

**User Story:** As a platform owner, I want only valid filters applied, so that LLM mistakes never break search or expose data.

#### Acceptance Criteria

1. WHEN the LLM_Provider returns a response, THE AI_Search_Service SHALL validate the filters against the same rules the search endpoint enforces.
2. IF a returned filter name is not in the Filter_Catalog, THEN THE AI_Search_Service SHALL discard that filter.
3. IF a returned option value is not in the allowed options for its filter, THEN THE AI_Search_Service SHALL discard that value and record it as an Unmatched_Phrase.
4. IF a returned numeric range has a minimum above its maximum, THEN THE AI_Search_Service SHALL discard that range.
5. THE AI_Search_Service SHALL return filters in the same shape the search endpoint accepts as query parameters.
6. WHERE the prompt contains words that match no filter, THE AI_Search_Service SHALL return those words as leftover keywords in the `q` field.

### Requirement 4: Permission enforcement

**User Story:** As an organization admin, I want AI search to respect existing permissions, so that it cannot reveal anything the user could not search manually.

#### Acceptance Criteria

1. THE AI_Search_Service SHALL require the same permission as running a Discover search.
2. IF the Viewer lacks the advanced search permission, THEN THE AI_Search_Service SHALL discard any advanced group filters from the Interpretation.
3. IF the Viewer lacks the rate view permission, THEN THE AI_Search_Service SHALL discard rate filters from the Interpretation and report them as Unmatched_Phrases.
4. THE AI_Search_Service SHALL NOT bypass the checks that the search endpoint applies when the filters are used.

### Requirement 5: Applying and editing filters

**User Story:** As a brand user, I want the interpreted filters shown and editable, so that I can correct them.

#### Acceptance Criteria

1. WHEN an Interpretation is returned, THE Filter_Panel SHALL apply its filters and THE web app SHALL run the normal search with them.
2. WHEN an Interpretation is applied, THE web app SHALL show one Applied_Filter_Chip for each applied filter.
3. WHEN the Viewer removes an Applied_Filter_Chip, THE web app SHALL remove that filter and rerun the search.
4. WHEN the Viewer edits a filter in the Filter_Panel, THE web app SHALL update the results using the edited filters without calling the LLM_Provider again.
5. WHEN a new Interpretation is applied, THE web app SHALL replace the filters that came from the previous Interpretation.
6. IF an Interpretation contains Unmatched_Phrases, THEN THE web app SHALL ignore them without showing a notice.
7. IF an Interpretation contains no filters and no keyword text, THEN THE web app SHALL keep the current filters and results unchanged.

### Requirement 6: Cost and abuse controls

**User Story:** As a platform owner, I want usage limited, so that LLM cost and abuse stay under control.

#### Acceptance Criteria

1. THE AI_Search_Service SHALL limit each Viewer to 20 Interpretation requests per minute.
2. IF the limit is exceeded, THEN THE AI_Search_Service SHALL return a rate-limit error with the time to wait.
3. THE AI_Search_Service SHALL NOT log the OpenRouter API key.
4. THE AI_Search_Service SHALL treat the prompt as untrusted data and SHALL NOT let it change the system instructions, schema or permissions.

### Requirement 7: Observability

**User Story:** As a developer, I want to see how interpretation behaves, so that I can tune the prompt and model.

#### Acceptance Criteria

1. WHEN an Interpretation completes or fails, THE AI_Search_Service SHALL record the model name, latency, outcome and token counts when available.
2. THE AI_Search_Service SHALL NOT store the prompt text beyond the request unless the enable-logging environment flag is on.

### Requirement 8: Reuse across search surfaces

**User Story:** As a developer, I want one interpreter shared by every search, so that each Search_Surface adopts it cheaply.

#### Acceptance Criteria

1. THE AI_Search_Service SHALL build the Filter_Catalog from a per-Search_Surface definition so each surface registers its own catalog.
2. THE AI_Search_Service SHALL keep the OpenRouter client independent of any one Search_Surface.
3. WHEN a Viewer submits an AI search on a Search_Surface, THE AI_Search_Service SHALL use the Filter_Catalog and permission checks of that surface only.
4. THE Search_Bar SHALL apply the interpretation on Discover creators, Find Creators, Network, Find Work briefs and Find Work events.

### Requirement 9: Name-aware hybrid search

**User Story:** As a user, I want a specific name to stay a keyword search and a description to become filters, so that typing an exact event or creator name never gets turned into unrelated filters.

#### Acceptance Criteria

1. WHEN the AI_Search_Service receives a prompt, THE AI_Search_Service SHALL run the Name_Guard before calling the LLM_Provider.
2. IF the Name_Guard finds an exact name match for the prompt on the Search_Surface, THEN THE AI_Search_Service SHALL return Intent `keyword` with the prompt as `q` and no filters, without calling the LLM_Provider.
3. WHEN the LLM_Provider classifies the prompt, THE AI_Search_Service SHALL return one Intent of `keyword`, `filters` or `hybrid`.
4. WHEN the Intent is `keyword`, THE AI_Search_Service SHALL return the prompt as `q` and no filters.
5. WHEN the Intent is `filters`, THE AI_Search_Service SHALL return the validated filters, an empty `q` or leftover keywords, and no Ranking_Filters.
6. WHEN the Intent is `hybrid`, THE AI_Search_Service SHALL return the name part as `q` and list every returned filter in `preferred` as a Ranking_Filter.
7. WHEN the Intent is `hybrid`, THE web app SHALL show results that match `q` ranked by how many Ranking_Filters they match.
8. WHEN the Intent is `keyword`, THE web app SHALL show no Applied_Filter_Chip.
9. WHEN the Viewer removes the Applied_Filter_Chip of a Ranking_Filter, THE web app SHALL remove the filter from `preferred` and from the applied filters.
10. WHEN the Viewer edits the filter of a Ranking_Filter in the Filter_Panel, THE web app SHALL remove it from `preferred` so it excludes non-matching results.

### Requirement 10: No disclosure of search method

**User Story:** As a user, I want one ordinary search experience, so that I never need to know how my text was interpreted.

#### Acceptance Criteria

1. THE web app SHALL NOT display text, icons, badges or labels that state or imply whether a search ran as a keyword search, a semantic search, an AI search or a filter interpretation.
2. THE web app SHALL render an Applied_Filter_Chip from an Interpretation identically to a chip the user set by hand.
3. THE web app SHALL render a Ranking_Filter chip identically to a required filter chip.
4. THE web app SHALL show the same loading state and the same empty-results state for every search method.
5. IF an Interpretation fails or is partly discarded, THEN THE web app SHALL show no message about it.
6. THE API response of each search endpoint SHALL NOT include a field that reports the search method.
7. THE Search_Bar SHALL use one input and one submit action for every search method.
