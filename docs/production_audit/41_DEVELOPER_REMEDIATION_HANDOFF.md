# IndusOpticAI — developer remediation handoff

**Purpose:** implement outstanding production requirements and defects in the developer-owned branch. This document is standalone. It describes required observable behavior and acceptance evidence; the developer chooses the smallest maintainable implementation consistent with the existing Python, multiprocessing and Node application. Do not rewrite the runtime or count future behavior as already implemented.

**Reviewed source checkpoint:** 6f5e1ae77060d5751003431581180a2eed2f122c (developer change 057b8cc5d9a56e09b9a2f6a2fb4f4577ca3967ae). **Source ownership:** existing developer performs all production source changes. Audit workstream will independently review future commits; no production fix is included here.

**Authority:** This is the authoritative current developer implementation plan. Earlier remediation sequences in documents 23 and 37 are historical and superseded by this plan. Owner-approved decisions D01–D05 in document 40 remain binding.

Work-item fields identify related findings/requirements, priority, observed behavior/evidence, required behavior, approach, affected components/contracts, dependencies/configuration, developer tests, independent acceptance, owner/hardware inputs and exclusions. W-08 adds fields 13–14 to distinguish compatibility constraints and exclusions. Compatibility constraints below apply to every item; item-specific exceptions are also stated in the work item.

## Compatibility constraints applying to all work items

- Preserve the existing multiprocessing design, single-application deployment and currently supported post-pack behavior unless a regression test demonstrates otherwise.
- Keep current-release operation standalone. No MQTT client/broker, microservices, database, generic business-rule language, dynamic plugin framework, dependency replacement or full rewrite.
- Preserve model-specific inference decoding; do not assume a universal tensor contract. Keep pre-pack mechanical-batch processing separate where semantics differ; do not invent continuous-stream segmentation.
- Keep business decisions independent of output delivery and do not equate software acknowledgment with electrical verification.
- The developer chooses internal structure where this handoff specifies observable behavior and acceptance criteria. Do not change product policy or electrical assumptions without owner input.

## Constraints for every work item

- Preserve the existing multiprocessing architecture and standalone product.
- Keep the business decision independent from output transport and physical actuation.
- Continue vision while serial is unavailable; output handling must not block inference/counting.
- Preserve current post-pack behavior where its tests pass. Do not alter tracking algorithms without labeled evidence.
- Pre-pack units are mechanically separated. Do not add arbitrary continuous-stream segmentation.
- One installation selects one model and one supported profile. Use model-specific decode adapters; do not assume common tensor contracts.
- No database, MQTT, broker, microservices, universal rule language or dynamic plugin system.
- User uploads have separate retention requirements; never delete models/reference media during cleanup.
- Before coding, recheck branch/HEAD/status/local divergence and report active files. Keep source changes independently reviewable. Push implementation commits to the developer-owned branch; do not integrate them into audit/main branches.

## Step 0 — required developer onboarding (before implementation)

1. Commit existing development work, or otherwise preserve it safely, before importing audit documents. Do not overwrite local changes.
2. Fetch current remote references, verify the working branch is `dev`, and record its exact source HEAD and divergence from `origin/dev`.
3. Obtain the owner-published handoff commit or tag. Pin that immutable checkpoint; do not use a moving branch name as the import source.
4. Read `44_DEVELOPER_ONBOARDING_AND_DOCUMENT_MANIFEST.md`. Check all listed target paths for local tracked or untracked modifications. If any conflict, preserve the work and coordinate before importing.
5. Selectively import only the documents listed in the manifest from the pinned handoff commit. Do not merge `production-baseline-testing` into `dev`; do not import `tests/qualification/` or its independent qualification implementation.
6. Review the product requirements (16), owner decisions (40), common-runtime direction (25), findings (08), and assigned work items/acceptance criteria (41 and 42), using the manifest's reading order.
7. Report any conflicts, ambiguities, or implementation changes already made since reviewed developer checkpoint `057b8cc5d9a56e09b9a2f6a2fb4f4577ca3967ae`.
8. Acknowledge the eight work-item IDs, the order below, dependencies, exclusions, and any proposed changes to that order before coding. W-03 may proceed independently where practical; W-08 evidence gathering may proceed in parallel.

