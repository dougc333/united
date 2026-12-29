# Correct tables: 20 checked training answers

dc looked at all 20 pages beside their PDF pages and marked every one as correct on 25 December 2026.

> This is the same comparison of Docling and PyMuPDF as before. There, it showed which pages were hard, because the two disagreed. Here it works the other way around: where they agree, the table can be trusted as a training answer.

## Which software made these tables

No AI language model wrote them. Each table was read twice:

1. **PyMuPDF 1.28.2 and our own code.** PyMuPDF gives the words stored in the PDF and the lines drawn on the page. For a table with a full grid, its table finder (`find_tables`, drawn lines only) gives the cells. For a table with lines between the rows only, our own code finds the columns from where the text starts. The table below is this one.
2. **Docling**, run on Colab in December 2026 with text recognition from pictures (OCR) off, installed from the GitHub copy `dougc333/docling`. The exact version wasn't saved with the output; this repository's own requirements name 2.126.0. It finds rows and columns with its own layout and table models, which are neural networks but not language models. It didn't use the first reader's result.

**When they count as the same:** at least 97% of the cells hold the same text, spaces and punctuation aside. The rule compares what is in the cells, not each cell's position. Before that comparison, the words in Docling's cells are put in the order PyMuPDF gives them. On these 20 pages all cells had the same text.


## 1. 2026-TX-EG-H4527-054-000-ES, page 8

- **Document:** `pdfs/www.uhc.com/communityplan/assets/plandocuments/2026/enrollmentkit/es/2026-TX-EG-H4527-054-000-ES.pdf`
- **Checked:** correct, dc, 25 December 2026
- **Read by:** lines between the rows, our own code, and Docling agrees

![PDF page 1](correct_tables/01.jpg)

<table><tr><td colspan=2>Beneficios adicionales del plan</td><td></td></tr>
<tr><td rowspan=2>Servicios para la vista</td><td>Examen de la vista de rutina</td><td>$0 de copago, por un examen de la vista de rutina cada año para proteger la vista y la salud</td></tr>
<tr><td>Artículos para la vista de rutina</td><td>Una asignación de $350 cada año para 1 par de marcos o lentes de contacto · Lentes con receta estándar gratuitos, incluso los lentes monofocales, bifocales, trifocales y progresivos de Nivel I (estándar) — todos con un revestimiento resistente a rayaduras · Acceso a una de las redes nacionales más grandes de Medicare Advantage de proveedores de servicios para la vista y de proveedores de tiendas minoristas · Artículos para la vista disponibles a través de proveedores en Internet, incluso Warby Parker y GlassesUSA · Usted es responsable de todos los costos de los artículos para la vista de proveedores fuera de la red de UnitedHealthcare Vision</td></tr>
<tr><td colspan=2>Programa de acondicionamiento físico</td><td>$0 de copago Su programa de acondicionamiento físico le ayuda a mantenerse activo y conectado en el gimnasio, desde su domicilio o en su comunidad. Está disponible para usted sin costo e incluye: · Membresía gratuita a gimnasios en los sitios principales · Acceso a una amplia red nacional de centros de acondicionamiento físico y gimnasios · Videos de ejercicios a pedido y clases de acondicionamiento físico en vivo por Internet · Actividades para ejercitar la memoria por Internet</td></tr>
<tr><td>Transporte de rutina</td><td></td><td>$0 de copago por 48 viajes en una sola dirección, desde o hacia citas médicas aprobadas y farmacias</td></tr>
</table>

## 2. 2026-DC-EG-H2406-053-000-EN, page 28

- **Document:** `pdfs/www.uhc.com/communityplan/assets/plandocuments/2026/enrollmentkit/en/2026-DC-EG-H2406-053-000-EN.pdf`
- **Checked:** correct, dc, 25 December 2026
- **Read by:** full grid, `find_tables`, and Docling agrees

![PDF page 2](correct_tables/02.jpg)

<table><tr><td>Health need or concern</td><td>Services you may need</td><td>Your costs for in-network providers</td><td>Limitations, exceptions, &amp; benefit information (rules about benefits)</td></tr>
<tr><td>You need help living at home (continued on next page)</td><td>Elderly and Persons with Physical Disabilities (EPD) waiver program services The EPD waiver offers a combination of in-home or community-based support services, which include: Case management: assistance with obtaining or coordinating health care services Personal care aide services: assistance with activities of daily living, such as dressing, eating, toileting, etc. Adult day health programs: non-residential services and supports promoting community inclusion and community-based care Respite care: assistance with daily needs when a primary caregiver is absent or unavailable</td><td>$0</td><td>To be eligible for the EPD waiver, you must: • Be a resident of the District of Columbia • Be a U.S. citizen or hold legal immigration status • Be eligible to receive DC Medicaid, with an income of less than 300% SSI or be eligible for spend down • Have no more than $4,000 in countable assets • Require assistance with activities of daily living • Meet the “level of care” established for the waiver Contact your care team for assistance applying for EPD waiver benefits.</td></tr>
</table>

## 3. Prior_Auth_MCORE_2026, page 7

- **Document:** `pdfs/www.uhc.com/communityplan/online_documents/ovation/pdf/mapd/en/2026/Prior_Auth_MCORE_2026.pdf`
- **Checked:** correct, dc, 25 December 2026
- **Read by:** full grid, `find_tables`, and Docling agrees

![PDF page 3](correct_tables/03.jpg)

