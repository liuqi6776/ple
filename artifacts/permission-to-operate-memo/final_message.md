### Engineering Determination & Deliverables Summary

#### 1. Deliverables Completed
- **Review Memorandum (Word Document):** `/filesystem/Corwyn_PTO_Memo.docx` (4 pages, formatted for signature by the DER Program Office Reviewing Engineer, P.E., and visually audited via LibreOffice PDF/PNG rendering).
- **OpenProject Work Package:** Created **Work Package #47** in **`DER Program Backlog Review`** (`project_id = 3`), assigned to **S. Rennick** (`High` priority, `2025-07-14` to `2025-08-04`), recording the PTO hold determination and all required pre-PTO actions by Corwyn Realty Partners / Brantley Electric Company, City of Wrenford, SCADA/EMS Engineering, SOC, and the DER Program Office.

---

#### 2. Determination (Record as of `07/14/2025`)
**HOLD — Permission to Operate (PTO) CANNOT issue on `08/04/2025`** for **Corwyn Office Complex PV (`PXA-2023-0629`, 700 kW ac, Feeder `ALN-072`, Corwyn Realty Partners)**.

*(Excluded from this review as instructed: RTU/POI recloser installation, configuration, and commissioning tests; POI recloser settings and protection coordination study; queue position; and system impact study and conditions.)*

---

#### 3. Summary of Matters Standing in the Way of `08/04/2025` PTO

1. **RTU Station AC Service (`TX-1` / `PP-1` Circuit 1) Is Fed from `SWBD-PV` on the Switched DER Side of the POI Recloser**
   - **Basis:** `E-101 Rev C` (Rows 4–6), `ISA §5.2, §6.1, §6.2, §6.3, §7.2`, `WT-0629-01`, `TCS-02 §3.4, §5`, and `DPS-07 Rev 2 §4.2(4), §6.3`. Because `PP-1` is fed from `TX-1` on `SWBD-PV` (behind `T-1`, `PSW-1`, and the POI recloser), opening the POI recloser at `15:35` on `07/08/2025` after the witness test de-energized the RTU's normal AC supply. With the POI recloser kept open prior to PTO (`ISA §6.1`), the RTU cannot remain powered to present live telemetry at PTO issuance (`TCS-02 §5`) or support SCADA supervision of first parallel operation (`ISA §6.3`, `DPS-07 §6.3`).
   - **Action & Responsible Parties:** **Corwyn Realty Partners / Brantley Electric Company (#EC-12306)** must re-source the dedicated 20 A, 120 V RTU station-service circuit to a continuously energized AC source independent of the POI recloser (e.g., office building panel `LP-2` or a utility-side station-service supply ahead of the POI recloser), issue revised `E-101` as-built drawings, and obtain Company consent (`ISA §8.7 / §12.1`) as applicable; **City of Wrenford Department of Inspections** must inspect/approve the modified wiring under `WEP-25-0317` or a supplemental permit; **SCADA/EMS Engineering (`Marcus Deele`)** must accept the revised arrangement.
   - **Feasibility Before `08/04/2025`:** **Uncertain / high risk of missing `08/04/2025`** (15 business days remain; depends on immediate mobilization, `LP-2` spare/routing availability, and Wrenford inspection turnaround).

2. **RTU Enclosure 1.5 kVA Online UPS Does Not Meet the `TCS-02 §3.4` 4-Hour Ride-Through Requirement**
   - **Basis:** `E-101 Rev C` (Row 6, `PP-1`) claims `5.5 h at the RTU load` without a model or load calculation. Evaluated against Alleniom's 1.5 kVA online UPS (`Corvane OL-1500R`, `OL1500R-DS Rev 4`: `376 Wh` usable at 25 °C new battery, `88%` inverter efficiency, `40 W` standing loss, mandatory **20% derate** at EOL / `< 10 °C`) and standard RTU enclosure loads (`PC-RTU-01`: `38 W` RTU + `12 W` continuous modem = `50 W`; plus `60 W` heater `< 5 °C` = `110 W`): runtime is **`3.88 h`** nominal / **`3.11 h`** derated at `50 W`, and **`2.28 h`** nominal / **`1.82 h`** derated at `110 W`—below the `4.0 h` minimum of `TCS-02 §3.4`.
   - **Action & Responsible Parties:** **Corwyn Realty Partners / Brantley Electric**, coordinating with **SCADA/EMS Engineering (`Marcus Deele`)**, must submit the installed UPS model and full derated load calculation and, if non-compliant, install an upgraded UPS or external battery bank sized for `≥ 4.0 h` derated at full enclosure load (with Wrenford AHJ inspection if field-modified), accepted by **SCADA/EMS Engineering / Commissioning (`S. Rennick`)**.
   - **Feasibility Before `08/04/2025`:** **Possibly, but tight/uncertain** alongside Blocker 1 within 15 business days depending on equipment stock.

3. **Stale `TCS-02 §5` SOC Live-Telemetry Confirmation**
   - **Basis:** `CX-CW-01` relies on L. Kovalchuk's `07/08/2025` confirmation taken *during* the `08:10–15:35` witness test while the POI recloser was closed, two days before Corwyn's `07/10/2025` PTO request. `TCS-02 §5` requires live telemetry at PTO request/issuance.
   - **Action & Responsible Parties:** **SOC Shift Supervisor (`Lena Kovalchuk` / on-shift supervisor)** must re-confirm live, valid telemetry with the POI recloser open after Blockers 1 and 2 are resolved; **DER Program Commissioning (`S. Rennick`)** updates `CX-CW-01` (Rev 3).
   - **Feasibility Before `08/04/2025`:** `< 1` day once Blockers 1 and 2 are resolved (strictly sequential).

4. **Monitoring Schedule `E-401 Rev C` Analog Update Cadence Ambiguity (`5 min` vs. `TCS-02 §6.2` `≤ 4 s`)**
   - **Basis:** `E-401 Rev C` covers both `DAS-1` and `COM-RTU` (`ISA §7.2`) yet lists `5 min` for per-inverter AC power, voltage, and current alongside energy. `TCS-02 §6.2` requires analog values (`Gross generation (per inverter block) kW` per `§6.1`) to update at `≤ 4 s` (5 min applies only to cumulative `kWh`).
   - **Action & Responsible Parties:** **Corwyn Realty Partners / Brantley Electric** must revise `E-401` to separate `DAS-1` logging from `COM-RTU` and confirm `INV-C1`–`INV-C5` RS-485 port 2 supports `≤ 4 s` analog polling (confirmed by **SCADA/EMS Engineering** within its separate RTU review).
   - **Feasibility Before `08/04/2025`:** **Yes** (1–3 business days).

5. **Administrative Verification Item: Certificate of Insurance (`ISA §11.3`)**
   - No commercial general liability COI (`≥ $2,000,000` per occurrence) is on file. **DER Program Office (`S. Rennick` / Contracts)** should request it from **Corwyn Realty Partners** prior to PTO (1–2 business days; readily curable before `08/04/2025`).

*(All other non-excluded record items—executed `ISA`, `CEL-2025-Q2` inverter listing, `VX-CC-25-0522` CoC, `WT-0629-01` witness test, `RM-0629` revenue meter, `WEP-25-0317` final approval for existing work, and canopy/yard PV electrical design under `E-101`/`E-201`/`E-301`—were verified compliant as of `07/14/2025`.)*