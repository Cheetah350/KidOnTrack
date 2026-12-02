# Manual school holidays and public calendar copies

In Family tools → School calendars, the parent can add an inclusive date range, choose children and the time zone, or import an all-day ICS. FWB import accepts its published school-holiday entries; generic ICS import accepts strictly all-day, non-recurring entries. Preview lists every child/date, exact duplicates and overlaps. Confirmation uses a fresh revision; partial overlaps require explicit consent.

Public source files can be obtained from https://www.enseignement.be/calendrier-scolaire. No login is required. The site advertised a 2026–2027 compulsory-school ICS, but direct automated retrieval returned Request Rejected during verification. A manually supplied file is not a cryptographically authenticated official source; review before confirming.

The built-in Flemish snapshot contains 36 published dates/intervals for school years 2026–2027 through 2029–2030, cross-checked against https://www.vlaanderen.be/onderwijs-en-vorming/wat-mag-en-moet-op-school/schoolvakanties-vrije-dagen-en-afwezigheden/schoolvakanties on 2026-12-02. It is an explicit offline import option, not a silently substituted live feed. Source dates can change. Live Flanders synchronization remains separate.

Manual events are school-holiday event types, so school lessons are suppressed and school-relative anchors use fallback times. Existing provider-linked events cannot be overwritten by this manual editor. A subsequent provider sync does not insert duplicates or overlaps with manual records; it reports the need for review. Editing or archiving a linked holiday preserves existing custody rules and flags the plan for review. Already started/past periods cannot be edited or archived through this editor. Historical data is not rewritten.

Schema 14 adds a small provenance table, retaining all event IDs and history. No additional runtime dependencies, internet access for manual entry, or new server process.

Ordinary school lessons are hidden on school closures unless the administrator has explicitly enabled the event-level school-during-holidays override. Activities that are not school lessons are unaffected. See browser acceptance for end-to-end UI scenarios.

## FWB published PDF snapshot — supplied 2026-12-02

A separate offline preview source, `fwb_published`, contains 32 closure intervals transcribed from the supplied FWB compulsory-school calendars 2026–27, 2027–28 and 2028–29 (one-page PDFs). Source: https://www.enseignement.be/calendrier-scolaire. Coverage is exactly 2026-08-01 through 2029-07-31, not a prediction for August 2029. Adjacent summer markings in consecutive PDFs are joined; the first and last summer intervals are partial. French source labels are retained; conventional names are assigned to unnamed markings based on their dates and the accompanying ICS. No raw PDF, ICS, personal data or graphics are redistributed. This is a reviewed manual copy, not an authenticated or live feed.

The supplied 2026–27 ICS differs from the later PDF: autumn ends October 30 (exclusive October 31) versus November 1 inclusive; winter ends January 1 versus January 3; détente ends March 5 versus March 7; spring ends May 7 versus May 9; the summer ICS starts July 2 (last school day on PDF) and ends August 23 versus the next PDF's August 29. The snapshot uses the PDF markings, including weekends, and excludes first/last teaching days. Ascension inside a vacation is not duplicated. The original ICS adapter retains RFC 5545 exclusive DTEND and now recognizes Mardi Gras; it does not silently rewrite the user's uploaded dates. Prefer the PDF snapshot for this supplied coverage and review overlaps before confirmation if both are imported. Live FWB download is still not verified. No change to custody or source-linked events occurs automatically. Dates outside the published window are not certified by this snapshot.

API regression covers all 32 intervals, cross-year and leap-day boundaries, explicit multi-child preview/apply, repeat import, provenance and child denial. Browser acceptance of the new button and labels is pending on the new commit.
