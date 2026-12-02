### Deliverables & Completed Actions

1. **Formal Reply Letter:** `/filesystem/Halbray_Backfeed_Reply.docx`
   - Addressed to Imogen Strathe (Project Manager, Halbray Community Solar LP), dated **07/14/2025**, from Commissioning — DER Program Office, Alleniom Utilities.
   - Visually verified across all 5 rendered pages with zero formatting or pagination defects.
2. **OpenProject Work Package:** Created **Work Package #47** (`Halbray Field Solar Site 3 (PXA-2024-0002) — Pre-PTO backfeed prerequisites`) in **DER Program Backlog Review** (`project_id = 3`), type `Task`, priority `High`, status `New`, assigned to **S. Rennick**, `start_date = 2025-07-14`, `due_date = 2025-07-29`, detailing all pre-backfeed requirements Halbray and Tamsworth Electrical Constructors Inc. must settle.

---

### Plain Determination & Engineering Basis (As of 07/14/2025)

**Can Alleniom energize on 07/29/2025?**
**No — based on the project records as of 07/14/2025, Alleniom Utilities cannot confirm or authorize pre-PTO backfeed energization of Halbray Field Solar Site 3 (`PXA-2024-0002`) from feeder `ALN-159` on 07/29/2025.**

#### 1. Prerequisites Already Completed on Record (`CX-HB-03` Rev 0, 07/14/2025)
- **Executed ISA (`ISA-Halbray-Field-Site-3`):** Executed 11/18/2024 for 2.3 MW ac (2,300 kW) on feeder `ALN-159`, including the pre-PTO backfeed term.
- **Utility RTU & POI Recloser:** RTU end-to-end point-to-point test accepted by SCADA/EMS Engineering (Marcus Deele) on 07/02/2025 (`TCS-02 §3.6`); POI recloser settings & protection coordination study issued by Distribution Protection Engineering (N. Achterberg, P.E.) on 06/16/2025 (`DPS-07 §5.1`); POI recloser site acceptance items 1–7 accepted in writing on 07/07/2025 (`DPS-07 §6.2`).
- **Revenue Meter `RM-0002`:** Set by Alleniom Metering on 07/08/2025.
- **Inverter CEL Check:** Eight Nordreem Grid `NG-XT-225` and four `NG-XT-125` inverters verified in the body of `CEL-2025-Q2` (`Inverters` tab, rows 32 and 31).

