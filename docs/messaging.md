# Persistent HTTP messaging — inbox branch

The clean brand and creator inbox UI is now backed by the persistent messaging service at **/brand/inbox** and **/creator/inbox**. /messages (including existing deep links) resolves the authorized account side and redirects to the corresponding inbox. Sign in from Start or directly from the inbox. Demo roles do not grant messaging access, nor are existing browser sample messages migrated. Non-messaging workspace modules remain demo-only; the inbox back link returns to account setup.

## Setup (staging only)

1. Clone the branch and run npm ci; install apps/api/requirements-dev.txt in a Python venv.
2. Configure a separate Neon test database, then run `python -m db.migrate --test up` from apps/api. Migration 0003 adds messaging tables and an external identity mapping. Do not edit 0001/0002.
3. Use the direct/pooled staging URL as appropriate. Set DATABASE_URL for the API **only to staging** and set CORS_ORIGINS to the web origin. Configure NEON_AUTH_BASE_URL to the matching branch's Auth URL; the API derives and verifies the issuer, audience and JWKS endpoint from that trusted setting. Configure VITE_NEON_AUTH_URL and VITE_API_URL for the web. The SDK was upgraded to 0.9 to correct its token() behavior. Backend verifies signature, expiry, issuer, audience and subject.
4. In the staging DB, an authorized admin must provision a CollaboNet users row, active membership/creator and match its neon_auth_subject to the authenticated Neon user id (NOT automatically by email). Seed data includes accepted creator connections and creator-to-creator chats, but fixture users have no Neon Auth subjects or passwords and cannot sign in. Use two separate real auth accounts; never map demo accounts in production.
5. Run `uvicorn main:app --reload --port 8000` from apps/api; run `npm run dev:web` from root. Open /brand/inbox or /creator/inbox (or /messages to choose the authorized side). Both users must belong to an accepted conversation.
6. For R2, configure private bucket credentials and CORS allowing PUT from your web origin with Content-Type. Use separate writer and scanner credentials where possible. Run the trusted worker `python -m modules.messaging.scan_worker` periodically on a machine with updated ClamAV signatures and file(1). Unscanned/failed uploads cannot be sent. Configure lifecycle deletion for chat/quarantine and abandoned objects; pending files are copied to a new key before scanning, so the original upload URL cannot mutate approved bytes.

## API contracts

All paths under /api/v1 require Authorization: Bearer JWT.
- GET /conversations — list permitted participants' conversations, unread count, preferences, origin type, sender preview and server-derived account sides.
- POST /conversations — {origin_type,origin_id}; only accepted invite/application, confirmed event, accepted collab; owner/contact can open, server derives parties. Returns existing thread where authorized.
- GET /conversations/{id}/messages?limit=50&before=UUID&q=... — cursor history, text and clean attachment filename search; use pinned=true for the pinned panel.
- POST /conversations/{id}/messages — {client_id,body,reply_to,file_ids}; stable retry id, atomic DB commit plus outbox and in-app notification records.
- GET /conversations/{id}/participants; POST /conversations/{id}/read — {message_id,kind:read|delivered}.
- PATCH /conversations/{id}/preferences — pinned, muted, archived.
- GET/POST /conversations/{id}/notes — party-only, no creator-creator private notes.
- PATCH/DELETE /messages/{id} — own text edits with revisions, own soft delete with retained body.
- POST /messages/{id}/reactions and /pin — reaction set/unset and three pinned message max.
- GET/POST /conversations/{id}/typing — five-second typing expiry (best-effort via polling).
- POST /conversations/{id}/attachments/upload-url, POST /attachments/{id}/complete, GET /attachments/{id}/status, GET /attachments/{id}/download-url (inline=true for authorized passive media preview; a fresh signed URL is obtained for downloads).
- GET /conversations/{id}/sync?after=revision — short, authenticated HTTP poll. Returns latest history and pinned messages only when the outbox revision changes (or no revision is supplied); receipts and typing are always current. No WebSocket endpoint or broker is required.

## Security and scope

Only explicitly active participants with matching org/creator membership and current grants can access a thread. Active-role changes and revocations are checked on every REST request. Unknown permission conditions, scoped override grants and nonparticipant reads are denied conservatively; implement logged privileged read and assignment/handoff in follow-up. Notes are never included in the message/history/search/outbox response. Creator-creator notes are denied because both parties share the creator side. File downloads require live permissions and clean scan, and URLs expire in 60s. Private messages and revisions are retained; production retention, litigation holds, deletion and moderation policies need approval. Outbox records are saved transactionally; notification/email delivery and outbox/typing/rate-bucket cleanup must be scheduled in production.

## Verification

