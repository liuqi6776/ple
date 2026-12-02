# PLE-Apex (`v1.17`)

**PLE-Apex** is an open-source, domain-agnostic autonomous agent harness built for the **Google — Agent Harness on Physical-Engineering's Last Exam (PLE)** competition.

It pairs deterministic pre-execution reconnaissance, multimodal CAD/PDF/Office/3D-IFC engineering tooling, phase-aware Pareto effort & KV-cache control, anti-spiral context compaction, and a dual-stage verification pipeline (deterministic structural/deliverable audit gate + fresh-context adversarial red-team verifier).

---

## Repository Layout

| File | Purpose |
|---|---|
| `submission.yaml` | PLEBench submission spec (`model_api: google-cloud/gemini-4-neon`, standard PyPI install) |
| `serve.py` | WebSocket agent server, phase orchestration, Worker/Verifier loops, retry resilience & anti-spiral compaction |
| `recon.py` | Phase 0 deterministic filesystem, toolchain, and priority MCP reconnaissance |
| `pareto_ctrl.py` | Fixed-price USD telemetry, phase-aware `reasoning_effort` routing, and Claude/Gemini prompt-cache management |
| `vision_tools.py` | Multimodal PDF/image rendering, Office/DXF/Email extraction, and 3D IFC4 semantic/geometry/clash auditing |
| `audit_tools.py` | Deterministic pre-verification audit gate: target-path extraction, recursive ZIP/XLSX/DXF/PDF/IFC & constraint-register checks |
| `prompts.py` | Domain-agnostic engineering, compliance-register, counter-factual analysis, and adversarial verifier protocols |
| `taskbridge.py` | PLEBench WebSocket protocol client (`exec`, `read`, `write`, `http`, cancellation handling) |
| `requirements.txt` | Python dependencies installed into `/opt/harness/venv` |
| `artifacts/` | Official `eval/run.py`-exported deliverables for all **29 / 29** public PLE Dev tasks |
| `LICENSE` | Apache License 2.0 |

---

## Dev-Set Provenance & Stage 2 Configuration

Per official PLE competition guidelines (Kaggle Discussion #761330):

- **Committed Dev `artifacts/` (29 / 29 tasks):** Exported via official `eval/run.py` and imported via `python -m kit artifacts --from` using **`google-cloud/gemini-4-hydrogen`** (`gpt-6.1-terra` local rubric judge).
  - **29 / 29 Dev tasks usable (`0` zero-score tasks)**
  - **Committed-artifacts Dev Mean:** `0.4846` (avg `USD 4.62`/task, `78.9%` mean KV-cache hit rate)
  - **Cross-model validation:** Also evaluated across all 29 Dev tasks on `DeepSeek-V4.1-Flash` (`0.3314` @ `USD 0.58`/task vs. best official DeepSeek Dev harness `0.221` @ `USD 3.00`), plus controlled ablations on `gpt-6.1-terra` (`0.167 -> 0.638` across 6 tasks) and `gpt-6-luna`.
- **Stage 2 Target (`submission.yaml`):** `google-cloud/gemini-4-neon` (same Google Gemini 4 OpenAI Chat Completions API format, `low`/`medium`/`high` `reasoning_effort`, and automatic prefix caching; verified end-to-end with `python -m kit check --cancel-test`).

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
