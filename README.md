# PLE-Apex (`v4.1`)

**PLE-Apex** is an open-source, domain-agnostic autonomous agent harness built for the **Google — Agent Harness on Physical-Engineering's Last Exam (PLE)** competition.

It combines Phase 0 deterministic workspace/template/MCP reconnaissance (`350`-file active corpus cap covering `.dwg`, `.FCStd`, `.html`, `.cc`, `.ifc`, `.dxf`, `.xlsx`, `.pdf`), parallel read-only specialist sub-agents (`delegate_subagents`), **3D MOF-inspired `cKDTree` surface-mesh clash filtering, MEP `connected_components`/coordination-degree auditing, `scipy.ndimage` 3D percolation `PLD/LCD` corridor solvers, and 2D CAD `DXF` schematic graph reconstruction** with offline `RapidOCR`, model-aware 1500s/1800s silent-thinking stream resilience, **Seismic ETAS multi-generation cascade & `NESTORE` foreshock escalation guards** (`EngineeringMemoryGraph`), a **Beyond-Graph Ontology & Population-Rarity Cybernetic Verification Pipeline** (`ontology_graph.py`: 14 physical priors + **Cellular Sheaf Cross-File Coboundary** + **Dimensional/Algebraic Conservation Laws** + **Polytope Dual Slack-Spectrum** + sandboxed Red-Team Verifier + `Referee Specialist`), and an **Offline Pessimistic Contextual RL + `C3a` OOD Fallback Gate + `RRSI` Temporal Annealing & $L_1$ Pruner Controller** (`rl_policy.py`, fitted on `N = 226` real PLE trajectories).

---

## Repository Layout

| File | Purpose |
|---|---|
| `submission.yaml` | PLEBench submission spec (`model_api: google-cloud/gemini-4-neon`, standard PyPI install) |
| `serve.py` | WebSocket agent server, Worker/Sub-Agent/Verifier/Referee orchestration, compaction & resilience |
| `recon.py` | Phase 0 deterministic filesystem, `templates/` & `task.md` schema, scanned-PDF, toolchain & MCP reconnaissance |
| `pareto_ctrl.py` | Fixed-price USD telemetry, peak/adaptive `reasoning_effort` routing, and prompt-cache management |
| `memory_graph.py` | Silent `EngineeringMemoryGraph` with ETAS multi-generation override cascade & `NESTORE` foreshock escalation guard |
| `ontology_graph.py` | Beyond-Graph Ontology: 14 physical priors, modality-grouped Cellular Sheaf coboundary, Algebraic conservation laws, Polytope slack-spectrum & `Referee` |
| `rl_policy.py` | Offline Pessimistic Contextual RL (`A_LCB`) + `C3a` OOD Fallback Gate + `RRSI` Temporal Annealing & $L_1$ Pruner + Sherman-Morrison Bandit |
| `vision_tools.py` | Multimodal PDF/PNG, `RapidOCR`, 2D `DXF` schematic graph, and 3D MOF-style `cKDTree` mesh-clash, MEP topology & `PLD/LCD` percolation |
| `audit_tools.py` | Deterministic pre-verification audit gate: target-path, stale-ZIP, template schema, table purity, XLSX formula & register checks |
| `prompts.py` | Domain-agnostic engineering, 4-point governance/citation gate, benchmark calibration & sandboxed verifier/referee protocols |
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
- **Full 29-Task `PLE-Apex v3.6` Evaluation on Low-Cost `DeepSeek-V4.1-Flash`:**
  - Lifted 29-task DeepSeek Dev performance from `0.221 @ USD 3.00` (best official DeepSeek harness) and `0.331 @ USD 0.58` (`v1.9`) to **`0.4102` `v3.x` single-pass / `0.4535` best-of-runs @ `USD 0.88–1.00`/task (`96.2–96.8%` KV-cache hit rate; `+86%` to `+105%` over official baseline)**, and **`0.4978`** across the 26 non-3D-floorplan tasks (`data-center-site-model 1.000`, `landscape-sheet-revision 0.922`, `fire-test-validation-memo 0.904`, `emergency-spillway-check 0.892`, `solar-supplemental-review 0.779`, `lv-cable-sizing 0.778`, `fill-compaction-acceptance 0.620`, `foundation-strategy 0.609`, `pre-application-capacity-response 0.564`, `roof-deck-design 0.348`, `seismic-diaphragm-shear 0.299`, `wind-diaphragm-shear 0.295`).
  - Analytical per-task complementarity upper bound `max(Hydrogen v1.17, DeepSeek)` across all 29 Dev tasks reaches **`0.6134`**, motivating our Stage 2 pairing with multimodal **`google-cloud/gemini-4-neon`**.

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