## Work packages

### W-01 — Correlated business decisions and output results

1. **Related:** F-011; D01; D02; D04.
2. **Priority/severity:** P0 / Medium confirmed reporting defect.
3. **Observed:** rk_count.py:490-504 calls out.send_result(), stores returned ok/reject intent as pulse, then flushes CSV/emits bag. packet_counter/rs232.py:215-218 returns immediately after enqueue. :188-194 counts a cut pulse as sent and logs it. ui/server.js:284-292 updates totals from ev.pulse. Queue acceptance, attempted operation, completed operation and electrical state are conflated or absent.
4. **Reproduction/evidence:** Final round-2 independent test suite reproduces success-shaped intent before a simulated output failure. Cut pulse test observes both cut==1 and sent==1/send log. Previous test test_enqueue_ack_is_not_operation_ack; see 39_AUDIT_ROUND_2_QUALIFICATION_RESULTS.md.
5. **Required behavior:** Each business decision has a unique ID (session-scoped or globally unique with session identity). The correlated output request separately exposes accepted/rejected-at-queue, attempt, software operation complete, failed, expired, canceled, or uncertain/partial. CSV, JSON events and UI preserve inspection verdict even if output fails, and show output state separately. Software call completion must never claim electrical verification.
6. **Recommended approach:** define small immutable decision and output-result records at the current postprocessor/serial boundary; publish asynchronous completion events carrying decision ID. Make totals count business statuses independently of output outcomes. Keep the existing control-line driver as the transport.
7. **Affected components/contracts:** rk_count.py, packet_counter/rs232.py, ui/server.js, ui/public/index.html, CSV/event schema and tests. Coordinate schema changes across UI parser, reports and compatibility with existing CSV consumers.
8. **Dependencies/config:** W-02 uses the output request ID/expiry and should agree on its result state names. No electrical parameter is inferred here.
9. **Developer tests:** enqueue acceptance vs asynchronous failure; successful operation; cut/uncertain operation; per-ID correlation under interleaved decisions; CSV and SSE/UI rendering; count totals unchanged by output failure; no event reports electrical verification.
10. **Independent acceptance:** inject failure after enqueue and confirm the business verdict stays stable while the correlated output result is failed/uncertain; IDs match across request, callback, CSV and UI; cut is not counted as confirmed complete. Exercise two pending decisions and out-of-order callback delivery.
11. **Inputs/hardware:** no hardware required for software contract; physical signal is separately HIL-qualified under W-08. Owner approval of final state labels may be requested.
12. **Exclusions:** do not block vision on output result; do not add persistent DB; do not claim physical line state from PySerial return.

### W-02 — Bounded serial delivery, expiry and safe retry