<table><tr><td>PA Criteria</td><td>Criteria Details</td></tr>
<tr><td>Indications</td><td>All Medically-accepted Indications.</td></tr>
<tr><td>Off-Label Uses</td><td>N/A</td></tr>
<tr><td>Exclusion Criteria</td><td>N/A</td></tr>
<tr><td>Required Medical Information</td><td>Pulmonary arterial hypertension (PAH): Diagnosis of PAH AND PAH is symptomatic AND One of the following: A) Diagnosis of PAH was confirmed by right heart catheterization or B) Patient is currently on any therapy for the diagnosis of PAH. Chronic thromboembolic pulmonary hypertension (CTEPH): One of the following: A) Both of the following: 1) Diagnosis of inoperable or persistent/recurrent CTEPH and 2) CTEPH is symptomatic OR B) Patient is currently on any therapy for the diagnosis of CTEPH.</td></tr>
<tr><td>Age Restrictions</td><td>N/A</td></tr>
<tr><td>Prescriber Restrictions</td><td>PAH, CTEPH: Prescribed by or in consultation with a pulmonologist or cardiologist.</td></tr>
<tr><td>Coverage Duration</td><td>PAH, CTEPH: plan year</td></tr>
<tr><td>Other Criteria</td><td>N/A</td></tr>
<tr><td>Prerequisite Therapy Required</td><td>Criteria DOES require use of a prerequisite Part D drug.</td></tr>
</table>

## 4. 2026-IN-EG-H2385-003-000-EN, page 18

- **Document:** `pdfs/www.uhc.com/communityplan/assets/plandocuments/2026/enrollmentkit/en/2026-IN-EG-H2385-003-000-EN.pdf`
- **Checked:** correct, dc, 25 December 2026
- **Read by:** lines between the rows, our own code, and Docling agrees

![PDF page 4](correct_tables/04.jpg)

<table><tr><td>Frequently asked questions</td><td>Answers</td></tr>
<tr><td>What’s prior authorization?</td><td>Prior authorization means an approval from UHC PathWays Dual Care IN-S1 (PPO D-SNP) to seek services outside of our network or to get services not routinely covered by our network before you get the services. UHC PathWays Dual Care IN-S1 (PPO D-SNP) may not cover the service, procedure, item, or drug if you don’t get prior authorization. If you need urgent or emergency care or out-of-area dialysis services, you don’t need to get prior authorization first. UHC PathWays Dual Care IN-S1 (PPO D-SNP) can provide you or your provider with a list of services or procedures that require you to get prior authorization from UHC PathWays Dual Care IN-S1 (PPO D-SNP) before the service is provided. Refer to Chapter 3, of the Evidence of Coverage to learn more about prior authorization. Refer to the Benefits Chart in Chapter 4 of the Evidence of Coverage to learn which services require a prior authorization. If you have questions about whether prior authorization is required for specific services, procedures, items, or drugs, call Customer Service at the numbers listed at the bottom of this page for help.</td></tr>
</table>

## 5. Sample-Medical-Policy-GA-IEX-2026, page 43

- **Document:** `pdfs/www.uhc.com/content/dam/uhcdotcom/en/iex-marketplace/sample-medical-policy/Sample-Medical-Policy-GA-IEX-2026.pdf`
- **Checked:** correct, dc, 25 December 2026
- **Read by:** full grid, `find_tables`, and Docling agrees

![PDF page 5](correct_tables/05.jpg)

<table><tr><td colspan=2>Amounts which you are required to pay as shown below in the Schedule of Benefits are based on Allowed Dental Amounts.</td></tr>
<tr><td>What Are the Benefit Description and Frequency Limitations?</td><td>Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment.</td></tr>
<tr><td>Re-cement or re-bond fixed retainer - mandibular. Repair of fixed retainer, includes reattachment - maxillary. Repair of fixed retainer, includes reattachment - mandibular.</td><td></td></tr>
</table>

## 6. 2026-IN-EG-H2385-003-000-EN, page 17

- **Document:** `pdfs/www.uhc.com/communityplan/assets/plandocuments/2026/enrollmentkit/en/2026-IN-EG-H2385-003-000-EN.pdf`
- **Checked:** correct, dc, 25 December 2026
- **Read by:** lines between the rows, our own code, and Docling agrees

![PDF page 6](correct_tables/06.jpg)

<table><tr><td>Frequently asked questions</td><td>Answers</td></tr>
<tr><td>Where’s UHC PathWays Dual Care IN-S1 (PPO D-SNP) available?</td><td>The service area for this plan includes: Adams, Allen, Bartholomew, Benton, Blackford, Boone, Brown, Carroll, Cass, Clark, Clay, Clinton, Crawford, Daviess, Dearborn, Decatur, DeKalb, Delaware, Dubois, Elkhart, Fayette, Floyd, Fountain, Franklin, Fulton, Gibson, Grant, Greene, Hamilton, Hancock, Harrison, Hendricks, Henry, Howard, Huntington, Jackson, Jasper, Jay, Jefferson, Jennings, Johnson, Knox, Kosciusko, La Porte, Lagrange, Lake, Lawrence, Madison, Marion, Marshall, Martin, Miami, Monroe, Montgomery, Morgan, Newton, Noble, Ohio, Orange, Owen, Parke, Perry, Pike, Porter, Posey, Pulaski, Putnam, Randolph, Ripley, Rush, Scott, Shelby, Spencer, St. Joseph, Starke, Steuben, Sullivan, Switzerland, Tippecanoe, Tipton, Union, Vanderburgh, Vermillion, Vigo, Wabash, Warren, Warrick, Washington, Wayne, Wells, White, Whitley Counties, Indiana. You must live in one of these areas to join the plan. Call Customer Service at the numbers listed at the bottom of this page for more information about whether the plan is available where you live.</td></tr>
</table>

