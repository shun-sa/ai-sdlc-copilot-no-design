# Round 10 progress (RUN-C0-MC-20261214-001 / INTEGRATION_TEST / NO_DESIGN_ADDR)

Orchestrator delegation: re-test after the Implementation fix of IT-DEF-R9-001 (JIS X 8341-3 2.2.1: warning 2 minutes
before the 30-minute inactivity limit and extension by the user, new POST /session/extend) and IT-DEF-R9-002 (1.3.1:
SCR-001 category list as nested lists), implementation-result.md chapter 13. Unit test unit-exec-8 831/831 PASS.
Ledger: R9 defects recorded by the parent at cycle 0 (not touched here). BLOCKED 22 / NOT_RUN 4 are confirmed
unresolved (user decision, cycle 3) and not re-investigated. User instructions: do not widen the scope; re-run every
case except performance / endurance (IT-109〜IT-118), which reuse round 8.

## Impact of the Production Code change (identified before the run)

Changed files (mtime 2026-12-15 09:44〜09:47, after round 9): app/web/templates/web/base.html, products.html,
_category_tree.html (new), app/web/static/web/app.js, style.css, app/web/context_processors.py, app/config/settings.py,
app/web/views/account.py (extend_session), app/web/views/catalog.py (_category_nodes), app/web/urls.py
(session/extend). Integration test files unchanged since round 9 at that time. Source fingerprint
c394e50f… → 091b6e1f….

| class | cases | why |
|---|---|---|
| A1 direct: target of the fix | IT-155 | 2.2.1 (10 logged-in screens) and 1.3.1 (SCR-001) re-judgement, full level A checklist on all 14 screens |
| A2 direct: browser runs the changed base.html / app.js / CSS on screens | IT-004, IT-059, IT-060, IT-061, IT-062, IT-063, IT-093, IT-104, IT-105, IT-106, IT-107, IT-108, IT-145, IT-148, IT-153, IT-156 | new hidden warning section and role=status paragraph on every logged-in screen; app.js submit handler (data-session-extend early return) and the 1-second warning timer; CSP connect-src 'self' fetch; sticky warning layout |
| A3 direct: screen HTML / views / session | IT-010, IT-011, IT-012, IT-013, IT-017, IT-027, IT-053, IT-058, IT-064, IT-065, IT-070, IT-076, IT-091, IT-100 | context processor values, products.html / category tree (FR-010 order kept), NFR-SC-09 inactivity with the new endpoint, CSRF / authorisation of screen posts, UI-44 notice |
| A4 direct: source / route / header / log scans | IT-068, IT-069, IT-074, IT-081, IT-086, IT-097, IT-119, IT-120, IT-131, IT-144, IT-147 | new route session/extend, new JS fetch (no external origin), PEP 8 of the changed Python, LOG-01 for web:session-extend, DAST / VUL-01〜13 on the new endpoint |
| B indirect: ENV-01 image rebuilt from the changed source | IT-066, IT-067, IT-071, IT-072, IT-080, IT-094〜IT-099, IT-101〜IT-103, IT-143, IT-154, IT-157, IT-158, IT-159 | same image, behaviour under test not on the changed paths; IT-080 needs VDC-01〜03 re-created for the new fingerprint |
| C not affected (API / service / DB paths unchanged) | remaining AUTOMATABLE cases (IT-001〜003, 005〜009, 014〜016, 018〜026, 028〜052, 054〜057, 073, 075, 077〜079, 082〜085, 087〜090, 092) | re-run anyway as part of the full suite (instruction 2) |
| D performance / endurance | IT-109〜IT-118 | not re-run (user instruction); round 8 results reused. Residual: IT-114 (NFR-PF-03 screen display p95) renders base.html and SCR-001, i.e. changed templates — not measured on the changed source |
| E BLOCKED / NOT_RUN | 26 cases | confirmed unresolved (cycle 3); kept as BLOCKED / NOT_RUN from the plan notes |

## Steps

