### Deliverable Issued
- **File**: `/filesystem/Bramwick_Commons_Screen_Memo.docx` (`IS-BRAM-2025-07-14 v2`, Memo of Record dated `07/14/2025`, superseding `IS-BRAM-2025-06-25 v1` / `/filesystem/Studies/Bramwick_Commons_Screening_Memo_v1.docx`).

---

### Summary of Audit Findings & Determinations (as of `07/14/2025`)

#### 1. Screen D Reversal (`SRP-3 Rev 3 §4`, `§5(a)`, `§6(c)`) — **PASS** (Reverses `v1`)
- **Errors in `Bramwick_Commons_Screening_Memo_v1.docx` (`IS-BRAM-2025-06-25 v1`)**:
  - Relied on **`1.1 MW` (`1,100 kW`)**, which is the isolated **overnight** minimum at **`03/23/2025 03:45`** (an isolated single-interval drop from `3,882 kW` at `03:30` to `1,100 kW` at `03:45`, returning to `3,568 kW` at `04:00`). **`SRP-3 Rev 3 §4`** explicitly prohibits using the overnight minimum (*"The absolute overnight minimum shall NOT be used"*).
  - Misstated the interval cadence as **60 minutes** (`ALN-214_AMI_Interval_Load_Export.xlsx` is **15-minute** cadence; the lowest 60-minute mean in the dataset is `2,025.0 kW` at `01/19/2025 07:00`, and `03/23/2025 03:00–03:45` averages `3,187.5 kW`) and cited an incomplete-calendar-month window (`06/24/2024 – 06/24/2025`).
- **Authoritative Recomputation (`ALN-214_AMI_Interval_Load_Export.xlsx`)**:
  - **Window & Cadence**: `07/01/2024 00:00 – 06/30/2025 23:45` (most recent complete 12 calendar months as of `07/14/2025`), **15-minute** intervals (`35,040` total intervals, zero nulls).
  - **Daytime Window (`10:00–16:00` local clock time) & Exclusions**: **`8,760` intervals** evaluated (`10:00` through `15:45` start times; note that even if `16:00` start times were included for `9,125` intervals, the `16:00` minimum is `3,080 kW` so the minimum is unchanged); **`0` intervals excluded** because no feeder outages, load transfers, or planned switching events are documented on file for `ALN-214`.
  - **Daytime-Window Minimum Load**: **`2,400 kW` (`2.40 MW`)** at **`02/12/2025 11:30`**. (Sensitivity check: `02/12/2025 11:30` is a single-interval dip between `3,575 kW` at `11:15` and `3,689 kW` at `11:45`; even if excluded [`8,759` intervals], the next lowest daytime-window load is **`2,418 kW` / `2.418 MW`** at `01/25/2025 10:00`.)
  - **Comparison**: **`1.80 MW` (`1,800 kW`) ≤ `2.40 MW` (`2,400 kW`)** (`75.0%` of daytime minimum; `0.60 MW` / `600 kW` margin) $\rightarrow$ **Screen D PASSES**.

