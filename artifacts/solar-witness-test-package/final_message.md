The municipal witness-test scope, scheduling package, and System Operations Center (SOC) release determination as of **07/14/2025** (prior to the **08/15/2025** Alleron Municipal League response) are complete.

---

### 1. Deliverables & Case-Tracking Actions Completed
- **Document Store (Nextcloud)**: Uploaded **`/DER_Program/Commissioning/Municipal/Municipal_Witness_Test_Package.docx`** (49,452 bytes; verified via Nextcloud metadata, byte-for-byte SHA-256 checksum, and LibreOffice PDF rendering across all 9 pages).
- **Case Tracking (OpenProject — Project 3: *DER Program Backlog Review*)**:
  - **WP #47** (*In progress*, assigned to Evan Solberg, due `2025-08-15`, linked to WP #45): `Schedule on-site witness test: Darnwick Elementary School Array (Arvexa PV-750, 640 kW)`.
  - **WP #48** (*In progress*, assigned to Evan Solberg, due `2025-08-15`, linked to WP #45): `Schedule on-site witness test: Holcott Public Library Array (Selvix SV-720, 510 kW)`.
  - **WP #49** (*In progress*, assigned to Evan Solberg, due `2025-08-15`, linked to WP #45): `Schedule on-site witness test: Lockmere Middle School Array (PXA-2024-0793, Selvix SV-720, 720 kW)`.
  - **WP #45** (*Process the municipal witness-test waiver batch*): Batch determination recorded in Activity #62; reconciled 1-to-1 with WP #47–#49 and `Municipal_Witness_Test_Package.docx`; updated to **`Closed`** (`done_ratio: 100`).

---

### 2. Batch Scope & `CEL-2025-Q2` Carriage Determinations (As of 07/14/2025)

All six checklists were improperly pre-marked `"waiver eligible"` via batch copy-forward without individual equipment verification under **ENG-PRC-014 Rev 3 §4.1**. Checking the equipment **actually installed** against the current Certified Equipment List (**`CEL-2025-Q2`**, effective **04/30/2025**, superseding `CEL-2024-Q4` of 10/31/2024):

