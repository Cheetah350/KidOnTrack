# Optional two-way Google Calendar / Outlook integration

This feature is disabled unless configured by the administrator. The application remains fully usable without any external calendar connection. No public exposure is required or recommended; the provider redirects the administrator's browser to the application's registered private HTTPS origin. The browser must be able to reach it.

1. Register a confidential web application with Google Cloud (enable Calendar API) or Microsoft Entra (delegated Microsoft Graph Calendars.ReadWrite, offline_access; supported account types as needed). Register the exact redirect URI: your private HTTPS origin followed by /calendar-oauth. Provider policies may reject particular origins or require verification/consent. Do not expose the NAS merely to satisfy OAuth registration.
2. Keep the existing MYROUTINE_ORIGIN and MYROUTINE_SECURE_COOKIE=true. Add these environment variables to the existing protected .env only if activating the feature:
   - KOT_CALENDAR_ENCRYPTION_KEY: a random Fernet key. Generate locally using the app's Python environment: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   - KOT_GOOGLE_CLIENT_ID and KOT_GOOGLE_CLIENT_SECRET
   - KOT_MICROSOFT_CLIENT_ID and KOT_MICROSOFT_CLIENT_SECRET
   Never commit, paste into a chat, or log these values. Keep .env permissions at 0600. The compose file forwards values without embedding them. Key rotation or loss requires reconnecting; keep keys separate from database backups.
3. In Family tools > Google / Outlook, connect using the browser, review provider consent, then select an authorized calendar and child. Choose direction, select a single supported event, review both versions and confirm. Only event title, start and end are transmitted by KidOnTrack, not child identifiers, material, custody rules, location or notes. An event title may itself contain personal information: review it before sending.
4. Links support explicit repeat synchronization and conflict review. No automatic bulk upload, recurring event/attendee editing, all-day events or remote deletion. Disconnect removes local OAuth credentials and links; it does not delete provider events. Revoke the grant separately in the provider account if desired.

Secrets are encrypted in SQLite. OAuth state and previews are short-lived, session-bound, one-use memory records. Provider URLs are fixed, redirects disabled, responses bounded, mutations require explicit confirmation. Web backups and restore discard OAuth connections. A network timeout after a provider mutation may leave the provider and local DB out of sync; inspect the provider before retrying. Google create IDs and Outlook transaction IDs reduce duplicate risk but do not make a distributed transaction.

Official implementation references:
- https://developers.google.com/identity/protocols/oauth2/web-server
- https://developers.google.com/workspace/calendar/api/guides/version-resources
- https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow
- https://learn.microsoft.com/en-us/graph/api/calendar-post-events?view=graph-rest-1.0

Real-account acceptance is not established by mocked CI. Do not configure production or expose a service before the release gates are approved.