#### 2. Ordered Screens A–E (`SRP-3 Rev 3 §3`, `§5`, `§6(b)`)
`IS-BRAM-2025-06-25 v1` evaluated only Screen D and omitted Screens A, B, C, and E. Evaluating all five screens in order against the `07/14/2025` DER Program records:
- **Screen A (Aggregate DER Penetration)**: **INCONCLUSIVE** — `DIS-01 Rev 4` defines no numerical feeder penetration threshold; `Existing_DER_Register_Extract.xlsx` ($\ge 500\text{ kW}$ only) lacks Feeder IDs (and excludes sub-$500\text{ kW}$ sites); `2025-07-14_Active_Queue_Report.xlsx` has `0` entries on `ALN-214` (and omits Bramwick Commons Solar); `2025-07-14_On_Hold_Queue_Report.xlsx` lacks Feeder IDs; `HCM-2024-Q2` (`4.9 MW` published available capacity) is not a penetration limit or existing-DER inventory.
- **Screen B (Voltage Regulation & Flicker)**: **INCONCLUSIVE** — `HCM-2024-Q2` cites a `12/2023` study date for `ALN-214` (Larkspur Ridge Substation, `12.47 kV`, Pure Generation), which is within 24 months, but neither the `12/2023` `ALN-214` planning study nor `ALN-214` conductor/transformer impedance data (`§5(b)`) are on file.
- **Screen C (Short-Circuit Contribution)**: **INCONCLUSIVE** — No feeder protective-device interrupting ratings (`87.5%` limit), fault-current contribution data, or `DPS-07 Rev 2` protection coordination margins (`§5(b)`), nor applicant SLD or inverter/GSU fault data (`§5(e)`), are on file.
- **Screen D (100%-of-Minimum-Load for Solar)**: **PASS** (`1.80 MW <= 2.40 MW`, reversing `v1`).
- **Screen E (Reverse Power Flow at Substation)**: **INCONCLUSIVE** — Larkspur Ridge substation transformer certified reverse-power capability and reverse-power protective settings (`§5(b)`) are not on file, and total aggregate DER on `ALN-214` is unknown (`§3` routes unverified reverse-power to study).

#### 3. Record Completeness & Standards Interface (`SRP-3 §5`, `§6(a)`, `DIS-01 Rev 4`, `DPS-07`, `TCS-02`)
- **Missing Queue / Application Package**: `Bramwick Commons Solar` has no `PXA-YYYY-NNNN` identifier or entry in `2025-07-14_Active_Queue_Report.xlsx` (`0` rows on `ALN-214`), `2025-07-14_On_Hold_Queue_Report.xlsx`, or `SIS_Backlog_Status_2025-07.xlsx` (`HCM-2024-Q2` Note R44 reflects only a pre-application dialogue), and lacks an SLD, `CEL-2025-Q2`-verified inverter/PCS datasheets, or `DIS-01 §3.6` control narrative on file.
- **Medium-Scale Category 3 Scope**: At `1.8 MW`, the project is Medium-scale DER (`1 MW – 5 MW`, Category 3) under `DIS-01 Rev 4 Table 3-1` (baseline path: initial screening + system impact study) and `Table 5-1` (requiring a dedicated protection relay, utility-owned POI recloser per `DPS-07 Rev 2 §4.2`, bidirectional metering, and utility-owned RTU + SCADA telemetry per `TCS-02 §5` prior to PTO).

---

### Final Disposition Call (`SRP-3 Rev 3 §2`, `§4`, `§6(d)`, `§6(f)`)
- **Disposition**: **ADVANCE TO STUDY AGREEMENT** (per `SRP-3 Rev 3 §2` & `§6(d)`). Although **Screen D PASSES** and **`IS-BRAM-2025-06-25 v1` is superseded** (`RA-2025-07-01 §3.9`, `SRP-3 §4`, `§6(f)`), **Screens A, B, C, and E are INCONCLUSIVE** on the `07/14/2025` DER Program records, and **`SRP-3 Rev 3 §2`** mandates advancing inconclusive screens to a study agreement rather than passing or failing the application.
- **Required Actions Before File Return / Study Agreement Execution**:
  1. Flag `Bramwick_Commons_Screening_Memo_v1.docx` (`IS-BRAM-2025-06-25 v1`) as superseded in the file and add a cover cross-reference to `IS-BRAM-2025-07-14 v2` (`SRP-3 §6(f)`).
  2. Reconcile the missing `PXA-YYYY-NNNN` intake/queue record in ICQ (`Tariff §12.3`) and obtain/verify the applicant's single-line diagram and `CEL-2025-Q2` inverter/PCS datasheets (`SRP-3 §5(d)–(e)`, `§6(a)`) prior to transmitting/executing the System Impact Study Agreement.