## 7. NM-Medicaid-TurquoiseCare-Handbook-ES, page 124

- **Document:** `pdfs/www.uhc.com/communityplan/assets/plandocuments/handbook/es/NM-Medicaid-TurquoiseCare-Handbook-ES.pdf`
- **Checked:** correct, dc, 25 December 2026
- **Read by:** lines between the rows, our own code, and Docling agrees

![PDF page 7](correct_tables/07.jpg)

<table><tr><td colspan=3>Centros de Servicios de Salud para Indígenas en el área de Albuquerque (continuación)</td></tr>
<tr><td>Santa Clara Health Center</td><td>Route 5, Box 446 Espanola, NM 87532</td><td>505-753-9421</td></tr>
<tr><td>Santa Fe Indian Center</td><td>1700 Cerrillos Road Santa Fe, NM 87501</td><td></td></tr>
<tr><td>Santo Domingo Behavioral Health</td><td>10 Tesuque Street Santo Domingo Pueblo, NM 81052</td><td>505-465-2733</td></tr>
<tr><td>Southern Ute Tribal Clinic</td><td>69 Capote Dr Ignacio, CO 81137</td><td>970-563-4581</td></tr>
<tr><td>Taos/Picuris Service Unit</td><td>1090 Goat Springs Road Taos, NM 87571</td><td>575-758-6977</td></tr>
<tr><td>Taos Pueblo Health and Community Services Division</td><td>Day School Road 716 Taos, NM 87571</td><td>575-758-7824</td></tr>
<tr><td>To’hajiilee Behavioral Health</td><td>I-40, Exit 131, North 3 miles To’hajiilee, NM 87026</td><td>505-833-1571</td></tr>
<tr><td>Ute Mountain Ute Health Center</td><td>Rousting Willow Complex D Towaoc, CO 81334</td><td>970-565-4441</td></tr>
<tr><td>Ysleta Del Sur Pueblo Community Health Center</td><td>9314 Juanchido Lane El Paso, TX 79907</td><td>915-858-1076</td></tr>
<tr><td>Zia Health Clinic</td><td>155 B Capital Square Drive Zia Pueblo, NM 87053</td><td>505-867-5258</td></tr>
<tr><td>Zuni Indian Hospital</td><td>Route 301 North, B Street P.O. Box 467, Zuni, NM 87327</td><td>505-782-7405</td></tr>
<tr><td>Zuni Pueblo Division of Health Services</td><td>1203 B State Highway 53 Zuni, NM 87327</td><td>505-782-7233</td></tr>
</table>

## 8. 2025-star-ratings-technical-notes, page 205

- **Document:** `pdfs/www.cms.gov/files/document/2025-star-ratings-technical-notes.pdf`
- **Checked:** correct, dc, 25 December 2026
- **Read by:** full grid, `find_tables`, and Docling agrees

![PDF page 8](correct_tables/08.jpg)

<table><tr><td>HPMS Field Label</td><td>Field Description</td></tr>
<tr><td>Contract Number</td><td>The contract number associated with the data</td></tr>
<tr><td>Organization Marketing Name</td><td>The name the contract markets to members</td></tr>
<tr><td>Contract Name</td><td>The name the contract is known by in HPMS</td></tr>
<tr><td>Parent Organization</td><td>The parent organization of the contract</td></tr>
<tr><td>Disaster Flag 2023</td><td>Indicates if the contract was affected by a 2023 disaster or not (valid values “Affected”, “Not Affected” or “Too New“)</td></tr>
<tr><td>Total Cnty in SA 2023</td><td>The total number of counties in the contract’s 2023 service area (SA)</td></tr>
<tr><td>Num Cnty IA 2023</td><td>The number of counties from the contract’s total SA designated as FEMA Individual Assistance (IA) counties in a 2023 disaster</td></tr>
<tr><td>IA Enrolled 2023</td><td>The number of members residing in the contract SA designated FEMA IA counties in a 2023 disaster</td></tr>
<tr><td>Total Enrolled 2023</td><td>The total number of members residing in the contract’s 2023 SA</td></tr>
<tr><td>IA % 2023</td><td>The percent of members living in IA areas in a 2023 disaster (IA Enrolled)/(Total Enrolled)</td></tr>
<tr><td>IA % Rounded 2023</td><td>The percent of members living in IA areas in a 2023 disaster rounded to an integer</td></tr>
<tr><td>&gt;25% 2023</td><td>Flag that indicates if the contract has met the 25% threshold for 2023 disasters (Yes: &gt;= 25 %, No: &lt;25%)</td></tr>
<tr><td>&gt;60% 2023</td><td>Flag that indicates if the contract has met the 60% threshold for 2023 disasters (Yes: &gt;= 60 %, No: &lt;60%)</td></tr>
<tr><td>Disaster Flag 2022</td><td>Indicates if the contract was affected by a 2022 disaster or not (valid values “Affected”, “Not Affected” or “Too New“)</td></tr>
<tr><td>Total Cnty in SA 2022</td><td>The total number of counties in the contract’s 2022 service area (SA)</td></tr>
<tr><td>Num Cnty IA 2022</td><td>The number of counties from the contract’s total SA designated as FEMA Individual Assistance (IA) counties in a 2022 disaster</td></tr>
<tr><td>IA Enrolled 2022</td><td>The number of members residing in the contract SA designated FEMA IA counties in a 2022 disaster</td></tr>
<tr><td>Total Enrolled 2022</td><td>The total number of members residing in the contract’s 2022 SA</td></tr>
<tr><td>IA % 2022</td><td>The percent of members living in IA areas in a 2022 disaster (IA Enrolled)/(Total Enrolled)</td></tr>
<tr><td>IA % Rounded 2022</td><td>The percent of members living in IA areas in a 2022 disaster rounded to an integer</td></tr>
<tr><td>&gt;=25% 2022</td><td>Flag that indicates if the contract has met the 25% threshold for 2022 disasters (Yes: &gt;= 25 %, No: &lt;25%)</td></tr>
</table>