1. **Related:** F-012 and primary ownership of F-023; D01/D02; depends on W-01 result correlation. W-03 must integrate-verify bounded shutdown and worker cleanup across this serial lifecycle.
2. **Priority/severity:** P0 / Medium functional reliability requirement; risk increases for a future reject actuator.
3. **Observed:** rs232.py:72 creates unbounded queue.Queue(). Worker :182-209 tries the first operation before checking age, so a queued request can be sent stale behind a long pulse. The expiry check is only on retry after "not sent" (:200-207). A setter exception after possible line transition remains "not sent" (:166-180) and is retryable. close() appends sentinel behind queued work and joins (:220-225).
4. **Reproduction/evidence:** Existing independent stale-queue test observes a second request attempted after its retry window. Round-2 probes verify q.maxsize == 0 and simulate a line state change followed by setter exception classified retryable. Developer simulated serial tests prove current reopen behavior, not policy compliance.
5. **Required behavior:** bounded queue; request carries decision ID and configured per-installation validity deadline; check expiry before every initial/retry transmission; never replay expired work. Reject at queue admission when full and report it. Only retry a request known not to have started; uncertain/partial operations must not be blindly replayed. Reconnect without new inspection, keep vision running, report serial/signaling availability, and bound/cancel output work at shutdown.
6. **Recommended approach:** retain one serial worker/watcher. Use monotonic absolute deadlines, bounded admission and explicit per-request states. Distinguish definitely-not-started from possibly-started failures. Reconnect can retry only still-valid, definitely-not-started requests. Do not repeat an operation after an uncertain line transition.
7. **Affected components/contracts:** packet_counter/rs232.py, CLI/config parsing in rk_count.py, W-01 event/status contract, UI health rendering and tests.
8. **Configuration/dependencies:** validity period per installation/output profile; queue size and pulse timing configurable as needed. Existing global --pulse-retry-s 3 is not accepted as universal. Implement and software-test the configurable deadline contract without waiting for hardware; the approved installation value, output-specific policy and safe electrical states are required for deployment acceptance, not for hardware-independent implementation.
9. **Developer tests:** full bounded queue; enqueue rejection; request expires before first attempt; expires while waiting; reconnect within deadline/no new bag; expired request never transmits; repeated disconnect; ambiguous active setter failure is not retried; operation completion/failure event; shutdown with pending/current request within declared bound.
10. **Independent acceptance:** fake monotonic clock and simulated serial; inspect every attempt and state transition. Assert no expired attempt and no replay after possible actuation. Show queue depth never exceeds configured maximum and vision worker continues during port loss.
11. **Inputs/hardware:** owner selects deadlines per installation and confirms lamp/buzzer vs future actuator delivery policy. HIL required later for actual polarity/timing/adapter behavior.
12. **Exclusions:** do not blindly replay pulses; no automatic virtual-line fallback; no new broker; no assumption a retry duration meets <50 ms.

### W-03 — Complete pipeline supervision and bounded shutdown

1. **Related:** F-017; D03. Verify integration with W-02's bounded serial shutdown/cancellation contract (F-023); W-02 is the primary implementation owner for F-023.
2. **Priority/severity:** P0 / High reliability defect, partially corrected.
3. **Observed:** child-exit paths terminate peers but do not join them before returning (rk_count.py:677-705). Parent inference exceptions are not caught as structured failure. finally closes/unlinks SHM, but queue lifecycle and peer shutdown are not explicit on every path.
4. **Reproduction/evidence:** Round-2 isolated actual-main tests: reader exit 17 and post exit 23 return code 5 and structured event; decoder error after one frame returns code 6; SHM is unlinked. Reader/post peer and parent inference peer are alive immediately before helper interpreter shutdown; parent inference error is an uncaught RuntimeError. See tests/qualification/evidence_round2.
5. **Required behavior:** bounded, structured reader, inference, postprocessor and decoder failure reporting; terminate and join all peer workers before return; release detector, SHM and queue resources in normal, exception, SIGTERM and child-death paths; deterministic exit code/health state; bounded shutdown.
6. **Recommended approach:** retain current process model and timed qget/qput. Use one cleanup path that terminates live peers, joins with a finite timeout, escalates only after timeout, closes/cancels queues safely and reports cleanup failure. Catch inference and parent exceptions, emit one structured error, return documented nonzero code. Preserve code 6 decoder-error behavior already verified.
7. **Affected components/contracts:** rk_count.py; test helper under tests/qualification/helpers; UI may map exit statuses but should not treat code 6 as normal completion.
8. **Dependencies:** none on new framework. W-01 output cancellation may need a defined shutdown transition.
9. **Developer tests:** inject reader/post exit, parent inference throw, decoder failure after frames, SIGTERM at queue wait and pending output; assert event schema, exit code, all PIDs joined/dead before parent return, SHM absent, queues/FDs closed, bounded elapsed time.
10. **Independent acceptance:** reuse test_independent.py actual rk_count.main() harness; no recreated supervisor. Update expected peer-liveness assertion to require no peer remains before helper exits; capture exit/resource evidence.
11. **Inputs/hardware:** software-only. Target load soak remains W-08.
12. **Exclusions:** no multiprocessing framework replacement; no automatic retry/reclassification policy without W-05.

### W-04 — Do not silently discard a plausible unit with insufficient evidence

