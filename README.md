# PLE-Apex (`v3.3`)

**PLE-Apex** is an open-source, domain-agnostic autonomous agent harness built for the **Google — Agent Harness on Physical-Engineering's Last Exam (PLE)** competition.

It combines Phase 0 deterministic workspace/MCP reconnaissance, parallel read-only specialist sub-agents (`delegate_subagents`), multimodal CAD/PDF/Office/3D-IFC engineering tooling with offline `RapidOCR`, model-aware cache-preserving context management (`EngineeringMemoryGraph`), `finish=length` anti-overthinking micro-step recovery, and a sandboxed dual-stage verification pipeline (deterministic deliverable/register audit gate + uncontaminated fresh-context red-team verifier).

---

## Repository Layout

| File | Purpose |
|---|---|
| `submission.yaml` | PLEBench submission spec (`model_api: google-cloud/gemini-4-neon`, standard PyPI install) |
| `serve.py` | WebSocket agent server, Worker/Sub-Agent/Verifier orchestration, model-aware compaction & resilience |
| `recon.py` | Phase 0 deterministic filesystem, scanned-PDF (`fitz`/`pdftotext`), toolchain & priority MCP reconnaissance |
| `pareto_ctrl.py` | Fixed-price USD telemetry, peak/adaptive `reasoning_effort` routing, and prompt-cache management |
| `memory_graph.py` | Silent `EngineeringMemoryGraph` tracking active/superseded docs, temporal facts & stale archives across compactions |
| `vision_tools.py` | Multimodal PDF/image rendering, offline `RapidOCR`, PDF vector extraction, Office/DXF/Email & 3D IFC4 clash auditing |
| `audit_tools.py` | Deterministic pre-verification audit gate: target-path, stale-ZIP, XLSX formula, DXF/PDF/IFC & register checks |
| `prompts.py` | Domain-agnostic engineering, 4-point governance/citation gate, benchmark calibration & sandboxed verifier protocols |
| `procedural_graph.py` | Optional stage-transition telemetry (`ENABLE_PROCEDURAL_GRAPH=0` by default) |
| `procedural_graph.json` | Declarative procedural stage definitions |
| `taskbridge.py` | PLEBench WebSocket protocol client (`exec`, `read`, `write`, `http`, cancellation handling) |
| `requirements.txt` | Python dependencies installed into `/opt/harness/venv` (incl. headless OpenCV + offline `RapidOCR`) |
| `artifacts/` | Official `eval/run.py`-exported deliverables for all **29 / 29** public PLE Dev tasks |
| `LICENSE` | Apache License 2.0 |

---

## Dev-Set Provenance & Cross-Model Validation

Per official PLE competition guidelines (Kaggle Discussion #761330):

- **Committed Dev `artifacts/` (29 / 29 tasks):** Exported via official `eval/run.py` and imported via `python -m kit artifacts --from` using **`google-cloud/gemini-4-hydrogen`** (`gpt-6.1-terra` local rubric judge; immutable `v1.17` baseline also tagged at `v1.17-stage1-release`).
  - **29 / 29 Dev tasks usable (`0` zero-score tasks)**
  - **Committed-artifacts Dev Mean:** `0.4846` (avg `USD 4.62`/task, `78.9%` mean KV-cache hit rate)
- **Full 29-Task `PLE-Apex v3.x` Evaluation on Low-Cost `DeepSeek-V4.1-Flash`:**
  - Lifted 29-task DeepSeek Dev performance from `0.221 @ USD 3.00` (best official DeepSeek harness) and `0.331 @ USD 0.58` (`v1.9`) to **`0.404` single-pass / `0.451` best-run @ `~USD 0.95`/task (`96.8%` KV-cache hit rate; `+104%` over official baseline)**, and **`0.495`** across the 26 non-3D-floorplan tasks (`landscape-sheet-revision 0.922`, `emergency-spillway-check 0.892`, `fire-test-validation-memo 0.865`, `solar-supplemental-review 0.779`, `lv-cable-sizing 0.778`, `foundation-strategy 0.609`, `pre-application-capacity-response 0.564`, `footing-settlement-verification 0.516`).
  - Combining `Gemini 4`'s native multimodal 3D/BIM & enterprise MCP capability with `PLE-Apex v3.3`'s document/analytical upgrades yields a **`0.6126` empirically verified 29-task union** targeting Stage 2 **`google-cloud/gemini-4-neon`**.

---

## Reproducibility & Verification

From the official PLEBench submission kit repository:

```bash
# 1. Validate submission.yaml & dev-set artifacts (no Docker required)
uv run python -m kit validate /path/to/ple-apex
uv run python -m kit artifacts /path/to/ple-apex

# 2. Full build, live model check, smoke task, MCP task, cancel test & artifact review
uv run python -m kit check /path/to/ple-apex --env-file /path/to/local.env --cancel-test

# 3. Re-grade committed artifacts locally (optional)
uv run python eval/run.py --artifacts /path/to/ple-apex
```

---

## License

Licensed under the [Apache License 2.0](LICENSE). Zero API keys or task-specific branching are contained in this repository.