`npm ci && npm run build:web`; `cd apps/api && python -m pytest` using TEST_DATABASE_URL on a disposable PostgreSQL server with pgcrypto, citext, pg_trgm, btree_gist. The new tests exercise real database operations with auth-subject dependency overridden (not live Neon JWT). Never point tests at production. Test from separate authenticated browsers, including polling recovery, read receipts, expired/revoked access, malware scan, concurrent retries, and long histories before deployment. This is a first integration milestone, not production sign-off. Real Neon/R2 credentials were not provided.

## Remaining work

- Wire accepted invitations/events/applications in future real campaign backend to POST /conversations; demo flows intentionally remain isolated. Add staff logged privileged reads and secure assignment/handover endpoints.
- Cross-device draft sync, scalable server-wide search, complete receipt aggregation, media panel indexing across unloaded history, expiring preview URL renewal and abandoned-upload lifecycle cleanup. The original search, pinned messages drawer, media previews, recording, and upload cancellation UI are connected; R2 and ClamAV still need live staging verification.
- Durable outbox dispatcher/cleanup, external notification delivery, per-IP/read rate limiting, connection pooling, load monitoring and reconnect stress tests.
- Add browser automation, real JWT integration, scanner and webhooks tests, and validate the new migration against PostgreSQL with the required extensions.

### Local verification result

- PostgreSQL 17.12 (disposable instance, all required extensions): 52 pytest tests passed, including original 43 and 9 messaging tests; 2 upstream deprecation warnings.
- Vite production build passed with VITE_NEON_AUTH_URL configured to a placeholder (no real provider calls). Existing main chunk-size warning remains.
- GitHub Actions workflow added, not run on GitHub because this branch has not been pushed.


## Inbox integration notes

- Both account routes share the clean white and mint inbox theme, with modern message bubbles, inline actions, emoji picker, recording waveform, media/lightbox panels and the existing animation components. Read/write permissions and identity originate from the backend; frontend demo role selectors cannot impersonate a real account.
- Messages, favourites, unread receipts, pinning, notes, mute/archive, typing, edits, reactions and reply actions are persisted through authenticated endpoints. HTTP polling synchronizes the active views: 5 seconds for the active thread, 15 seconds for the list and open notes, paused in hidden tabs and with exponential failure backoff (up to 60 seconds). Sends and mutations refresh immediately. A full history reconciliation runs at least every 60 seconds while active, and on explicit refresh, to handle out-of-order outbox commits or moderation changes. Polling reduces request volume and avoids persistent connections, but sustained high traffic still requires load testing and database pooling. Chat-history pagination and cross-thread search are limited to authorized conversations.
- Attachments use the existing R2 quarantine → complete → trusted scan → send pipeline. Local object URLs only exist while previewing a selected file. After sending, the UI obtains a short-lived protected media URL. The scanner must be scheduled; pending scans are visible and may be cancelled in the UI. Cancellation does not delete the quarantined object, which needs lifecycle cleanup. Voice duration is read from browser audio metadata when available.
- Contracts, deal links, exports, routing preferences and staff actions from the demo are not wired to real APIs. They must not silently mutate demo data for an authenticated account. Other product pages remain demo-only; the inbox links back to account setup.
- No database migration is required for this follow-up beyond 0003.

### Local inbox integration verification

Tested against the merged base c77712c with disposable PostgreSQL 17.12 (118 tables).
- 54 pytest tests passed, including new account-side, pinned search, and attachment authorization/scan-gate tests.
- Vite production build passed (existing large-chunk warning remains).
- Headless Chromium: brand-to-creator and creator-to-brand messages, persistence after reload, favourites, server search, notes isolation, image preview/lightbox, voice recording and playback, mobile navigation, and wrong-side route denial passed without page JavaScript errors.
- Browser tests used locally issued JWTs backed by a local HTTPS JWKS, a test-only object storage substitute and simulated clean scan. Real Neon Auth, R2, ClamAV, and production deployment were not tested or modified.

### HTTP-only inbox verification

- PostgreSQL 17.12 disposable database: 56 pytest tests passed, including conditional polling, edits/deletes/pins, receipts, typing and revoked/unauthorized access. One upstream pytest deprecation warning.
- Production Vite build passed; the existing large main chunk warning remains.
- Two local Chromium sessions with distinct signed JWTs exchanged messages in both directions, reloaded persisted history, pinned and reacted to messages, searched server history, and navigated the mobile inbox. Conditional HTTP requests were observed; there were no messaging WebSockets or browser JavaScript errors.
- Real Neon Auth, R2/ClamAV and production load were not tested in this follow-up. Existing upload/recording flows are retained.