1. **Related:** new F-022; D01 and current requirement that uncertain counts reject.
2. **Priority/severity:** P0 / High confirmed counting defect.
3. **Observed:** packet_counter/counter.py:301-305 ignores a track when len(counts) < min_frames, the track vanished and was_full was true. That bypasses CHECK. The later never-fully-visible branch (:315-323) excludes tracks that have a counts entry.
4. **Reproduction/evidence:** tests/qualification/test_round2.py::test_valid_unit_with_only_one_full_frame_is_ignored_instead_of_check: 30 detections form a plausible full bag for one frame; after track expiry, no decision is returned and an ignored-fragment record is created.
5. **Required behavior:** a plausible inspection unit that lacks enough count evidence ends with one uncertain/CHECK decision, never silent discard. Continue to ignore only evidence-supported non-unit fragments/noise; retain exactly-once finalization.
6. **Recommended approach:** distinguish "not a unit" from "unit with insufficient evidence" using supported unit-level evidence (track duration, packet count, grouping and approved geometry). Do not convert every stray group into a rejection; preserve min_packets filtering and current algorithm where valid.
7. **Affected components/contracts:** packet_counter/counter.py, result reason/status fields, rk_count.py output decision and tests.
8. **Dependencies/config:** approved operating geometry/thresholds and unit identity labels improve calibration; core regression can be tested synthetically now.
9. **Developer tests:** exact reproducer; fragment/noise negative control; partially seen then lost; one/two detections missing; duplicate detections; no duplicate finalization; multiple units.
10. **Independent acceptance:** valid unit fixture gets exactly one CHECK/reject when evidence is insufficient; noise control remains ignored; no unit disappears without an explicit terminal state.
11. **Inputs/hardware:** no hardware for the reproducer. Production thresholds require pre/post footage and ground truth.
12. **Exclusions:** no broad tracker rewrite; no arbitrary stream segmentation; no claim of accuracy from nine-bag fixture.

### W-05 — New-session restart boundary and in-flight inspection policy

1. **Related:** F-021; D04; W-01 decision/session ID.
2. **Priority/severity:** P1 / High suspected identity risk requiring qualification.
3. **Observed:** UI persists active stream options and automatically starts a new run at service boot (ui/server.js:518-540). startRun() creates new CSV/log, resets bag ID and counter options (:220-249); tracker state itself is not restored. A bag partly in view after restart is re-seen by fresh tracker and can accrue new votes.
4. **Evidence:** source review; Stage 3A identity probe showed track IDs are not physical IDs. No labeled restart-boundary footage exists.
5. **Required behavior:** every full restart creates an explicitly distinct inspection session. No stale track state is restored. Partially processed units stay uncertain until approved fresh-evidence threshold is met. Verify no duplicate or missed physical-unit decision across shutdown/restart.
6. **Recommended approach:** expose a new session ID in decisions/output records and reset ephemeral state. Do not add a DB. Decide whether automatic stream reconnect after boot is allowed as a new session, and how partially visible units are held/marked uncertain.
7. **Affected components/contracts:** ui/server.js, rk_count.py, counting decision metadata, CSV/SSE and tests.
8. **Dependencies:** W-01 session/decision IDs; W-04 uncertainty handling; owner defines fresh-evidence threshold and resume policy.
9. **Developer tests:** inject service restart at entry/full/exit, retain same synthetic physical ID, verify session changes and no prior tracker state; assert uncertain or wait until fresh evidence; check previous session outputs not duplicated.
10. **Independent acceptance:** replay labeled restart sequences and compare one physical unit to all emitted decisions across both sessions; include missing frames and pending output.
11. **Inputs/hardware:** controlled video needed for physical identity. Board reboot test later.
12. **Exclusions:** no stale tracker persistence; no mandatory DB; no assumption IDs alone establish physical-unit identity.

### W-06 — Operational log/CSV retention and disk budget