#### 2. Items Standing in the Way of 07/29/2025 Pre-PTO Backfeed
1. **Kelloway Township Final Electrical Approval Pending (`Permit EP-25-0418`):**
   - *Basis:* Permit `EP-25-0418` (Township Ordinance 2024-03 adopting **NFPA 70, NEC 2023**) states: *"No permitted work shall be energized before final approval."* Final inspection is only booked for **07/24/2025** (`CX-HB-03`).
   - *Required Action & Responsible Party:* After curing the NEC 2023 items below, **Tamsworth Electrical Constructors Inc.** (Lic. #EC-11847) / **Halbray Community Solar LP** must pass final inspection with **Graham Telford (Kelloway Township Building Department)** and deliver written final approval to **Alleniom Commissioning** before 07/29/2025.
2. **Collection Switchboard `CSB-1` Main Breaker Undersized (`Drawing E-201 Rev B`):**
   - *Basis:* Four 575 kW skids produce **1,660 A** continuous ($4 \times 415\text{ A}$ at 800 V 3-phase; exact 1,659.9 A). Under **NEC 2023 §§ 690.8(A)(2), 690.8(B)(1), 705.28(A), 705.30, and 215.3**, the minimum OCPD rating is $1.25 \times 1,660\text{ A} = \mathbf{2,075\text{ A}}$. `CSB-1` has a **2,000 A main breaker** (80% continuous limit = 1,600 A < 1,660 A) on a 2,500 A bus, with no 100%-rated listing documented.
   - *Required Action & Responsible Party:* **Tamsworth / Halbray** must either install a **2,500 A main breaker** (preserving compliance with the NEC 705.12(B)(3)(3) busbar rule since non-main breakers sum to $4 \times 600\text{ A} + 30\text{ A} = 2,430\text{ A} \le 2,500\text{ A}$) or submit UL/manufacturer documentation certifying both the 2,000 A breaker and `CSB-1` assembly for 100% continuous operation, and revise `E-201`.
3. **Missing Ground-Fault Protection of Equipment (GFPE) Documentation on `CSB-1` (`Drawing E-201 Rev B`):**
   - *Basis:* `T-1` / `CSB-1` is an **800Y/462 V solidly grounded wye** system (462 V to ground > 150 V, $\le 1,000\text{ V}$ phase-to-phase) with a $\ge 1,000\text{ A}$ main disconnect. **NEC 2023 §§ 215.10, 230.95, and 705.32** require GFPE listed/configured for bidirectional DER backfeed; none is documented on `E-201 Rev B`.
   - *Required Action & Responsible Party:* **Tamsworth / Halbray** must verify, install if absent, and document compliant GFPE on `E-201`.
4. **Missing & Non-Compliant NEC Markings, Plaques, and Disconnect Identification (`E-201 Rev B`, `E-301 Rev B`):**
   - *Basis:* Missing permanent multiple-source busbar warning label on `CSB-1` (**NEC 705.12(B)(3)(3)**); missing power-source directory plaques at `PSW-1` and `CSB-1` (**NEC 705.10 / 690.56**); `AD-1`–`AD-4` on four separate skids each labeled "the PV system disconnect" contrary to single-location grouping (**NEC 690.13(E)**); and DC labels showing nominal `1,500 V` without site-specific design-low-temperature $V_{oc}$ calculations or maximum circuit current (**NEC 690.7, 690.53**).
   - *Required Action & Responsible Party:* **Tamsworth** must install all required labels/plaques, designate `CSB-1` main as the PV system disconnect (`AD-1`–`AD-4` as skid AC disconnects), and submit the DC string $V_{oc}$ calculation record.
5. **Auxiliary Power (`AUX-1`, `TC-1`–`TC-8`) & Tracker Row Wiring Non-Conformances (`E-201 Rev B`, `E-202 Rev B`, `E-203 Rev B`):**
   - *Basis & Actions by **Tamsworth / Halbray**:*
     - Replace outdoor `1-5/8 in. steel strut, green enamel finish` with hot-dip galvanized or stainless-steel strut and hardware (**NEC 110.11, 300.6(A)**).
     - Add a main disconnecting means at remote panelboard `AUX-1` (`100 A main lugs` with 8 branch breakers > 6 throws under **NEC 225.31–225.33**).
     - Install/document a metallic or Schedule 80 PVC transition stub-up where the `1 in. HDPE duct` emerges above grade to `AUX-1` (**NEC 353.12(1), 300.5(D)**).
     - Submit UL listing documentation confirming `AUX-1`, its eight 3-pole 15 A breakers, and `TC-1`–`TC-8` are listed for **800 V ac** and available fault current (**NEC 110.3(B)**).
     - Replace exposed plain `3 x 12 AWG Cu Type TC` cable along tracker row piles with listed sunlight-resistant **Type TC-ER** properly supported/protected or enclosed in raceway/cable tray, and document 48 V dc polarity/EGC (**NEC 336.10, 336.12(2), 300.6**).
6. **DER-Side Protection Review (`DPS-07 Rev 2 §4.3`) & Pre-Backfeed Inverter Isolation Protocol (`ISA`):**
   - *Basis:* `CX-HB-03` records no `DPS-07 §4.3` DER-side protection review by Distribution Protection Engineering (and any change to `CSB-1` main breaker/GFPE requires DPE review), and the `ISA` requires all 12 inverters to stay disabled with zero parallel operation during backfeed.
   - *Required Action & Responsible Party:* **Halbray / Tamsworth** must submit updated equipment schedules/protective-device data to **Distribution Protection Engineering (N. Achterberg, P.E.)** for `DPS-07 §4.3` clearance and provide a written pre-start inverter lock-out/isolation procedure so **Distribution Operations** can issue its switching order once prerequisites clear.

#### 3. Subsequent Permission to Operate (PTO) Prerequisites (Not Blocking Backfeed)
- Before future PTO (parallel operation), Halbray will still require a formal witness-test determination and required on-site witness test plus manufacturer Certificates of Conformance (`ENG-PRC-014 Rev 3 §4.1–§4.3`, since `CSB-1`/`ACP`/`AD` protective devices are not on `CEL-2025-Q2`), and SOC Shift Supervisor confirmation of live SCADA telemetry (`TCS-02 §5`).