## 9. FL-SMMC-Handbook-EN, page 97

- **Document:** `pdfs/www.uhc.com/communityplan/assets/plandocuments/handbook/en/FL-SMMC-Handbook-EN.pdf`
- **Checked:** correct, dc, 25 December 2026
- **Read by:** lines between the rows, our own code, and Docling agrees

![PDF page 9](correct_tables/09.jpg)

<table><tr><td>Service</td><td>Description</td><td>Coverage/Limitations</td><td>Prior authorization</td></tr>
<tr><td>Home Visit by a Clinical Social Worker</td><td>Various.</td><td>One additional visit per day. For members ages 21 and older.</td><td>No</td></tr>
<tr><td colspan=4>Expanded benefits – Pathways to prosperity</td></tr>
<tr><td>Housing Assistance</td><td>Services that support a member in the preparation for and transition into housing.</td><td>Assistance to all enrollees seeking safe and stable housing.</td><td>No</td></tr>
<tr><td>Housing Assistance</td><td>Peer support promoting skills for coping with and managing symptoms while utilizing natural resources and the preservation and enhancement of community living skills with the assistance of a peer support specialist.</td><td>Peer support to promote skills to support coping and managing housing needs.</td><td>No</td></tr>
<tr><td>Housing Assistance</td><td>Incidentals such as cash assistance for rental deposit(s), rent, utilities, moving expenses, etc.</td><td>Covering one-time incidentals like shut-off notices,moving expenses, rental deposits, utilities, etc.</td><td>No</td></tr>
<tr><td>Food Assistance</td><td>Medical nutrition group meals per diem; not otherwise specified.</td><td>Enrollees diagnosed with SMI who are discharged from a hospital or facility, access to 14 home-delivered meals per year.</td><td>No</td></tr>
</table>

## 10. Prior_Auth_MOHIO_2026, page 178

- **Document:** `pdfs/www.uhc.com/communityplan/online_documents/ovation/pdf/mapd/en/2026/Prior_Auth_MOHIO_2026.pdf`
- **Checked:** correct, dc, 25 December 2026
- **Read by:** full grid, `find_tables`, and Docling agrees

![PDF page 10](correct_tables/10.jpg)

<table><tr><td>PA Criteria</td><td>Criteria Details</td></tr>
<tr><td>Indications</td><td>All Medically-accepted Indications.</td></tr>
<tr><td>Off-Label Uses</td><td>N/A</td></tr>
<tr><td>Exclusion Criteria</td><td>N/A</td></tr>
<tr><td>Required Medical Information</td><td>Heterozygous familial hypercholesterolemia (HeFH), hypercholesterolemia, or Prevention of Cardiovascular (CV) Events in patients at increased risk for major adverse cardiovascular events (Initial): One of the following diagnoses: A) Heterozygous familial hypercholesterolemia (HeFH), B) Hypercholesterolemia, C) At increased risk for a major adverse CV event (e.g., cardiovascular death, myocardial infarction, stroke, or coronary revascularization). One of the following: (1) used as adjunct to statin therapy, (2) patient has intolerance to a statin, OR (3) patient has a contraindication to all statins. One of the following LDL-C values within the last 120 days: (1) LDL-C greater than or equal to 55 mg/dL with ASCVD or (2) LDL-C greater than or equal to 70 mg/dL without ASCVD.</td></tr>
<tr><td>Age Restrictions</td><td>N/A</td></tr>
<tr><td>Prescriber Restrictions</td><td>N/A</td></tr>
<tr><td>Coverage Duration</td><td>Initial, Reauth: Plan year</td></tr>
<tr><td>Other Criteria</td><td>HeFH or hypercholesterolemia, or Prevention of Cardiovascular (CV) Events in patients at increased risk for major adverse cardiovascular events (Reauth): Patient demonstrates positive clinical response to therapy. Patient continues to receive other lipid-lowering treatment (e.g., statins, ezetimibe) or patient has an inability to take other lipid-lowering therapy (e.g., statins, ezetimibe).</td></tr>
<tr><td>Prerequisite Therapy Required</td><td>Criteria DOES require use of a prerequisite Part D drug.</td></tr>
</table>

## 11. MTRO-NG-50100100-EPO-ZD-26-SILVER-NS-INN-DEP-25-Calendar-Year-2026, page 1

- **Document:** `pdfs/www.uhc.com/content/dam/uhcdotcom/en/shop-marketplace/ny/MTRO-NG-50100100-EPO-ZD-26-SILVER-NS-INN-DEP-25-Calendar-Year-2026.pdf`
- **Checked:** correct, dc, 25 December 2026
- **Read by:** full grid, `find_tables`, and Docling agrees

![PDF page 11](correct_tables/11.jpg)