1. **Related:** F-020; D05.
2. **Priority/severity:** P1 / Medium required operational enhancement.
3. **Observed:** ui/server.js:21,83-90,227-236 writes timestamped CSV/log files; uploads persist in uploads. No startup/periodic retention or 500 MB budget cleanup exists. Log writes swallow disk errors at :89.
4. **Evidence:** static source inspection; existing round 2 assets unchanged. No dynamic retention test exists.
5. **Required behavior:** operational log and inspection CSV defaults: seven days, combined 500 MB; cleanup at startup and periodically; exclude active files; never delete sample/reference videos or models. Surface cleanup/disk-full health. User upload retention remains separately configurable/owner-defined.
6. **Recommended approach:** small file-based cleanup utility with explicit allowed directories/extensions, active-path exclusion and deterministic age/size ordering. Ensure budget accounting is combined for logs+CSVs, not per folder.
7. **Affected components/contracts:** ui/server.js or small local helper, install config/docs and tests.
8. **Dependencies/config:** D05 defaults; upload policy remains TBD and must not inherit log policy implicitly.
9. **Developer tests:** temporary directory; age cutoff, size budget, active-file exclusion, startup and periodic pass, reference/model protection, upload exclusion, disk error reporting, concurrent write safety.
10. **Independent acceptance:** synthetic files crossing 7 days/500 MB produce deterministic cleanup; active CSV/log survives; models and reference videos hashes remain unchanged.
11. **Inputs/hardware:** no hardware; target storage soak confirms actual write volume.
12. **Exclusions:** no database, retention daemon/service or deletion of uploaded media before separate policy.

### W-07 — Minimal validated installation profile and pre/post trigger support

1. **Related:** F-013, F-014; current product requirements; D01/D02 configuration.
2. **Priority/severity:** P1 / High current-release functional gap.
3. **Observed:** current rk_count.py CLI and UI expose expected quantity/model/source and serial values but no validated installation mode/profile; packet_counter/rs232.py:39,142-154 maps DCD but production runner does not consume it. Current counter implements post-pack spatial bags only.
4. **Evidence:** prior Stage 2 architecture audit; focused current source review confirms no new profile or trigger path in 057b8cc.
5. **Required behavior:** support post-pack bags and pre-pack mechanically separated batches; one configured mode per installation; expected quantity/model/backend/camera/preprocess/ROI/processing/trigger/output/serial/validity values validated before hardware opens. Physical DCD event is separately selected from virtual line. Batch event association must not assume every beam interruption means a full batch.
6. **Recommended approach:** small versioned local config (stdlib format acceptable), typed validation, explicit supported combination matrix and small processor/trigger contracts; keep existing post-pack path as first profile and add a narrow pre-pack batch processor only after owner footage/sensor semantics. Preserve model-specific decode and normalized detections. No dynamic plugin loader.
7. **Affected components/contracts:** rk_count.py, packet_counter/counter.py, packet_counter/rs232.py, ui/server.js, local config/deployment docs and tests.
8. **Dependencies:** owner mode/trigger matrix, expected values, sensor edge/debounce/polarity, W-01/02 event interfaces.
9. **Developer tests:** schema/default/invalid-value tests; profile selects one model; mode/trigger rejection; virtual trigger preserved; simulated DCD events associated to units; pre-pack separated batch fixtures; post-pack regression unchanged.
10. **Independent acceptance:** config-only installation switch, invalid profiles fail before source/model/serial allocation, supported pre/post decisions match labels, DCD event does not block inference and identifies correct unit.
11. **Inputs/hardware:** pre-pack video/labels and owner sensor semantics; electrical DCD validation on target.
12. **Exclusions:** no arbitrary continuous-flow segmentation; no future sugar/truck implementation; no generic business-rule engine.

### W-08 — Evidence and production qualification package

