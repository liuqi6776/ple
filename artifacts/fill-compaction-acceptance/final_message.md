### Delivered File
- `/filesystem/Thelbridge_Materials_Acceptance_Fill_Compaction_2026-0708.docx` — Completed Thelbridge Materials Acceptance Record (4 pages, populated directly from `/filesystem/Thelbridge_Materials_Acceptance_Record_TEMPLATE.docx`) addressing **Verification Register Item 054** ahead of the `07/20/2026` closure deadline.
- **MCP Actions**: None required (`apps__mail_list_emails` and `apps__calendar_v2_list_calendars` / `list_events` returned no records; deliverable is the DOCX acceptance record in `/filesystem`).

---

### Acceptance Determination
**REJECTED.** Vantree Materials Testing, LLC Field Density Test Report `SF-26-0708` (tested `07/08/2026`, issued `07/09/2026`, Tests `FD-14` through `FD-17`) and Lift 6 (El. `748.6 ft`) of the Block A slab-on-grade structural fill are **REJECTED** under **Specification Section 31 20 00 — Earth Moving, Rev.3** (`03/06/2026`). Item 054 cannot be closed as accepted ahead of `07/20/2026` and remains on Hold / Rejected pending rework, retesting, and complete record verification.

---

### Acceptance Basis, Resulting Limits, and Record Establishment
- **Governing Specification Criteria (`Spec_312000_Earth_Moving_Rev3.pdf`)**:
  - **Articles 1.2.A.1–2, 1.3.E, 1.4.C, 2.1.A–D, 3.7.A.2**: **ASTM D698** (Standard Proctor) is expressly excluded as an acceptance basis (*"Cited for historical borrow characterization only; not the acceptance basis for Package A structural fill"*). **ASTM D1557 Method C** (Modified Proctor) on the **material actually placed** governs. Structural fill must be well-graded granular fill (`SM` or `SW-SM`), $\le 12\%$ passing the No. 200 sieve, $\text{PI} \le 6$, and maximum particle size $\le 3\text{ in}$.
  - **Articles 3.4.B, 3.4.C.3, 3.4.D & Register Item 027**: Dual independent acceptance criteria apply at every test location (no averaging of failing tests; no acceptance on density alone or moisture alone):
    1. **Dry density** $\ge 95\%$ of ASTM D1557 Method C $\gamma_{d,\max}$; **AND**
    2. **Moisture content** within $-1\%$ to $+2\%$ of ASTM D1557 Method C $w_{\text{opt}}$.
