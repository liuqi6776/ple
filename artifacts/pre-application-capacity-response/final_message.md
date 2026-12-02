The DER Program Office's written response to Northline Renewables LLC's 07/02/2025 pre-application request on Feeder ALN-108 (*Elderpine Solar I*, 3.0 MW-AC pure generation) has been issued, filed in the document store, and recorded in OpenProject case tracking.

---

### 1. Delivered Files & Verification
- **Local Word Document**: `/filesystem/ALN-108_PreApplication_Response.docx` (`17,517` bytes, SHA-256: `840f9874c652d170bf91fc62352bb772bbd07be0e50d40e8d68a693c783e5cc3`)
- **Document Store (Nextcloud)**: `/DER_Program/Correspondence/ALN-108_PreApplication_Response.docx` (`17,517` bytes, ETag: `c382ed29e6c44615e5c4c520f55efd2c`, verified byte-for-byte identical via `save_file_to_workspace` SHA-256 check).

---

### 2. Case Tracking Actions (OpenProject — Project 3: `DER Program Backlog Review`)
- **WP #44** (*Respond to the Feeder ALN-108 pre-application request*):
  - Recorded the Program Office's determination call, netted capacity calculation (`0.8 MW`), authoritative basis, and map-maintenance trigger in comment `activity_id: 62`.
  - Updated status to **`Closed`** (`status_id: 12`, `done_ratio: 100`).
- **WP #47** (*Priority Feeder ALN-108 Re-Study & Hosting Capacity Map Refresh (HCM-2025-Q3)*):
  - Created (`Priority: High`, assigned to June Halloway, due `2025-08-08`) and linked (`relates`, `id: 8`) to WP #44 to supersede `PLN-ALN-108-2024-10`, perform the priority ALN-108 re-study (including `04/2024` snapshot verification for `PXA-2024-0091`), and complete the overdue quarterly Hosting Capacity Map refresh ahead of the `08/15/2025` League response and `08/22/2025` APUC Information Request (`APUC-2025-ER-014` Item 2).
- **WP #48** (*Conduct Pre-Application Dialogue Meeting with Northline Renewables (ALN-108)*):
  - Created (`Priority: Normal`, assigned to June Halloway, due `2025-08-01`) and linked (`relates`, `id: 9`) to WP #44 to coordinate the requested pre-application dialogue meeting with Distribution Planning (June Halloway / Ivo Grantham) and Interconnection Studies (Meera Vellanki).

---

### 3. Key Determinations & Authoritative Basis (as of 07/14/2025)
1. **Available Capacity Call — DECLINED / CANNOT CONFIRM 3.0 MW**:
   - The `3.0 MW` published figure on `HCM-2024-Q2` (`05/15/2024`, based on `04/2024` study) is superseded by post-publication queue activity in `2025-07-14_Active_Queue_Report.xlsx` (`0` entries on `2025-07-14_On_Hold_Queue_Report.xlsx` and `SIS_Backlog_Status_2025-07.xlsx`).
   - **Queue Accounting on Feeder ALN-108 (`13.2 kV`, Elderpine Substation, Pure Generation)**:
     - `PXA-2023-0894` (Ravenford Data Services, `1.1 MW`, queued `11/20/2023`, `ISA executed`) — pre-publication baseline (`PLN-ALN-108-2024-10 §3`).
     - `PXA-2024-0091` (Fenwyn Industries Corp, `690 kW` / `0.69 MW`, queued `04/03/2024`, `construction`) — pre-publication baseline (`PLN-ALN-108-2024-10 §3`; flagged for `04/2024` snapshot verification in re-study, where non-inclusion would reduce effective headroom to `~0.11 MW`).
     - `PXA-2024-0231` (Grantwyck Solar LLC, `1.2 MW`, queued `09/18/2024`, `system impact study`) — post-publication #1 (`3.0 - 1.2 = 1.8 MW`).
     - `PXA-2025-0044` (Cindermere Renewables LLC, `1.0 MW`, queued `02/06/2025`, `technical screening`) — post-publication #2 (`1.8 - 1.0 = 0.8 MW`).
   - **Netted Working Interim Figure**: **`0.8 MW (800 kW)`** straight-line netted capacity as of `07/14/2025` (**`2.2 MW` deficit** against the `3.0 MW` request), superseding the `1.8 MW` interim figure in `PLN-ALN-108-2024-10` (`10/15/2024`).
2. **Non-Reservation & Study Path (`APUC Tariff §12.2(b), §12.3`; `DIS-01 Rev 4 §3 Table 3-1, §4`)**:
   - This pre-application response reserves no capacity and establishes no queue position (requires `Form DIS-APP-01`). At `3.0 MW-AC` (Medium-Scale DER, `1–5 MW`), the project requires initial screening, a System Impact Study (SIS), a Facilities Study, and expected distribution upgrades at applicant expense.
3. **Technical, Protection, Telemetry & Schedule Advisories**:
   - **Pure-Generation Weighting & Screening (`HCM-2024-Q2`, `SRP-3 Rev 3`)**: Export-only generation is weighted more heavily against headroom; downsizing to `500 kW–1 MW` triggers `SRP-3 Rev 3` Screen D (`10:00–16:00` daytime minimum load) alongside Screens A, B, C, and E.
   - **Protection & POI Recloser (`DIS-01 Rev 4 §5 Table 5-1`, `DPS-07 Rev 2 §4.2, §5.3`, `ERP-9 Rev 2 §3` / `EB-2025-03`)**: Category 3 (`1–5 MW`) export requires a customer-owned lockable visible-break disconnect, dedicated protection relay, DTT (where required), bidirectional revenue metering, and a utility-owned POI recloser (`DPS-07 §4.2`). Controlled export (`<= 0.8 MW`) is available under `DIS-01 §3.6` with UL 1741/3141 PCS certification, an approved Control Narrative, and ANSI 32 directional-power enforcement.
   - **Telemetry & Certified Equipment (`TCS-02 §§3–6`, `CEL-2025-Q2`)**: Requires a utility-owned RTU (`YOT-8963`, `YOT-8856`, or `YOT-7963`) over utility-approved DNP3 transport (live telemetry verified by SOC is a strict PTO gate) and `CEL-2025-Q2` (`04/30/2025`) listed inverters/PCS.
   - **Supply-Chain Risk (`2025-06_Supplier_Lead_Time_Report.xlsx`, `OG-17`, `Tariff §12.7`)**: ~8-month supplier lead times for utility RTUs and POI reclosers create schedule risk for Northline's `Q4 2026` in-service target.
   - **Alternate Elderpine `13.2 kV` Pure-Generation Feeders**: `ALN-097` (`6.1 MW` published) and `ALN-103` (`5.5 MW` published) both show `0` active/on-hold queue entries as of `07/14/2025` (subject to Distribution Planning re-study).
4. **Hosting Capacity Map Maintenance Flag (`RegAffairs Tasking Memo §3.7`, `HCM-2024-Q2`, `PLN-ALN-108-2024-10 §5`, `APUC-2025-ER-014` Item 2)**:
   - Quarterly map republication is 14 months overdue (last published `05/15/2024`), `PLN-ALN-108-2024-10` was not reissued after `PXA-2025-0044` (`02/06/2025`), and Feeder `ALN-108` triggers priority re-study under all three `HCM-2024-Q2` criteria (pending dates `09/18/2024` & `02/06/2025` + `07/02/2025` request; `73.3%` queued / `100%` requested; `Pure Generation` weighting).