<table><tr><td>Important Questions</td><td>Answers</td><td>Why This Matters:</td></tr>
<tr><td>What is the overall deductible?</td><td>$0</td><td>See the Common Medical Events chart below for your costs for services this plan covers.</td></tr>
<tr><td>Are there services covered before you meet your deductible?</td><td>No.</td><td>See the Common Medical Events chart below for your costs for services this plan covers.</td></tr>
<tr><td>Are there other deductibles for specific services?</td><td>Yes, Prescription drugs -- $200 per person does not apply to Tier 1 drugs. There are no other deductibles.</td><td>You must pay all of the costs for these services up to the specific deductible amount before this plan begins to pay for these services.</td></tr>
<tr><td>What is the out-of-pocket limit for this plan?</td><td>Network: $9,300 Individual / $18,600 Family</td><td>The out-of-pocket limit is the most you could pay in a year for covered services. If you have other family members in this plan, they have to meet their own out-of-pocket limits until the overall family out-of-pocket limit has been met.</td></tr>
<tr><td>What is not included in the out-of-pocket limit?</td><td>Premiums, balance-billing charges, and health care this plan doesn’t cover.</td><td>Even though you pay these expenses, they don&#x27;t count toward the out-of-pocket limit.</td></tr>
<tr><td>Will you pay less if you use a network provider?</td><td>Yes. See www.whyuhc.com/welcometouhc or call 1-800-444-6222 for a list of network providers.</td><td>This plan uses a provider network. You will pay less if you use a provider in the plan’s network. You will pay the most if you use an out-of-network provider, and you might receive a bill from a provider for the difference between the provider’s charge and what your plan pays (balance billing). Be aware, your network provider might use an out-of-network provider for some services (such as lab work). Check with your provider before you get services.</td></tr>
<tr><td>Do you need a referral to see a specialist?</td><td>No.</td><td>You can see the specialist you choose without a referral.</td></tr>
</table>

## 12. Prior_Auth_MOHIO_2026, page 160

- **Document:** `pdfs/www.uhc.com/communityplan/online_documents/ovation/pdf/mapd/en/2026/Prior_Auth_MOHIO_2026.pdf`
- **Checked:** correct, dc, 25 December 2026
- **Read by:** full grid, `find_tables`, and Docling agrees

![PDF page 12](correct_tables/12.jpg)

<table><tr><td>PA Criteria</td><td>Criteria Details</td></tr>
<tr><td>Indications</td><td>All Medically-accepted Indications.</td></tr>
<tr><td>Off-Label Uses</td><td>N/A</td></tr>
<tr><td>Exclusion Criteria</td><td>N/A</td></tr>
<tr><td>Required Medical Information</td><td>Initial: Diagnosis of moderate to severe vasomotor symptoms due to menopause. Prescriber attests that baseline serum alanine aminotransferase (ALT), serum aspartate aminotransferase (AST) and total bilirubin levels are less than 2 times the upper limit of normal (ULN) prior to initiating Lynkuet.</td></tr>
<tr><td>Age Restrictions</td><td>N/A</td></tr>
<tr><td>Prescriber Restrictions</td><td>N/A</td></tr>
<tr><td>Coverage Duration</td><td>Initial: 6 months. Reauth: Plan Year.</td></tr>
<tr><td>Other Criteria</td><td>Reauth: Patient demonstrates positive clinical response to therapy. Provider attests that patient&#x27;s liver tests will be closely monitored for abnormalities throughout therapy.</td></tr>
<tr><td>Prerequisite Therapy Required</td><td>Criteria DOES NOT require use of a prerequisite Part D drug.</td></tr>
</table>

## 13. The-Pandemic-Effect_Survey-Brief_FINAL, page 7

- **Document:** `pdfs/iwpr.org/wp-content/uploads/2022/03/The-Pandemic-Effect_Survey-Brief_FINAL.pdf`
- **Checked:** correct, dc, 25 December 2026
- **Read by:** full grid, `find_tables`, and Docling agrees

![PDF page 13](correct_tables/13.jpg)

