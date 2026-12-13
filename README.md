# PLE-Apex v4.4 RC3

PLE-Apex solves physical engineering tasks using an isolated worker, specialist inspectors, a deterministic audit and a separate engineering reviewer. The candidate targets Gemini 4 Neon. No new Neon score or live cost is claimed for this revision.

## RC3 drawing and delivery checks

- The image queue submits up to four frames per turn. Text-only endpoints need usable extracted evidence. An undelivered frame earns no visual read credit. OCR caches include pixel content.
- The file audit tests a changed, explicitly required IFC generator with its specified output argument in a temporary directory. The interpreter runs in the task container. This check expects a standalone generator. It skips speculative CLI discovery and never substitutes a different model. An audit timeout (35 seconds) leaves execution unverified.
- The worker and auditor share world-coordinate checks. Exact boxes and an interior-ball test for closed convex meshes can establish hard overlaps. Unsupported contacts remain open questions. The service graph uses 45 mm bounding-box proximity as a diagnostic. It cannot prove connected ports, endpoint coverage or code compliance. Pass the brief's overlap tolerance separately from any clearance margin.
- For supported tables the audit compares detail and total counts, condition keys, purchase coverage and line extensions. Multiplicities, conversions and narrative totals need source review.

## Existing review and rollback mechanisms

- For eligible tasks a source-only reviewer examines the brief and original evidence before the worker starts. It has read and inspection tools and a limited scalar calculator. It has no shell, write tools or worker state. Its expectations are withheld from the worker until the independent comparison. The verifier checks each expectation against the actual deliverable. Unsupported or missing checks receive no convergence credit.
- The optional evidence ledger in `update_contract` connects a requirement to its governing source, method, result and artifact location. Entries remain claims for review. Search results do not count as opening a document. A successful application write requires an affirmative receipt. Matching readback uses resource identity. Unrecognized shell access and opaque application responses may be undercounted.
- The deterministic audit runs separately from the numeric scan. The latter reports complete, unknown or not applicable. Missing coverage, worse violations and new bound violations can veto a repair. Statistical tails and inferred equations guide review. A clean scan only concerns the supported quantities it actually measured.
- Two rotating archives retain audited local files and top-level generator scripts from `/tmp/ple_work`. A manifest and hashes protect promotion and restoration. The host restores the matching contract and answer. External app actions cannot be undone. A restore stages files, then replaces each and attempts to undo exceptions. A process kill during replacement can still interrupt a multi-file restore.
- Interrupted specialist batches keep completed reports and retry only missing ones once when time permits.

## What the numeric gate preserves

For a table with one supported, unambiguous ID column, the gate compares each previously measured (ID, column) pair. It checks the direction and severity of hard violations separately from column-level events. This allows harmless sorting and new valid assets, while rejecting a repair that transfers a violation or drops a prior measurement. IDs are trimmed, case-sensitive strings. A legitimate change of identity can be vetoed. Ambiguous schedules fall back to column checks when no earlier keyed evidence exists. A keyed table losing its unique identifiers loses coverage.

The scan shares repeated ID groups across columns. It reports an incomplete result beyond 128 keyed series, 1,500 IDs summed across distinct groups, or 500 per-asset violations. The built-in bounds are engineering heuristics. Conformance with them cannot establish project-specific compliance. Hard checks protect candidate replacement whenever a prior checkpoint is available.

## Defaults

| Setting | Value | Effect |
|---|---|---|
| PROMPT_PROFILE | full | Use lite to test the short worker prompt with domain checks selected by the brief. |
| ENABLE_BLIND_PROBE | 1 | With verification enabled, use at most 6 turns by default, a quarter of the initial verifier turns and at most 240 seconds or 6% of usable time, whichever limit is reached first. Deduct observed probe calls from the first verifier allocation. |
| ENABLE_ONTOLOGY_GRAPH | 1 | Numerical checks and corroboration. |
| ENABLE_PRUNER | 1 | Protect checked numeric coverage and constraint identities independently of policy inference. File integrity checks stay on when this is disabled. |
| ENABLE_RL_POLICY / RL_SHADOW | 1 / 1 | Log recommended actions without applying their turn limits, editing instructions or referee thresholds. |
| ENABLE_ONLINE_RL | 0 | Enable only with active policy and shadow off. Positive reward requires an observed reduction in comparable hard defects. |

