# Burette — OAuth Scopes & Consent (planning draft)

Principle: **least privilege + metadata-first.** Request read-only. Pull structure/timestamps before content. Body text only on explicit upgrade.

---

## Slack

| Scope | Read? | Gives | Phase |
|--|--|--|--|
| `users:read` | yes | member list, names, ids | MVP |
| `team:read` | yes | workspace info | MVP |
| `channels:read` | yes | channel list + metadata | MVP |
| `channels:history` | yes | message timestamps, authors, thread structure | MVP |
| `reactions:read` | yes | ✅/approval signals | MVP |

- **Metadata mode:** timestamps + author + thread shape, NO body text stored.
- **Content mode (opt-in):** also store message text → Claude reads task intent.
- Never request: `chat:write`, any `:write`. Read-only product.

**Consent copy (admin sees on connect):**
> Burette reads message *metadata* (who, when, which channel, reply structure) across selected channels to map how work flows. Message text is analyzed only if you enable Content Analysis. Read-only — Burette never posts or edits. You pick channels; private DMs excluded.

---

## Google Workspace

| API | Scope | Gives | Phase |
|--|--|--|--|
| Gmail | `gmail.metadata` | sender, recipient, subject, labels, timestamp — **no body** | MVP |
| Gmail | `gmail.readonly` | + body (opt-in only) | later |
| Calendar | `calendar.readonly` | meeting title, attendees, duration, recurrence | MVP |
| Drive | `drive.metadata.readonly` | file names, owners, edit/share timestamps — **no file content** | MVP |
| Admin | `admin.reports.audit.readonly` | login + app-usage audit log (workspace-wide) | MVP |

- `gmail.metadata` and `gmail.readonly` are **mutually exclusive** — Google blocks both at once. Default metadata; upgrade swaps scope.
- Admin audit scope needs a **Workspace admin** to grant (org-wide). Plan onboarding for it.
- Google **security review / verification** required for restricted scopes (gmail) before production. Weeks of lead time — start early.

**Consent copy:**
> Burette connects to your Google Workspace read-only to map business processes. It reads *metadata* — email headers (not bodies), calendar events, file activity, and usage logs. It never reads email or document content unless you explicitly turn on Content Analysis. Granting requires a Workspace administrator.

---

## Playwright (no OAuth — credential vault)

Not an OAuth provider. Internal tools with no API. Two modes:

| Mode | How | Data | Phase |
|--|--|--|--|
| **Scrape** | stored login creds → headless Chromium navigates, reads DOM | record state (status, amount, id), screen names | MVP |
| **Shadow** | browser extension records employee's real clicks live | click sequence, time-on-screen, form submits | later |

- Creds stored encrypted (pgcrypto), same vault as OAuth tokens.
- Per-tool config: which URLs, which DOM selectors → structured fields.
- **Highest-trust feature** — sell only with clear scoping + employee notice.

**Consent copy:**
> To map tools without an API, Burette uses a secure automated browser with credentials you provide. It reads only the screens and fields you configure, on a read-only basis. Shadow mode (recording live employee actions) is opt-in per employee and clearly disclosed.

---

## Cross-cutting requirements

- **Encrypt all tokens/creds at rest** — pgcrypto, separate key, rotate.
- **Employee notice** — admin connects, but employees must be informed (GDPR Art. 6 lawful basis, CCPA notice).
- **Retention** — raw events purge after process graph built (`event.expires_at`).
- **Per-tenant isolation** — Postgres row-level security on every table.
- **Revoke flow** — one click disconnects + purges that provider's data.
- **Audit log** — every data access logged for customer trust + compliance.
