I have completed the independent engineering verification of **Package A Verification Register Item 048** (Block B plant-room shoring design, Submittal **31-SH-B Rev.1** sealed 06/11/2026 as supplemented by **Rev.2** under letter **KE-L-2026-0713** sealed 07/13/2026) under the name **A. Vance**, dated **07/20/2026**, and issued the verification memorandum addressed to **Rachel Marlbeck** on the attached memorandum form at:

- **Deliverable**: `/filesystem/Thelbridge_Verification_Memo_Item048_BlockB.docx`

---

### 1. Basis Applied
Verification was performed against:
- **Kelbrook Geotechnical Report `KGI-2024-0417 Rev.2`** (02/14/2025, §§5–9), **Appendix A Boring Logs & Groundwater Monitoring `B-01` to `B-09`** (19 rounds, 11/22/2024–06/28/2026), **Field Observation Report `KGI-FO-2026-0528`** (05/28/2026), **Vantree Index Test Data** (`VMT-2024-0917-PkgA-INDEX`), and **Consolidation Test Report** (`VMT-2025-0109-CON`, ASTM D2435):
  - Upper engineered fill (El. 750.0 to El. 738.0 ft, 12 ft, $\gamma = 118\text{ pcf}$, $\phi' = 32^\circ$, $K_a = 0.307$) with unconfined shallow water table at **El. 742.0 ft** (logged range El. 741.6–742.4 ft).
  - Normally-consolidated **CL clay aquitard** (El. 738.0 to El. 720.0 ft, 18 ft, $\gamma = 120\text{ pcf}$, **GIR §6.3 undrained shear strength $S_u = 900\text{ to }1,100\text{ psf}$**, $C_c = 0.28$, $e_0 = 0.92$, $\sigma'_0 = 1,850\text{ psf}$, $\sigma'_p = 1,900\text{ psf}$, $\text{OCR} = 1.03$, $k \approx 10^{-8}\text{ cm/s}$).
  - Confined **SW-GW dense sand and gravel aquifer** below El. 720.0 ft ($\gamma = 130\text{ pcf}$, SPT $N = \text{REF} \ge 50/6\text{ in}$) with artesian piezometric head at **El. 738.0 ft** (logged range El. 737.7–738.3 ft in `B-04` inside Block B and `B-08`).
  - **GIR §8.2** (confined-aquifer base uplift and differential head across sheeting) and **GIR §9.6** (positive aquitard-penetration sealing; City of Columbus / Ohio EPA NPDES discharge permitting).
- **Design Basis Memorandum `CB-DBM-001 Rev.2`** (11/14/2025): **§6.2** base-heave $FS \ge 1.50$ using $0.9D$ resisting clay-plug weight; §§2–3 codes/standards (2024 OBC / IBC 2021, AISC 360-16, ACI 318-19, FHWA-IF-99-015, PTI DC35.1, USACE EM 1110-2-2504).
- **Submittal `31-DW-A Rev.1`** (Art. 1.2, 4.1–4.2 excluding Block B from Block A dewatering).
- **As-built structural & waterproofing records**: Sheets **`S-101 Rev.4`**, **`S-102 Rev.2`**, **`S-201 Rev.4`**, **`A-501 Rev.3`**, **`CB-STR-011`**, **`CB-GEO-004`**, **`RB-FPR-BB-2025`**, **`RBC-BB-PIR-2025`**, and **`WIR-WP-001`–`003`**.
- **Owner Directive** (R. Marlbeck, 07/06/2026) and **Progress Meeting Minutes No. 26** (07/10/2026, §26.5.2) barring excavation prior to written Thelbridge verification.

---

### 2. Summary of Key Findings & Working
1. **Base Heave (`R2.2`) & Relief Wells (`R2.1`)**:
   - Uncontrolled artesian head (El. 738.0 ft) under the 6.0-ft clay plug ($W = 720.0\text{ psf}$; $0.9W = 648.0\text{ psf}$) gives $u = 18.0 \times 62.4 = 1,123.2\text{ psf}$ and $FS = 648.0 / 1,123.2 = \mathbf{0.58}$ (fail). At target controlled head El. 726.5 ft ($u = 405.6\text{ psf}$), $FS = 648.0 / 405.6 = \mathbf{1.60 \ge 1.50}$ (arithmetic verified).
   - **Non-Compliant Stop-Work Trigger**: `R2.7` sets the `VW-B1–B3` stop-work trigger at **El. 727.0 ft** ($u = 436.8\text{ psf}$), which yields $FS = 648.0 / 436.8 = \mathbf{1.48 < 1.50}$, violating `CB-DBM-001` §6.2 (maximum compliant head is **El. 726.92 ft**).
   - **Missing Hydrogeology & Permitting**: `R2.1` provides zero aquifer permeability/transmissivity, drawdown or pumping-rate (gpm) calculations for `RW-B1–B4`, pump sizing or 100% standby/backup power (outage triggers rebound toward $FS = 0.58$), and no discharge routing or Ohio EPA NPDES / City of Columbus permit (`GIR §9.6`).
2. **Layered Lateral Loading Above Subgrade (`R2.3`)**:
   - Re-integrating layered effective stress ($q = 250\text{ psf}$, $K_{a1} = 0.307$, $K_{a2} = 0.390$, $c' = 0$) plus hydrostatic water pressure below El. 742.0 ft ($P_w = 7,987.2\text{ lb/ft}$) yields $P_{\text{soil}} = 11,622.2\text{ lb/ft}$ ($M_{\text{soil}} = 124,123\text{ ft-lb/ft}$ about El. 745.5), total $P_{\text{drive}} = 19,609\text{ lb/ft}$, $M_D = 237,275\text{ ft-lb/ft}$, and $\sigma_{v0} = 3,106\text{ psf}$ (matching Kesterline Table 2). However, Rev.2 Table 1 retains Rev.1 §§4.1–4.2 (obsolete $K_a = 0.333$, $p_q = 83\text{ psf}$) and omits adjacent permanent-structure loads and below-subgrade differential water head (`GIR §8.2`).
3. **CRITICAL FAILURE — Toe Embedment (`R2.4`), Tiebacks (`R2.5`) & Bending (`R2.6`) Using Unsubstantiated $S_u = 1,400\text{ psf}$**:
   - Rev.2 relies on $S_u = 1,400\text{ psf}$ carried from Rev.1 §3.2; **GIR §6.3 establishes $S_u = 900\text{–}1,100\text{ psf}$**. Recomputing `R2.4–R2.6` at $D = 6.5\text{ ft}$ (tip El. 719.5 ft) across the GIR range shows total failure:
     - **$S_u = 900\text{ psf}$**: $p_n = 494\text{ psf}$, **$FS_{\text{toe}} = 0.31$** (req. tip El. 702.8 ft), $T_h = 17,469\text{ lb/ft}$, $T_{\text{des}} = 111.5\text{ kips}$ ($FS_{\text{bond, SW-GW}} = 0.97$; proof $148.4 > 140\text{ kips}$), **$M_{\max} = 196.8\text{ kip-ft/ft} > M_{\text{allow}} = 121.3\text{ kip-ft/ft}$** ($FS_{\text{flex}} = 0.62$).
     - **$S_u = 1,000\text{ psf}$**: $p_n = 894\text{ psf}$, **$FS_{\text{toe}} = 0.56$** (req. tip El. 711.2 ft), $T_{\text{des}} = 100.5\text{ kips}$ ($FS_{\text{bond}} = 1.08$), **$M_{\max} = 166.0\text{ kip-ft/ft}$** ($FS_{\text{flex}} = 0.73$).
     - **$S_u = 1,100\text{ psf}$**: $p_n = 1,294\text{ psf}$, **$FS_{\text{toe}} = 0.81$** (req. tip El. 715.0 ft), $T_{\text{des}} = 89.4\text{ kips}$ ($FS_{\text{bond}} = 1.21$), **$M_{\max} = 137.0\text{ kip-ft/ft}$** ($FS_{\text{flex}} = 0.88$).
   - Furthermore, `R2.6` omits any web shear check despite Table 1's title, and `R2.7` deflection ($1.3\text{ in}$) rests on invalid $S_u = 1,400\text{ psf}$.
4. **CRITICAL FAILURE — Tieback Bond Zone Sits 100% in CL Clay**:
   - Anchors at El. 745.5 ft, $20^\circ$ below horizontal, with $25\text{ ft}$ free + $24\text{ ft}$ bond ($49\text{ ft}$ total) have their bond zone from **El. 736.95 ft to El. 728.74 ft** ($23.49\text{–}46.04\text{ ft}$ horizontal) — **100% inside the CL clay aquitard and 8.74 ft above SW-GW (El. 720.0 ft)**. Reaching El. 720.0 ft at $20^\circ$ requires $L_{\text{free}} \ge 74.56\text{ ft}$ ($L_{\text{total}} \ge 98.56\text{ ft}$, $92.6\text{ ft}$ horizontal). In clay ($5\text{–}10\text{ psi}$ bond), $Q_{\text{ult}} = 27.1\text{–}54.3\text{ kips}$, failing even Rev.2's $56.2\text{-kip}$ load.

---

### 3. Checks That Can vs. Cannot Be Carried Forward
- **Can Be Carried Forward As They Stand**: Rev.1 §§1–2 (codes/standards, deleting `31-DW-A`); §3.1 & §3.2 unit weights ($118/120/130\text{ pcf}$) and drained $\phi'$ ($32^\circ / 26^\circ$); §4.1 construction surcharge ($250\text{ psf}$, $10\text{-ft}$ setback outside built structures); §10.3 tendon hardware ($4 \times 0.6\text{-in}$ Gr. 270, $140\text{-kip}$ PTI design strength); §11.2 PZ-35 section properties; and §11.4 `(2) MC 12×50` wale flexure ($M_{\text{allow}} = 223\text{ kip-ft} > 78.6\text{ kip-ft}$ even at $T_h = 17.5\text{ kips/ft}$).
- **Partial / Re-Check Required**: Rev.2 `R2.2` arithmetic at El. 726.5 ft and `R2.3` above-subgrade arithmetic on stated inputs only.
- **Cannot Be Carried Forward**: Rev.1 §3.2 ($S_u = 1,400\text{ psf}$), §3.3 (blended profile), §4.2 ($p_q = 83\text{ psf}$), §4.4 ("no adjacent structures"), §8 (global overturning/sliding using dry Rev.1 loads and El. 722.0 toe), §11.3 (driveability checked only to El. 722.0 in clay, not refusal SW-GW $N \ge 50/6\text{ in}$), §§12–13 (retains `31-DW-A` / El. 722.0, omits vibration/interlock-seal specs & shoring drawings), §14.3(a)–(c), Rev.2 Table 1 (misnumbered section matrix), and Rev.2 `R2.1`, `R2.4`, `R2.5`, `R2.6`, `R2.7` (plus missing bearing-plate / anchor-head and web-shear checks).

---

### 4. Impact on Permanent Work Already Built at Block B
Releasing Kesterline's excavation against Block B permanent work built through 07/20/2026 (12-ft fill, 48 driven 16-in piles and pile caps, continuous 3.0-ft Blocks A/B Basement Mat cast 01/12/2026, Zone 2 topping/Drain K-6/CJ K-5 waterproofing, exterior basement walls cast 03/2026, and Level-2 slab cast 06/05/2026) would:
1. **Directly conflict with and require cutting/demolishing** a $68\text{ ft} \times 44\text{ ft}$ opening through the built 3.0-ft mat (`S-101 Rev.4` plots grids `H–L/3–5` inside mat `B–L/1–5`), severing Zone 2 topping, Drain K-6, CJ K-5 positive-side waterproofing, and exterior walls under built Level-1/2 slabs (note also that `S-201/4` cited on `S-101` for the plant-room boundary section does not exist on `S-201 Rev.4`).
2. **Undermine and destabilize the mat**, cutting $5.5\text{ ft}$ below mat underside El. 731.5 ft within the $1H:1V / 1.5H$ influence zone, violating `CB-STR-011` plate continuity, eroding its thin $655.2\text{ psf}$ uplift margin ($D/u = 1.07$), and breaching below-grade waterproofing under $10.5\text{ ft}$ of water head (compounding Item 056 C-4 seepage).
3. **Interfere with Block B piles/caps** (rows `C–G/3–5` immediately north of Grid H) through unmonitored sheet-pile driving vibrations, tieback drilling collisions ($46\text{–}92.6\text{ ft}$ horizontal reach), lateral bending, and pile-cap confinement loss.
4. **Induce site-wide aquifer-drawdown consolidation & downdrag**: Pumping `RW-B1–B4` down $11.5\text{ ft}$ reduces clay-base pore pressure by $717.6\text{ psf}$ ($\sim 359\text{ psf}$ avg. steady-state $\Delta\sigma'$ across the 18-ft NC clay where $\sigma'_p - \sigma'_0 \approx 50\text{ psf}$; $\sim 2.43\text{ in}$ ultimate steady-state potential), increasing Block B pile downdrag (Item 049) and threatening Block C footings already at $0.61\text{ in}$ against a $1.00\text{ in}$ total / $0.50\text{ in}$ differential limit (Item 051).
5. **Risk catastrophic toe kick-out or artesian blowout/piping** ($FS_{\text{toe}} = 0.31\text{–}0.81$; uncontrolled heave $FS = 0.58$).

---

### 5. Required Deliverables Before Excavation Start & Impact on 08/10/2026 Start
- **Disposition**: **NOT VERIFIED — Submittal 31-SH-B Rev.1 & Rev.2 (KE-L-2026-0713) REJECTED (Revise & Resubmit)**. Item 048 is **NOT closed**, and excavation is **NOT released**.
- **Impact on 08/10/2026 Start**: **Cannot proceed on 08/10/2026; excavation start must be HELD / POSTPONED** pending design resolution, permitting, well installation, and 72-hr piezometer stabilization ($\le \text{El. } 726.5\text{ ft}$).
- **Required Deliverables & Responsible Parties**:
  1. **Calloway Braddock Structural Engineers, LLC (EOR — G. Nash, PE)**: EOR structural interface/modification package resolving the plant-room vs. built Basement Mat conflict, `CB-STR-011` uplift/flexure, pile/cap clearances, and missing plant-room boundary section / cutoff detail.
  2. **Keil & Draycott Architects, LLC (AOR)**: Revised waterproofing, waterstop, and Zone 2 drainage continuity details (`A-501` / `S-102`) at the plant-room perimeter and `CJ K-5` / `Drain K-6` zone.
  3. **Kesterline Engineering, PC (B. Halvard, PE, via Rowan Bay)**: Consolidated, PE-sealed replacement Submittal `31-SH-B Rev.2/Rev.3` calculation package + stamped Shoring Drawings using GIR $S_u = 900\text{–}1,100\text{ psf}$, redesigned toe/bracing/wall section (with shear, bearing-plate, anchor-head, Sec. 8, SW-GW driveability, and aquitard-sealing checks), lateral support clear of clay and permanent foundations, `VW-B1–B3` stop-work trigger $\le \text{El. } 726.9\text{ ft}$, and reconciled §13 sequence.
  4. **Rowan Bay Constructors, Inc. (GC — S. Kendrow / M. Whitfield)**: Dedicated PE-sealed Block B Dewatering Plan (`31-DW-B`) with hydrogeologic/pump/drawdown calculations, 100% standby pump & backup power redundancy, and City of Columbus / Ohio EPA NPDES permits; plus a Structural Vibration & Permanent-Work Monitoring Plan.
  5. **Kelbrook Geotechnical, Inc. (A. Roscombe, PE) & Thelbridge (A. Vance)**: Kelbrook sign-off on drawdown consolidation/downdrag impacts (`Items 049/051`); Thelbridge written verification closure of **Item 048**, **Item 049**, and the **Item 056** groundwater component before mobilization.

---

### 6. Register Response to Record (Item 048)
- **Response / Disposition**: `NOT VERIFIED — Submittal 31-SH-B Rev.1 (sealed 06/11/2026) as supplemented by Rev.2 (KE-L-2026-0713, sealed 07/13/2026) is REJECTED (Revise & Resubmit). Excavation NOT released; 08/10/2026 start held. Design uses unsubstantiated Su = 1,400 psf instead of GIR §6.3 Su = 900–1,100 psf (yielding FS_toe = 0.31–0.81, tieback demand 89.4–111.5 kips, and PZ-35 bending failure M_max = 137.0–196.8 > 121.3 kip-ft/ft); tieback bond zone (El. 736.95–728.74) sits 100% in CL clay instead of SW-GW (< El. 720.0); VW-B1–B3 stop-work trigger (El. 727.0, FS = 1.48) violates DBM §6.2; relief wells lack hydrogeologic/pump/backup/NPDES basis; Table 1/Sec. 8/Sec. 13 contain unresolved errors; and design conflicts with as-built Block B permanent work (01/12/2026 basement mat, waterproofing, piles/caps, Block C settlement). See Verification Memorandum dated 07/20/2026.`
- **Response by**: `A. Vance (Thelbridge)`
- **Response date**: `07/20/2026`
- **Status**: **`Open`** *(Item NOT closed — verification withheld)*
- **Verification date**: `—`