<table><tr><td>Retirement Benefits</td><td>Overall</td><td>White</td><td>Black</td><td>Hispanic</td><td>All Other</td><td>HS/GED or Less</td><td>Some College or Associates</td><td>Bachelors</td><td>Graduate or Professional</td><td>Full-Time</td><td>Part-Time</td><td>Not currently employed</td><td>Straight</td><td>LGBTQ</td></tr>
<tr><td>Not important</td><td>4.6</td><td>4.7</td><td>6.9</td><td>2.8</td><td>4.3</td><td>6.8</td><td>2.7</td><td>2.2</td><td>5.7</td><td>3.5</td><td>6.3</td><td>5.3</td><td>3.8</td><td>8.1</td></tr>
<tr><td>Somewhat important</td><td>10.8</td><td>8.4</td><td>13.7</td><td>17.5</td><td>6.6</td><td>16.0</td><td>9.0</td><td>3.1</td><td>9.7</td><td>11.5</td><td>14.0</td><td>8.4</td><td>8.9</td><td>19.6</td></tr>
<tr><td>Important</td><td>27.3</td><td>28.7</td><td>28.7</td><td>20.4</td><td>32.1</td><td>31.4</td><td>28.7</td><td>24.3</td><td>14.7</td><td>29.6</td><td>28.8</td><td>23.6</td><td>26.8</td><td>29.6</td></tr>
<tr><td>Very important</td><td>57.4</td><td>58.2</td><td>50.7</td><td>59.3</td><td>57.0</td><td>45.9</td><td>59.5</td><td>70.3</td><td>70.0</td><td>55.5</td><td>50.9</td><td>62.6</td><td>60.5</td><td>42.7</td></tr>
<tr><td>Job Security</td><td>Overall</td><td>White</td><td>Black</td><td>Hispanic</td><td>All Other</td><td>HS/GED or Less</td><td>Some College or Associates</td><td>Bachelors</td><td>Graduate or Professional</td><td>Full-Time</td><td>Part-Time</td><td>Not currently employed</td><td>Straight</td><td>LGBTQ</td></tr>
<tr><td>Not important</td><td>4.5</td><td>3.3</td><td>9.7</td><td>4.9</td><td>3.7</td><td>7.4</td><td>3.1</td><td>3.6</td><td>0.1</td><td>1.2</td><td>6.2</td><td>8.1</td><td>4.1</td><td>6.2</td></tr>
<tr><td>Somewhat important</td><td>14.8</td><td>13.5</td><td>18.8</td><td>17.6</td><td>11.7</td><td>17.9</td><td>13.0</td><td>8.8</td><td>18.8</td><td>12.4</td><td>31.7</td><td>11.0</td><td>15.0</td><td>13.9</td></tr>
<tr><td>Important</td><td>27.3</td><td>28.7</td><td>24.8</td><td>22.1</td><td>32.9</td><td>25.5</td><td>30.5</td><td>31.5</td><td>18.8</td><td>27.2</td><td>32.2</td><td>25.4</td><td>25.6</td><td>35.1</td></tr>
<tr><td>Very important</td><td>53.4</td><td>54.5</td><td>46.7</td><td>55.5</td><td>51.7</td><td>49.3</td><td>53.5</td><td>56.2</td><td>62.3</td><td>59.3</td><td>30.0</td><td>55.5</td><td>55.2</td><td>44.9</td></tr>
<tr><td>Control Over Your Own Schedule</td><td>Overall</td><td>White</td><td>Black</td><td>Hispanic</td><td>All Other</td><td>HS/GED or Less</td><td>Some College or Associates</td><td>Bachelors</td><td>Graduate or Professional</td><td>Full-Time</td><td>Part-Time</td><td>Not currently employed</td><td>Straight</td><td>LGBTQ</td></tr>
<tr><td>Not important</td><td>10.2</td><td>9.9</td><td>14.3</td><td>12.1</td><td>3.2</td><td>18.8</td><td>6.3</td><td>1.9</td><td>5.1</td><td>10.0</td><td>14.3</td><td>8.7</td><td>10.2</td><td>10.2</td></tr>
<tr><td>Somewhat important</td><td>28.4</td><td>29.8</td><td>24.4</td><td>27.1</td><td>28.2</td><td>27.0</td><td>26.1</td><td>33.2</td><td>32.1</td><td>32.0</td><td>35.9</td><td>20.4</td><td>28.5</td><td>27.9</td></tr>
<tr><td>Important</td><td>25.7</td><td>23.1</td><td>33.9</td><td>24.1</td><td>31.9</td><td>24.0</td><td>31.4</td><td>26.7</td><td>14.1</td><td>30.6</td><td>25.4</td><td>19.3</td><td>25.6</td><td>26.2</td></tr>
<tr><td>Very important</td><td>35.8</td><td>37.2</td><td>27.4</td><td>36.7</td><td>36.8</td><td>30.3</td><td>36.2</td><td>38.3</td><td>48.6</td><td>27.5</td><td>24.4</td><td>51.6</td><td>35.8</td><td>35.8</td></tr>
</table>

## 14. 2026-AZ-EG-H0321-002-000-ES, page 26

- **Document:** `pdfs/www.uhc.com/communityplan/assets/plandocuments/2026/enrollmentkit/es/2026-AZ-EG-H0321-002-000-ES.pdf`
- **Checked:** correct, dc, 25 December 2026
- **Read by:** lines between the rows, our own code, and Docling agrees

![PDF page 14](correct_tables/14.jpg)

<table><tr><td>Beneficios</td><td colspan=2>Sistema de Contención de Costos del Cuidado de la Salud de Arizona (AHCCCS)</td><td>UHC Dual Complete AZ-S001 (HMO-POS D-SNP)</td></tr>
<tr><td></td><td>QMB+</td><td>SLMB+ or FBDE</td><td>En una sección anterior de esta guía se encuentran las tablas de beneficios con la cantidad que usted tiene que pagar.</td></tr>
<tr><td>Cuidado de los pies</td><td>Con cobertura</td><td>Con cobertura</td><td>Con cobertura</td></tr>
<tr><td>Cuidado de la salud a domicilio</td><td>Con cobertura</td><td>Con cobertura</td><td>Con cobertura</td></tr>
<tr><td>Cuidados paliativos</td><td>Con cobertura</td><td>Con cobertura</td><td>Con cobertura</td></tr>
<tr><td>Servicios hospitalarios para pacientes ambulatorios</td><td>Con cobertura</td><td>Con cobertura</td><td>Con cobertura</td></tr>
<tr><td>Diálisis renal</td><td>Con cobertura</td><td>Con cobertura</td><td>Con cobertura</td></tr>
<tr><td>Prótesis</td><td>Con cobertura</td><td>Con cobertura</td><td>Con cobertura</td></tr>
</table>

## 15. Prior_Auth_MOHIO_2026, page 130

- **Document:** `pdfs/www.uhc.com/communityplan/online_documents/ovation/pdf/mapd/en/2026/Prior_Auth_MOHIO_2026.pdf`
- **Checked:** correct, dc, 25 December 2026
- **Read by:** full grid, `find_tables`, and Docling agrees

![PDF page 15](correct_tables/15.jpg)

