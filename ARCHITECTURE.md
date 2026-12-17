# CloudPilot AI — Architecture

## Local runtime

The Streamlit application hosts a v2 component with bundled HTML, CSS and JavaScript. Its Python callbacks validate explicit session actions and issue HTTP requests to the configured FastAPI server. The browser updates countdowns locally between 15-second snapshots. A countdown reaching zero requests a fresh snapshot. Polling leaves last activity unchanged.

FastAPI stores simulated sessions and the configured timeout in SQLite. Each operation first expires overdue sessions in the same transaction. A concurrent start reuses an existing active session for that provider. The 25-entry history limit is separate from the active session query. No background worker is needed to calculate expiry.

The component reads log files with the browser File API. Parsing, summary counts, grouping and search run on the client. Only the bundled sample travels from Streamlit to the browser. The dashboard uses no remote assets.

The local service has one shared workspace, no authentication, no provider connections and no AI calls. The rest of this document describes intended production boundaries.

## Planned high-level flow
```text
Streamlit UI
    │ HTTPS
    ▼
FastAPI (user authn/authz and API)
    ├── Cloud Session Manager ── Session Store (tenant-scoped)
    ├── Cloud Connectors ─────── AWS / Azure / GCP APIs
    ├── Data Normalization ──── Logs / metrics / resource data
    ├── AI Intelligence ─────── Central AI provider API
    └── Database ────────────── Users / connections / sessions / incidents
```

## Key boundaries
### Human identity vs cloud identity
Authenticate the human user separately from provider authentication. Authorize every request against the user and tenant. Never send cloud secrets or AI provider keys to the browser.

### Connection vs active session
A connection is a configured, authorized cloud account. An active CloudPilot session is the user's current working window for that provider. A connection may remain configured while its CloudPilot session is inactive. Starting a session must validate provider authorization and obtain fresh short-lived credentials as appropriate.

### Independent provider sessions
AWS, Azure, and GCP sessions are independent. Ending one must not end another unless the user chooses End All or a security policy requires global termination.

### Banking-style inactivity
- Enforce idle timeout on the backend.
- Track meaningful authenticated user activity.
- Do not treat background polling or automatic refresh as activity.
- Warn before expiry where an interactive client is available.
- Terminate on timeout, manual logout, revocation, or security failure.
- Provider credential expiry is separate; an app session cannot override provider token expiry.

### Least privilege
Initial real integrations are read-only. Mutations require a later explicit design, authorization check, user confirmation, and audit event.

### Multi-tenancy
Every customer-owned record is tenant-scoped. Validate tenant membership server-side; never trust a tenant ID supplied by the browser.

### AI data handling
Redact secrets and sensitive identifiers; send minimum relevant context; keep AI keys server-side; separate evidence, uncertainty, and recommendations. AI is advisory initially.