The checkpoint budget is 250 MiB per slot. A numeric scan marks partial inputs unknown when it reaches limits such as 25 candidate files, 500 table rows, 20 MB per inspected member or 100 MB combined. Unsupported formats still go through applicable deterministic and specialist inspections.

## Repository Layout

| File | Purpose |
|---|---|
| `submission.yaml` | PLEBench submission spec (`model_api: google-cloud/gemini-4-neon`, standard PyPI install) |
| `review.py` | Probe eligibility, arithmetic, claim merge and comparison parsing |
| `tool_evidence.py` | Positive source evidence, write receipts and readback matching |
| `serve.py` | WebSocket agent server, Worker/Sub-Agent/Verifier/Referee orchestration, compaction & resilience |
| `recon.py` | Phase 0 deterministic filesystem, `templates/` & `task.md` schema, scanned-PDF, toolchain & MCP reconnaissance |
| `pareto_ctrl.py` | Fixed-price USD telemetry, peak/adaptive `reasoning_effort` routing, and prompt-cache management |
| `memory_graph.py` | Silent `EngineeringMemoryGraph` with ETAS multi-generation override cascade & `NESTORE` foreshock escalation guard |
| `ontology_graph.py` | Beyond-Graph Ontology: 14 physical priors, modality-grouped Cellular Sheaf coboundary, Algebraic conservation laws, Polytope slack-spectrum & `Referee` |
| `rl_policy.py` | Offline Pessimistic Contextual RL (`A_LCB`) + `C3a` OOD Fallback Gate + `RRSI` Temporal Annealing & $L_1$ Pruner + Sherman-Morrison Bandit |
| `vision_tools.py` | Multimodal PDF/PNG, `RapidOCR`, 2D `DXF` schematic graph, and IFC geometry, service proximity and `PLD/LCD` percolation |
| `ifc_spatial.py` | Shared mesh checks for both IFC entry points |
| `schedule_checks.py` | Bounded cross-table reconciliation in delivery packages |
| `audit_tools.py` | Deterministic pre-verification audit gate: target-path, stale-ZIP, template schema, table purity, XLSX formula & register checks |
| `prompts.py` | Domain-agnostic engineering, 4-point governance/citation gate, benchmark calibration & sandboxed verifier/referee protocols |
| `procedural_graph.py` | Optional stage-transition telemetry (`ENABLE_PROCEDURAL_GRAPH=0` by default) |
| `procedural_graph.json` | Declarative procedural stage definitions |
| `taskbridge.py` | PLEBench WebSocket protocol client (`exec`, `read`, `write`, `http`, cancellation handling) |
| `requirements.txt` | Python dependencies installed into `/opt/harness/venv` (incl. headless OpenCV + offline `RapidOCR`) |
| `LICENSE` | Apache License 2.0 |

---

## Measurement status

The earlier Hydrogen artifact export averaged 0.4846. Historical DeepSeek runs assembled by taking each task's best score averaged 0.4542. Selecting the higher historical model score separately for each task yields 0.6138 in hindsight. These mixed-version statistics do not measure this revision or predict its Neon score.

Two constructed tests use the production scanner and first-round rollback decision. RC2 matched 13/13 regression labels and 64/64 additional stress-case labels. These targeted CSV edits cannot estimate benchmark performance. The development workspace stores evaluation code, frozen v4.1 sources and test plans outside the submission directory. Only this directory belongs in the harness build. Supply the separately exported dev artifacts for artifact validation. The Vertex runner defaults to an offline plan. It starts a live evaluation only with an explicit `--run`.

## License

Apache License 2.0. See [LICENSE](LICENSE).