| Array (`Checklist` / `App ID`) | Capacity (AC) | Scope (07/14/2025) | Equipment Actually Installed | `CEL-2025-Q2` Carriage Call & Basis |
|---|---|---|---|---|
| **Cravenwood High School** (`COMM-CK-CRV-HS-01` / `PXA-2024-0779`, ALN-137) | **860 kW** *(Wiki desc. typo says 850 kW)* | **In Scope** | **Solmery Power SM-215K-3P** (4 × 215 kW) | **CARRIED** — `CEL-2025-Q2`, `Inverters` Row 6 (UL 1741-SB, eff. 11/18/2024). **Waiver Eligible** (`ENG-PRC-014 Rev 3 §§3, 4.1`); disposition reserved to Standards Engineering. |
| **Darnwick Elementary School** (`COMM-CHK-DARN-ELEM`) | **640 kW** | **In Scope** | **Arvexa PV-750** | **NOT CARRIED** — Absent from `CEL-2025-Q2` and superseded `CEL-2024-Q4`. **Witness Test Required** (`ENG-PRC-014 Rev 3 §§3, 4.1, 4.2`; Wiki Comment #13). Logged as **WP #47**. |
| **Holcott Public Library** (`CX-HOL-LIB-01`) | **510 kW** | **In Scope** | **Selvix SV-720** | **NOT CARRIED** — Listed solely on superseded `CEL-2024-Q4` (`Inverters` Row 29, 10/31/2024); not carried forward into `CEL-2025-Q2`. Under `ENG-PRC-014 Rev 3 §3` (Corollaries 1, 3–5) & `§4.1`, superseded listings/footnotes confer no eligibility (Wiki Comment #12). **Witness Test Required**; logged as **WP #48**. |
| **Lockmere Middle School** (`COMM-LKM-MS-2025-06` / `PXA-2024-0793`, ALN-152) | **720 kW** | **In Scope** | **Selvix SV-720** *(substituted on site per Wiki Comment #15; stale checklist lists 4 × Torvane Electric TE-180K)* | **NOT CARRIED** — Under `ENG-PRC-014 Rev 3 §§2, 3, 4.1`, the actually installed `Selvix SV-720` governs and is absent from `CEL-2025-Q2` (superseded `CEL-2024-Q4` Row 29 only). **Witness Test Required** + as-built checklist correction; logged as **WP #49**. |
| **Marden Falls WRF** (`DER-CX-2025-0624-MFWRF`) | **980 kW** | **In Scope** | **Solmery Power SM-245K-3P** (4 × 245 kW) | **CARRIED** — `CEL-2025-Q2`, `Inverters` Row 7 (UL 1741-SB, eff. 01/27/2025). **Waiver Eligible** (`ENG-PRC-014 Rev 3 §§3, 4.1`); disposition reserved to Standards Engineering. |
| **Tresbay Community Center** (`COMM-2025-TRB-01` / `PXA-2025-0061`, ALN-176) | **560 kW** | **Out of Scope** *(Withdrawn 07/09/2025)* | *(Checklist listed Vexlar Energy VX-140C)* | Excluded per OpenProject WP #45 (*"Tresbay Community Center withdrew its request on 07/09/2025 and is out of this batch"*). |

---

### 3. Witness-Test Scope & Prerequisites for Non-Carried Arrays (WP #47, #48, #49)
For **Darnwick Elementary**, **Holcott Public Library**, and **Lockmere Middle School**:
- **Tests & Basis (`ENG-PRC-014 Rev 3 §4.2`)**: Performed per **IEEE 1547.1** and **DIS-01 Rev 4 §6** (with **DIS-01 Rev 4 §5 / Table 5-1**, **IEEE 1547-2018 Clause 4**, and **DPS-07 Rev 2 §6.2** for Lockmere's POI recloser reclose-block interlock): (1) protective-function trip tests (27/59, 81U/81O, reconnect timers, breaker/relay interlocks), (2) anti-islanding test, and (3) voltage and frequency ride-through verifications. On-site witness testing cannot be deferred post-PTO, and PTO cannot be issued conditionally.
- **Who Performs & Witnesses (`ENG-PRC-014 Rev 3 §4.2`)**: The **customer or its commissioning agent** performs the tests and supplies the test plan, calibrated instrumentation, and qualified operating personnel; an **Alleniom Utilities witness engineer** observes, records, and dispositions the test per **§4.3**; the **DER Program commissioning coordinator** schedules the test.
- **What Must Be On File First (`ENG-PRC-014 Rev 3 §§4.1–4.3`)**:
  1. Commissioning checklist corrected from batch copy-forward `"waiver eligible"` to **`"witness test required"`** citing `CEL-2025-Q2` (plus **Lockmere Middle**: full as-built checklist/settings revision replacing `TE-180K` with `Selvix SV-720`; **Holcott**: Field Services Supervisor sign-off).
  2. Approved protection settings sheet and construction-complete verification.
  3. Manufacturer's Certificate of Conformance (CoC), factory test report, or equivalent IEEE 1547 / UL 1741-SB compliance evidence for `Arvexa PV-750` / `Selvix SV-720` (**§4.3**).
  4. Customer/commissioning-agent written test plan, calibrated instrument list/IDs, qualified operator confirmation, and scheduling/test-plan correspondence (**§§4.2, 4.3**).
  5. Prior to PTO: signed Alleniom witness-test disposition record (**§4.3**) and SOC-confirmed live RTU/SCADA telemetry (**TCS-02 §5**).

---

### 4. SOC Release List as of 07/14/2025
- **Arrays SOC Can Be Asked to Release on 07/14/2025**: **NONE (0 arrays).**
  - **Marden Falls WRF (980 kW)**: Nearest to release — construction, protection, and **TCS-02 §5 live RTU/SCADA telemetry** are **Pass**, and `SM-245K-3P` is **carried** on `CEL-2025-Q2`, **but** Standards Engineering's written waiver disposition is currently **`Pending`** (`Checklist_Marden_Falls_WRF.pdf` p. 2). Under **ENG-PRC-014 Rev 3 §§4.1, 4.3**, PTO cannot issue without a signed waiver disposition (which remains Standards Engineering's sole authority to execute). Once Standards Engineering signs the waiver (and confirms §4.3 CoC/factory test report in file), Marden Falls WRF is ready for immediate SOC PTO release.
  - **Cravenwood High (860 kW)**: Blocked by **TCS-02 §5 telemetry Pending** (awaiting utility RTU delivery/commissioning) and **Pending Standards Engineering waiver disposition** (`ENG-PRC-014 §4.3`, plus §8 signatures).
  - **Lockmere Middle (720 kW)**: Live telemetry is **Pass** (`RTU-LKM-171-04` / `TKT-25-04188`), but blocked by **mandatory witness test (WP #49)** and **stale checklist/as-built record** (`ENG-PRC-014 §§4.2, 4.3`).
  - **Darnwick Elementary (640 kW)** & **Holcott Library (510 kW)**: Blocked by **mandatory witness tests (WP #47, WP #48)** and **TCS-02 §5 RTU/SCADA telemetry Pending**.
  - **Tresbay Community Center (560 kW)**: **Out of scope / Do not release** (withdrew 07/09/2025 per WP #45; RTU also pending).