<table><tr><td>PA Criteria</td><td>Criteria Details</td></tr>
<tr><td>Indications</td><td>All Medically-accepted Indications.</td></tr>
<tr><td>Off-Label Uses</td><td>N/A</td></tr>
<tr><td>Exclusion Criteria</td><td>N/A</td></tr>
<tr><td>Required Medical Information</td><td>Mantle Cell Lymphoma (MCL): Diagnosis of MCL. Disease is one of the following: a) relapsed, or b) refractory. Patient has received at least two prior systemic therapies [e.g., chemotherapy] for MCL, one of which is a Bruton Tyrosine Kinase (BTK) inhibitor therapy [e.g., Calquence (acalabrutinib), Imbruvica (ibrutinib)]. Chronic Lymphocytic Leukemia (CLL)/Small Lymphocytic Lymphoma (SLL): Diagnosis of one of the following: a) CLL, or b) SLL. Patient has previously been treated with a covalent BTK inhibitor [e.g., Calquence (acalabrutinib), Imbruvica (ibrutinib)].</td></tr>
<tr><td>Age Restrictions</td><td>N/A</td></tr>
<tr><td>Prescriber Restrictions</td><td>N/A</td></tr>
<tr><td>Coverage Duration</td><td>Plan year</td></tr>
<tr><td>Other Criteria</td><td>Approve for continuation of prior therapy if within the past 120 days.</td></tr>
<tr><td>Prerequisite Therapy Required</td><td>Criteria DOES require use of a prerequisite Part D drug.</td></tr>
</table>

## 16. 2026-KY-EG-H1889-030-000-EN, page 21

- **Document:** `pdfs/www.uhc.com/communityplan/assets/plandocuments/2026/enrollmentkit/en/2026-KY-EG-H1889-030-000-EN.pdf`
- **Checked:** correct, dc, 25 December 2026
- **Read by:** lines between the rows, our own code, and Docling agrees

![PDF page 16](correct_tables/16.jpg)

<table><tr><td>Benefits</td><td>Medicaid</td><td>UHC Dual Complete KY-S3 (PPO D-SNP)</td></tr>
<tr><td>Outpatient Hospital Services</td><td>Covered</td><td>Covered</td></tr>
<tr><td>Renal Dialysis</td><td>Covered</td><td>Covered</td></tr>
<tr><td>Prosthetic Devices</td><td>Covered</td><td>Covered</td></tr>
</table>

## 17. Prior_Auth_MCORE_2026, page 144

- **Document:** `pdfs/www.uhc.com/communityplan/online_documents/ovation/pdf/mapd/en/2026/Prior_Auth_MCORE_2026.pdf`
- **Checked:** correct, dc, 25 December 2026
- **Read by:** full grid, `find_tables`, and Docling agrees

![PDF page 17](correct_tables/17.jpg)

<table><tr><td>PA Criteria</td><td>Criteria Details</td></tr>
<tr><td>Indications</td><td>All Medically-accepted Indications.</td></tr>
<tr><td>Off-Label Uses</td><td>N/A</td></tr>
<tr><td>Exclusion Criteria</td><td>N/A</td></tr>
<tr><td>Required Medical Information</td><td>Breast Cancer: All of the following: A) Diagnosis of breast cancer, B) Disease is human epidermal growth factor receptor 2-positive (HER2+), AND C) One of the following: 1) All of the following: a) Disease is recurrent or stage IV breast cancer, b) Disease is hormone receptor positive (HR+), and c) Used in combination with an aromatase inhibitor [eg, Aromasin (exemestane), Femara (letrozole), Arimedex (anastrozole)], OR 2) Both of the following: a) One of the following: i) Disease is recurrent or stage IV breast cancer, or ii) Breast cancer is unresponsive to preoperative systemic therapy (e.g., chemotherapy), and b) Used in combination with trastuzumab or Xeloda (capecitabine).</td></tr>
<tr><td>Age Restrictions</td><td>N/A</td></tr>
<tr><td>Prescriber Restrictions</td><td>N/A</td></tr>
<tr><td>Coverage Duration</td><td>Plan year</td></tr>
<tr><td>Other Criteria</td><td>Approve for continuation of prior therapy if within the past 120 days.</td></tr>
<tr><td>Prerequisite Therapy Required</td><td>Criteria DOES require use of a prerequisite Part D drug.</td></tr>
</table>

## 18. 2026-TX-EG-H4527-054-000-EN, page 6

- **Document:** `pdfs/www.uhc.com/communityplan/assets/plandocuments/2026/enrollmentkit/en/2026-TX-EG-H4527-054-000-EN.pdf`
- **Checked:** correct, dc, 25 December 2026
- **Read by:** lines between the rows, our own code, and Docling agrees

![PDF page 18](correct_tables/18.jpg)

<table><tr><td colspan=3>Additional plan benefits</td></tr>
<tr><td>Routine dental benefits Covered in and out-of-network.</td><td>Preventive and comprehensive services</td><td>$3,000 allowance for all covered dental services* $0 copay for covered preventive and comprehensive services like cleanings, fillings, crowns, bridges and dentures · No annual deductible · Access to one of the largest national dental networks · Freedom to see any dentist</td></tr>
<tr><td rowspan=2>Vision services</td><td>Routine eye exam</td><td>$0 copay for a routine eye exam each year to help protect your eyesight and health</td></tr>
<tr><td>Routine eyewear</td><td>$350 allowance every year for 1 pair of frames or contacts · Free standard prescription lenses including single vision, bifocals, trifocals and Tier I (standard) progressives — all with scratch-resistant coating · Access to one of Medicare Advantage’s largest national networks of vision providers and retail providers · Eyewear available from many online providers, including Warby Parker and GlassesUSA · You are responsible for all eyewear costs from providers outside of the UnitedHealthcare Vision network</td></tr>
<tr><td colspan=2>Fitness program</td><td>$0 copay Your fitness program helps you stay active and connected at the gym, from home or in your community. It’s available to you at no cost and includes: · Free gym membership at core locations · Access to a large national network of gyms and fitness locations · On-demand workout videos and live streaming fitness classes · Online memory fitness activities</td></tr>
<tr><td colspan=2>Routine transportation</td><td>$0 copay for 48 one-way trips to or from approved medically related appointments and pharmacies</td></tr>
</table>