| time (JST) | step | state |
|---|---|---|
| 2026-12-15 09:57 | read SKILL / snapshot / measurement guides, implementation-result.md 13, round-9 progress / analysis / tools, changed Production Code | done |
| 2026-12-15 09:58 | source fingerprint 091b6e1f… ≠ VDC manifest c394e50f… → IT-080 needs VDC-01〜03 re-created; round-7 backup copied to %LOCALAPPDATA%/mc-it/vdc-round7-c394e50f (kept); prepare_vdc.py started (project mc-it-vdc, 127.0.0.1:18000, log %TEMP%/mc-it-r10/vdc-prepare.log) | running |
| 2026-12-15 10:00 | dev run 1 (not recorded; JUnit execution-logs/round-10-precheck-dev1-junit.xml; -k test_it_155, unchanged test): PASS. Review: the 2.2.1 rule judges conform on any text change between 0:00 and 29:40, the extension itself is not exercised → TEST_ERROR IT-TE-R10-001 (oracle too weak to support the 2.2.1 re-judgement) | done |
| 2026-12-15 10:04 | test fix (test_it_nfr_browser.py: _time_limits, new _extend, _judge 2.2.1 rule): press the warning control 20 s before the limit, check the server answer and that a screen request 31 minutes after the first request is still accepted; the time limit (SCR-004 after 31 minutes without operation) is still checked afterwards. Expected result / plan definition unchanged. ruff check app: All checks passed; ruff format clean | done |
| 2026-12-15 10:05 | dev run 2 (not recorded; round-10-precheck-dev2-junit.xml): IT-155 PASS — 10 screens: warning shown, 「ログインを延長する」 → 204, request at +31 min → 200, then SCR-004 after 31 more minutes and back after login; SCR-001 category list nested ul | done |
| 2026-12-15 10:06 | tools: it155_checklist_report.py takes --round (round 9 output unchanged by default); new round10_analysis.py | done |
| 2026-12-15 10:40 | VDC-01〜03 re-created (2,531 s): orders 110,823 / items 332,469 / payments 120,670 / history 326,575, counts within 12.2; dump sha256 c93a0a9f…, source fingerprint 091b6e1f…; 11 of 64 creation client threads ended by host socket exhaustion (WinError 10048 ×10, 10055 ×2 messages), same pattern as round 7; mc-it-vdc down -v | done |
| 2026-12-15 10:41 | snapshot it-plan-16 (plan unchanged since round 9, sha256 0dd5a441…); formal run execution_round 10: run_integration.py --online-checks --artifacts execution-logs/round-10-artifacts -- --ignore=app/tests/integration/test_it_nfr_perf.py | done |
| 2026-12-15 10:59 | round 10 finished: exit 0, JUnit 126/126 PASS (18:05). All 7 compose projects down -v (0), containers_left []. trace record right after the run (input_fingerprint 52a91644…) | done |
| 2026-12-15 11:00 | archive round-10-junit / execution / trace; it155_checklist_report --round 10: 350 judgements, conform 241, non-conform 0, not applicable 109 (round 9: 230 / 11 / 109); WCAG 2.1 reference 28 / 0 / 42. IT-106 axe wcag2a violations 0 on all screens; no CSP violation / page error in the browser cases; DAST High 0 / Medium 0 (reviewed) | done |
| 2026-12-15 11:00 | round10_analysis: no non-PASS testcase, resolutions IT-DEF-R9-001 / 002; build_evidence --round 10 --reuse-round 8 (IT-109〜IT-118): 159 items, PASS 133 (83.65%), FAIL 0, BLOCKED 22, NOT_RUN 4. R9 defects: rerun target PASS / related PASS (IT-104〜108, 155, 156) / full_suite FAIL (only the 26 confirmed BLOCKED/NOT_RUN) | done |
| 2026-12-15 11:00 | snapshot it-result-10; trace record again (fingerprint unchanged) and --record-test-run --no-write exit 0; completion snapshot 000006 (159 items, 83.65%; first 76 items 76/76; 000001〜000005 and start unchanged) | done |
| 2026-12-15 11:01 | build_reports (error-report: unresolved errors 0, unique defects 20 all resolved), nfr-c10-classification (a 54 / a+c 6 / c 20), validator exit 1 (16 errors, all from the 26 BLOCKED/NOT_RUN), reports rebuilt, validator re-run (same 16) | done |
| 2026-12-15 11:02 | loop-control run-checks it-round10-junit (PASS), it-155-round10 (PASS), it-automation-blocked-round10 (FAIL, 26); retry-ledger not touched; producer-INTEGRATION_TEST.json (COMPLETE_WITH_UNRESOLVED) | done |
| 2026-12-15 11:03 | cleanup: no mc-it container / network / volume (4 pre-existing volumes not ours); %TEMP%/mc-it-r10 deleted; VDC backups kept outside the repository (%LOCALAPPDATA%/mc-it/vdc = 091b6e1f…, vdc-round7-c394e50f = version used by the round-8 performance results) | done |

## Result

- IT-155 PASS: all 14 screens conform to the 25 level A criteria (non-conformities 11 → 0). 2.2.1: warning visible 20 s before the limit on the 10 logged-in screens, 「ログインを延長する」 → 204, request at +31 min → 200, SCR-004 after 31 more minutes without operation and back after login. 1.3.1: SCR-001 category list as nested ul.
- Round 10: 159 planned, PASS 133 (83.65%), FAIL 0, ERROR 0, BLOCKED 22, NOT_RUN 4 (confirmed unresolved, unchanged). Executed in this round 149 (126 JUnit testcases), reused from round 8: IT-109〜IT-118.
- Test change: app/tests/integration/test_it_nfr_browser.py (IT-TE-R10-001, 2.2.1 oracle) — the unit-test execution version recorded as unit-exec-8 may be stale because an integration test file changed.
- Observations: IT-OBS-R10-001 (performance reuse; IT-114 renders changed templates, not measured on the changed source), IT-OBS-R10-002 (VDC re-created), IT-OBS-R10-003 (POST /session/extend not in IT-064's CSRF list; no integration evidence of CSRF rejection for it).