- **Basis Established in the Record & Resulting Numerical Limits**:
  - The only valid Package A ASTM D1557 Method C structural fill Proctor on file is **Vantree Report `VMT-25-0918-P04`** (`09/18/2025`, Larchwood Pit `SM / SW-SM`, `9.4%` passing No. 200, Non-Plastic; accepted under **Submittal `31-PR-A`** and **Register Item 012** on `09/22/2025` and carried on Contractor's log `RB-FPR-BA-2026`):
    - **$\gamma_{d,\max} = 128.4\text{ pcf}$**, **$w_{\text{opt}} = 9.2\%$**
    - **Minimum Dry Density ($\ge 95\%$):** **`122.0 pcf`** (`121.98 pcf` exact)
    - **Allowable Moisture Window ($-1.0\%$ to $+2.0\%$):** **`8.2%` to `11.2%`**
    - **Minimum Testing Frequency (`Art. 3.7.A.1`):** 1 test per `5,000 sf` per lift, minimum 3 tests per lift ($\lceil 11,400 / 5,000 \rceil = \mathbf{3\text{ tests/lift}}$).
  - **Record Limitation on Source Correspondence**: `VMT-25-0918-P04` characterizes **Larchwood Pit** off-site borrow, whereas `RB-FPR-BA-2026` (Cover R23, Note 4) states the Block A fill was drawn from the **"stockpile north of Block C — approved for reuse per RFI 079."** Because `RFI 079` (`10/10/2025`) conditioned approval on *"gradation retest; see letter TPM-25-079"* and neither `TPM-25-079`, the gradation/Atterberg/USCS retest, nor a stockpile-specific ASTM D1557 Method C report is on file, `VMT-25-0918-P04` is applied as the provisional governing basis pending formal placed-material correspondence verification.

---

### Evaluation of Test Results and Testing Sufficiency (`SF-26-0708`)
1. **Wrong Laboratory Proctor Used (`VMT-2024-0403-P1B`, ASTM D698)**: `SF-26-0708` evaluated Lift 6 against Phase 1 Wexford Ridge Borrow (`CL-ML` silty clay, `68%` passing No. 200, $\text{PI} = 11$, $\gamma_{d,\max} = 118.6\text{ pcf}$, $w_{\text{opt}} = 12.1\%$), which violates Articles 1.2.A.1, 1.4.C, 2.1.A–B, and 3.7.C and artificially inflated reported percent compaction by $+8.26\%$ relative (`103.6%–106.3%` reported vs. `95.7%–98.2%` actual against `128.4 pcf`).
2. **Moisture Criterion Omitted & Tests `FD-14` / `FD-17` FAIL**: `SF-26-0708` omitted moisture acceptance limits and moisture deviations and declared `PASS` on density alone (violating Art. 3.4.D and 3.7.B). Re-evaluated against `VMT-25-0918-P04` (`128.4 pcf`, `9.2%`, `8.2%–11.2%`):
   - **`FD-14` (Grid B-3, El. `748.6 ft`)**: $\gamma_d = 124.8\text{ pcf}$ (`97.2%`, Density **PASS**); $w = 6.1\%$ (dev. **`-3.1%`**, Moisture **FAIL**) $\rightarrow$ **FAIL**
   - **`FD-15` (Grid D-5, El. `748.6 ft`)**: $\gamma_d = 123.5\text{ pcf}$ (`96.2%`, Density **PASS**); $w = 9.8\%$ (dev. **`+0.6%`**, Moisture **PASS**) $\rightarrow$ **PASS**
   - **`FD-16` (Grid F-4, El. `748.6 ft`)**: $\gamma_d = 122.9\text{ pcf}$ (`95.7%`, Density **PASS**); $w = 10.4\%$ (dev. **`+1.2%`**, Moisture **PASS**) $\rightarrow$ **PASS**
   - **`FD-17` (Grid G-2, El. `748.6 ft`)**: $\gamma_d = 126.1\text{ pcf}$ (`98.2%`, Density **PASS**); $w = 5.8\%$ (dev. **`-3.4%`**, Moisture **FAIL**) $\rightarrow$ **FAIL**
3. **Sufficiency of Field Testing & Documentation**:
   - Equipment calibration (`Troxler 3440`, S/N `34-047162`, cal. `02/06/2026`), `6-in` direct-transmission probe depth in a `7.2-in` nominal compacted lift (`8-in` loose), daily standard counts (`2,478` density / `738` moisture), 24-hr issuance, and 4-test count on Lift 6 (`>= 3` per Spec Rev.3 Art. 3.7.A.1) are documented; however, `SF-26-0708` lacks operator radiation-safety/ASTM D6938 competency records and calibration interval/tolerance bounds (Art. 1.4.B), omits exact test offsets and edge/hand-compaction verification (Art. 3.4.A), and leaves `RFI 065` (`1 per 500 sf`) unreconciled against Spec Rev.3 (`1 per 5,000 sf`).
   - Supporting records referenced in `RB-FPR-BA-2026` are **missing from the project file**: Lifts 1–5 reports (`FDR-BA-01` through `FDR-BA-05`, 15 tests), subgrade proof-roll acceptance memo `TPM-26-063` (`06/18/2026`), witnessed production test-strip record (`06/19/2026`), Block A placement plan submittal, and `RFI 079` letter `TPM-25-079` / gradation retest (`RFI 118` also mis-cited Art. 3.5 instead of Art. 3.2). Additionally, `RFI 125` (moisture criteria) remains Open, and Contractor's `07/14/2026` Pour-Readiness Notification item `(b)` erroneously claimed `SF-26-0708` compliance.

---

### Mandatory Prerequisites Before Anything Is Built on This Fill
1. **Borrow Source & Placed-Material Correspondence (`Art. 1.4.C, 1.5.A.1–2, 2.1.A–D; RFI 079`)**: Produce Letter `TPM-25-079`, gradation retest ($\le 12\%$ passing No. 200, $\le 3\text{ in}$ max), Atterberg limits ($\text{PI} \le 6$), USCS (`SM`/`SW-SM`), and documented traceability tying the Block C north stockpile to `VMT-25-0918-P04` or a new ASTM D1557 Method C Proctor on the placed material.
2. **Audit of Lifts 1–5 (`Art. 1.6.B, 3.4.B, 3.7.B–C`)**: Submit `FDR-BA-01` through `FDR-BA-05` (`15` tests) and re-evaluate every test against verified ASTM D1557 Method C denominators for both density ($\ge 95\%$) and moisture ($-1\%$ to $+2\%$); remediate any non-conforming lift.
3. **Lift 6 Rework, Moisture Conditioning & Retest (`Art. 3.4.C–D, 3.7.C`)**: Scarify Lift 6 zones at `FD-14` (Grid B-3) and `FD-17` (Grid G-2) and adjacent affected areas, moisture-condition to `8.2%–11.2%` (or confirmed stockpile D1557 Method C optimum $-1\%$ to $+2\%$), recompact (including $\le 6\text{-in}$ loose lifts with hand compactors within `3 ft` of walls/columns/utilities), and retest via Vantree (ASTM D6938; ASTM D2216 referee if disputed).
4. **Corrected PE-Sealed Vantree Report(s) (`Art. 1.4.B, 1.5.B.1, 3.4.B, 3.7.B`)**: Issue superseding/retest PE-sealed report(s) within 24 hours showing ASTM D1557 Method C denominators, moisture deviations, independent density and moisture Pass/Fail dispositions, operator qualification, calibration interval/tolerance, and exact test coordinates.
5. **Supporting Submittals & RFI Closure (`Art. 1.5.A.3, 1.6.A, 3.2.B, 3.4.A`)**: File memo `TPM-26-063`, witnessed test-strip record (`06/19/2026`), and Block A placement plan; close `RFI 125`, reconcile `RFI 065` vs. Spec Rev.3, and note `RFI 118` Art. 3.2 correction.
6. **Fill Protection & Written Hold-Point Release (`Art. 2.3.A, 3.8.A; Spec 03 30 00 Art. 3.1.A`)**: Protect the fill pad until covered, verify the capillary break (`3/4-in` crushed stone, $< 2\%$ passing No. 200), vapor retarder (`07-VB-A`), and rigid insulation (`07-IR-A`), and obtain Thelbridge's formal written Item 054 closure and hold-point release before building on this fill.