## 19. Physical_Activity_Guidelines_2nd_edition, page 40

- **Document:** `pdfs/odphp.health.gov/sites/default/files/2019-09/Physical_Activity_Guidelines_2nd_edition.pdf`
- **Checked:** correct, dc, 25 December 2026
- **Read by:** full grid, `find_tables`, and Docling agrees

![PDF page 19](correct_tables/19.jpg)

<table><tr><td>Outcome</td><td>Population</td><td>Benefit</td><td>Acute</td><td>Habitual</td></tr>
<tr><td rowspan=3>Cognition</td><td>Children ages 6 to 13 years</td><td>Improved cognition (performance on academic achievement tests, executive function, processing speed, memory)</td><td>▪</td><td>▪</td></tr>
<tr><td>Adults</td><td>Reduced risk of dementia (including Alzheimer’s disease)</td><td></td><td>▪</td></tr>
<tr><td>Adults older than age 50 years</td><td>Improved cognition (executive function, attention, memory, crystallized intelligence,* processing speed)</td><td></td><td>▪</td></tr>
<tr><td>Quality of life</td><td>Adults</td><td>Improved quality of life</td><td></td><td>▪</td></tr>
<tr><td>Depressed mood and depression</td><td>Children ages 6 to 17 years and adults</td><td>Reduced risk of depression Reduced depressed mood</td><td></td><td>▪</td></tr>
<tr><td rowspan=2>Anxiety</td><td>Adults</td><td>Reduced short-term feelings of anxiety (state anxiety)</td><td>▪</td><td></td></tr>
<tr><td>Adults</td><td>Reduced long-term feelings and signs of anxiety (trait anxiety) for people with and without anxiety disorders</td><td></td><td>▪</td></tr>
<tr><td rowspan=2>Sleep</td><td>Adults</td><td>Improved sleep outcomes (increased sleep efficiency, sleep quality, deep sleep; reduced daytime sleepiness, frequency of use of medication to aid sleep)</td><td></td><td>▪</td></tr>
<tr><td>Adults</td><td>Improved sleep outcomes that increase with duration of acute episode</td><td>▪</td><td></td></tr>
</table>

## 20. 2026-OH-EG-H1285-001-000-ES, page 26

- **Document:** `pdfs/www.uhc.com/communityplan/assets/plandocuments/2026/enrollmentkit/es/2026-OH-EG-H1285-001-000-ES.pdf`
- **Checked:** correct, dc, 25 December 2026
- **Read by:** lines between the rows, our own code, and Docling agrees

![PDF page 20](correct_tables/20.jpg)

<table><tr><td>Beneficios</td><td>Medicaid</td><td>UHC Dual Complete OH-S2 (HMO D-SNP)</td></tr>
<tr><td>Suministros y Servicios para la Diabetes</td><td>Con cobertura</td><td>Con cobertura</td></tr>
<tr><td>Equipo Médico Duradero</td><td>Con cobertura</td><td>Con cobertura</td></tr>
<tr><td>Cuidado de los Pies</td><td>Con cobertura</td><td>Con cobertura</td></tr>
<tr><td>Cuidado de Asistencia Médica a Domicilio</td><td>Con cobertura</td><td>Con cobertura</td></tr>
<tr><td>Cuidados para Enfermos Terminales</td><td>Con cobertura</td><td>Con cobertura</td></tr>
<tr><td>Servicios Hospitalarios para Pacientes Ambulatorios</td><td>Con cobertura</td><td>Con cobertura</td></tr>
<tr><td>Diálisis Renal</td><td>Con cobertura</td><td>Con cobertura</td></tr>
<tr><td>Prótesis</td><td>Con cobertura</td><td>Con cobertura</td></tr>
<tr><td>Servicios Dentales Adicionales</td><td>Con cobertura</td><td>Con cobertura</td></tr>
<tr><td>Cuidado de los Pies Adicional</td><td>Sin cobertura</td><td>Con cobertura</td></tr>
<tr><td>Planificación Familiar</td><td>Con cobertura</td><td>Con cobertura limitada</td></tr>
<tr><td>Servicios para la Vista Adicionales</td><td>Con cobertura</td><td>Con cobertura</td></tr>
<tr><td>Servicios a Domicilio y en Community Based (HCBS)</td><td>Con cobertura</td><td>Sin cobertura</td></tr>
<tr><td>Artículos de Venta Sin Receta</td><td>Con cobertura</td><td>Con cobertura</td></tr>
<tr><td>Examen Médico para una Oferta de Empleo</td><td>Con cobertura</td><td>Sin cobertura</td></tr>
<tr><td>Cuidado Antes y Después del Parto</td><td>Con cobertura</td><td>Sin cobertura</td></tr>
<tr><td>Healthchek</td><td>Con cobertura</td><td>Sin cobertura</td></tr>
<tr><td>Adicción a Drogas y Alcohol</td><td>Con cobertura</td><td>Con cobertura</td></tr>
<tr><td>Acupuntura</td><td>Con cobertura</td><td>Con cobertura limitada</td></tr>
</table>
