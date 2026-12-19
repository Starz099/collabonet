# Live messaging — messages branch

The old brand/creator inbox remains a demo. Real accounts use **Start → Use a real account instead → Open real inbox** or /messages. No demo role grants real access.

## Setup (staging only)

1. Clone the branch and run npm ci; install apps/api/requirements-dev.txt in a Python venv.
2. Configure a separate Neon test database, then run `python -m db.migrate --test up` from apps/api. Migration 0003 adds messaging tables and an external identity mapping. Do not edit 0001/0002.
3. Use the direct/pooled staging URL as appropriate. Set DATABASE_URL for the API **only to staging** and set CORS_ORIGINS to the web origin. Configure NEON_AUTH_ISSUER, NEON_AUTH_AUDIENCE and NEON_AUTH_JWKS_URL from the trusted auth instance's JWT configuration; configure VITE_NEON_AUTH_URL and VITE_API_URL for the web. The SDK was upgraded to 0.9 to correct its token() behavior. Backend verifies signature, expiry, issuer, audience and subject.
4. In the staging DB, an authorized admin must provision a CollaboNet users row, active membership/creator and match its neon_auth_subject to the authenticated Neon user id (NOT automatically by email). Existing seeded chats already have participants. Use two separate real auth accounts; never map demo accounts in production.
5. Run `uvicorn main:app --reload --port 8000` from apps/api; run `npm run dev:web` from root. Open /messages. Both users must belong to an accepted conversation.
6. For R2, configure private bucket credentials and CORS allowing PUT from your web origin with Content-Type. Use separate writer and scanner credentials where possible. Run the trusted worker `python -m modules.messaging.scan_worker` periodically on a machine with updated ClamAV signatures and file(1). Unscanned/failed uploads cannot be sent. Configure lifecycle deletion for chat/quarantine and abandoned objects; pending files are copied to a new key before scanning, so the original upload URL cannot mutate approved bytes.

## API contracts

All paths under /api/v1 require Authorization: Bearer JWT (WebSocket sends JWT in initial message instead of query).
- GET /conversations — list permitted participants' conversations, unread count, preferences.
- POST /conversations — {origin_type,origin_id}; only accepted invite/application, confirmed event, accepted collab; owner/contact can open, server derives parties. Returns existing thread where authorized.
- GET /conversations/{id}/messages?limit=50&before=UUID&q=... — cursor history, text search.
- POST /conversations/{id}/messages — {client_id,body,reply_to,file_ids}; stable retry id, atomic DB commit plus outbox and in-app notification records.
- GET /conversations/{id}/participants; POST /conversations/{id}/read — {message_id,kind:read|delivered}.
- PATCH /conversations/{id}/preferences — pinned, muted, archived.
- GET/POST /conversations/{id}/notes — party-only, no creator-creator private notes.
- PATCH/DELETE /messages/{id} — own text edits with revisions, own soft delete with retained body.
- POST /messages/{id}/reactions and /pin — reaction set/unset and three pinned message max.
- GET/POST /conversations/{id}/typing — five-second typing expiry.
- POST /conversations/{id}/attachments/upload-url, POST /attachments/{id}/complete, GET /attachments/{id}/status, GET /attachments/{id}/download-url.
- WSS /ws/messaging — origin allowlist, first-message token authentication, revalidates JWT and permissions; outbox-based sync invalidation, not content broadcast. Frontend also polls for resilience; Redis/broker recommended before scaling.

## Security and scope

Only explicitly active participants with matching org/creator membership and current grants can access a thread. Active-role changes and revocations are checked on REST calls and WS refresh. Unknown permission conditions, scoped override grants and nonparticipant reads are denied conservatively; implement logged privileged read and assignment/handoff in follow-up. Notes are never included in the message/history/search/outbox response. Creator-creator notes are denied because both parties share the creator side. File downloads require live permissions and clean scan, and URLs expire in 60s. Private messages and revisions are retained; production retention, litigation holds, deletion and moderation policies need approval. Outbox records are saved transactionally; notification/email delivery and outbox/typing/rate-bucket cleanup must be scheduled in production.

## Verification

`npm ci && npm run build:web`; `cd apps/api && python -m pytest` using TEST_DATABASE_URL on a disposable PostgreSQL server with pgcrypto, citext, pg_trgm, btree_gist. The new tests exercise real database operations with auth-subject dependency overridden (not live Neon JWT). Never point tests at production. Test from separate authenticated browsers, including reconnect, read receipts, expired/revoked access, malware scan, concurrent retries, and long histories before deployment. This is a first integration milestone, not production sign-off. Real Neon/R2 credentials were not provided.

## Remaining work

- Wire accepted invitations/events/applications in future real campaign backend to POST /conversations; demo flows intentionally remain isolated. Add staff logged privileged reads and secure assignment/handover endpoints.
- Full production UI state, server-wide search, pinned-message drawer, richer receipt aggregation, cross-device draft sync, playback/previews and upload cancellation; file download works after scan.
- Distributed real-time transport, durable outbox dispatcher/cleanup, external notification delivery, per-IP/read rate limiting, connection pooling, load monitoring and reconnect stress tests.
- Add browser automation, real JWT integration, scanner and webhooks tests, and validate the new migration against PostgreSQL with the required extensions.

### Local verification result

- PostgreSQL 17.12 (disposable instance, all required extensions): 52 pytest tests passed, including original 43 and 9 messaging tests; 2 upstream deprecation warnings.
- Vite production build passed with VITE_NEON_AUTH_URL configured to a placeholder (no real provider calls). Existing main chunk-size warning remains.
- GitHub Actions workflow added, not run on GitHub because this branch has not been pushed.