1. **Related:** F-003–F-008, F-010, F-015, F-016 and F-019; D01–D05. F-005 dependency reproducibility and F-010 benchmark disposition are explicitly assigned here. F-015 is evidence-based tracking qualification only; it does not authorize a tracker rewrite. F-021 remains owned by W-05.
2. **Priority/severity:** P1 qualification and evidence package; individual finding severities remain in the cumulative register.
3. **Observed:** no matching PC model, pre-pack clip, unit ground truth, reproducible RKNN conversion record, complete supported-workflow dependency inventory, actual deployed interpreter/runtime inventory, electrical trace or approved accuracy/latency threshold. F-010 identifies unsupported benchmark formats whose metrics cannot be trusted.
4. **Evidence:** inventory in `22_REFERENCE_ASSET_INVENTORY.md`, asset/replay report 35, and current round-2 review 38. No model/video provenance claim is upgraded without artifact evidence.
5. **Required developer implementation — reproducibility and utility:** document and make dependency inputs reproducible for each workflow the developer continues to support (F-005), separating PC, training, conversion and board runtime. The RK benchmark (`rknn_bench.py`) remains a supported qualification utility for this handoff: correct and validate its one/three-output raw YOLOX and rectangular-input handling (F-010) against controlled artifacts before relying on its metrics. If the developer instead retires the utility from supported qualification, mark it deferred in release/deployment documentation and explicitly prohibit reliance on its unsupported metrics; do not silently present those metrics as valid.
6. **Required evidence collection:** obtain the production model's matching source checkpoint, conversion/calibration provenance and tensor contract; compatible PC model; labeled pre/post clips with physical-unit IDs and expected counts; deployed board commit/interpreter/runtime inventory; raw historical accuracy/performance evidence and approved criteria. F-015 qualification must use labeled physical identities across occlusion, track splits/merges, stop/restart and multiple units. A change to the tracker is a separate developer proposal only if evidence demonstrates a defect.
7. **Recommended approach:** separate developer-owned implementation work (manifest/lock or equivalent workflow records; benchmark fix and controlled validation if retained) from evidence gathering (model, media, runtime and historic claims). Keep artifact hashes and commands with each record. Run offline PC/replay qualification when compatible assets exist; run NPU, decoder, serial-electrical, sensor, latency, thermal/resource and soak qualification on target as separate evidence.
8. **Affected components/interfaces:** dependency manifests and workflow documentation; `rknn_bench.py` and its fixtures if the utility remains supported; model release artifacts, target deployment inventory and qualification records. Do not alter the production decoder based on F-010.
9. **Dependencies/configuration:** developer identifies supported workflows and reports any proposed utility retirement; owner supplies missing artifacts and acceptance thresholds/measurement boundary. Stage 3C depends on target availability. Evidence gathering may proceed in parallel with W-01–W-07.
10. **Developer tests/evidence:** dependency consistency/install reproduction for each supported workflow; benchmark fixtures covering raw 1/3/9 output and rectangular input when retained; artifact hashes, conversion/tool versions, PC parity, target package inventory and raw logs.
11. **Independent acceptance:** independently reproduce supported dependency environments and benchmark outputs from pinned artifacts; replay labeled sequences and compare physical-unit results; on hardware verify NPU/media/electrical/performance evidence against approved criteria. No general accuracy conclusion from the nine-bag fixture.
12. **Inputs/hardware:** model/checkpoint/conversion artifacts, PC model, pre/post footage/ground truth, supported workflow decisions and approved thresholds from owner/developer. Physical RK3566 and safe isolated wiring are required only for Stage 3C.
13. **Compatibility:** no model format/contract is assumed universal; preserve standalone deployment and separate model-specific decode. No required database, MQTT, broker or new service infrastructure.
14. **Exclusions:** no download, training, conversion or hardware access by the audit workstream without separate authorization; no tracker rewrite without evidence and separate approval; MQTT remains deferred.

## Developer completion report required for every work item

Before requesting independent review, provide: work item ID; implementing commit hash; changed files; implementation summary; tests added/updated; exact test commands/results; known limitations; config/deployment changes; hardware evidence where applicable. Push commits to the developer-owned branch. A developer completion report is not independent acceptance.

## Recommended order

1. W-04 — counting uncertainty handling.
2. W-01 — decision and output result correlation.
3. W-02 — serial delivery and recovery; primary owner of F-023. Requires W-01 correlation and installation validity policy.
4. W-03 — pipeline supervision; may proceed independently where practical and verifies W-02 shutdown integration.
5. W-06 — operational storage retention.
6. W-05 — restart boundaries.
7. W-07 — installation profiles and pre/post-packing.
8. W-08 — evidence and production qualification. Evidence collection may proceed in parallel; hardware-independent corrections above are not gated on board availability.

## Deferred / excluded

MQTT, central analytics service, broker, network buffer, sugar-bag profile and truck-loading profile are future release only. No database, microservices, algorithm rewrite or changes to dependency manifests are requested absent separate evidence and approval.
