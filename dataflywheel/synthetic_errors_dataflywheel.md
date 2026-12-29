# Synthetic errors in the data flywheel

**The red boxes mark where I changed what the model gets beside the picture.** The PDF and its picture are not damaged. The boxes are only in this file; the model never sees them.

How the errors are made (`dataflywheel/damage.py`, no model):

1. **Pick pages with a known answer.** Two unrelated readers, the lines drawn in the PDF and Docling, gave the same table. That table counts as the right answer.
2. **Draw a kind of damage at random for each page:** table 58%, garbled letters 14%, table and words 12%, words 8%, picture only 8%.
3. **Damage a copy of the draft and of the stored words.** A table gets one to three of these: two columns run together, a column cut in two, part of a column moved by a row, two rows run together, two cells swapped, or the table turned into loose text.
4. **Give the model the damaged copy with the clean picture,** and compare its tables with the right answer.

The errors on a page are numbered in the order they were made, and each one starts from the result of the one before. So “Before” is the right answer for error 1 only. The tables below show only the rows around an error, at most six, and long cells are cut off with “…”. `<<` stands for a cell merged with the one on its left, `^^` with the one above.

## How often each kind occurs

![Share of pages by kind of error for dev, test and the real hard pages](synthetic_errors/chart.png)

| Kind | Dev (88) | Test (158) | Real hard pages (3,383) |
|---|---|---|---|
| Table cells, columns or rows moved | 48 (55%) | 82 (52%) | 1,634 (48%) |
| Table and words | 16 (18%) | 17 (11%) | 290 (9%) |
| Words missing or doubled | 9 (10%) | 16 (10%) | 168 (5%) |
| Garbled letters | 8 (9%) | 26 (16%) | 928 (27%) |
| No stored text, picture only | 7 (8%) | 17 (11%) | 140 (4%) |
| Other mixed causes | 0 (0%) | 0 (0%) | 223 (7%) |

Most of the real pages with garbled letters only have symbols that the code does not know, such as a wheelchair.

## Dev pages (88)

These pages are used to improve the harness.

### Dev 1: UHC-Admin-Drug-Chart.pdf, page 9

**Kind:** Table and words

![dev page 1 with red boxes](synthetic_errors/243e561b14ab.jpg)

**Error 1:** two cells were swapped

Before:

| | | | | |
|---|---|---|---|---|
| Medication name | Therapeutic class | Code(s) | Specialty pharmacy | National ancillary network infusion provider(s) |
| Leqvio® | Cardiology | J1306 | Amber Specialty Pharmacy Orsini Pharmaceutical Services Vital Care Infusion Services | Palmetto Infusion Services Vital Care Infusion Services |
| Lumizyme® | Enzyme replacement therapy | J0221 | Accredo Health Group AllianceRx Walgreens Pharmacy Caremark (CVS Specialty) Option Care … | AleraCare FloMed Infusion Services Amerita |

After:

| | | | | |
|---|---|---|---|---|
| Medication name | Therapeutic class | Code(s) | Specialty pharmacy | National ancillary network infusion provider(s) |
| Leqvio® | Cardiology | J0221 | Amber Specialty Pharmacy Orsini Pharmaceutical Services Vital Care Infusion Services | Palmetto Infusion Services Vital Care Infusion Services |
| Lumizyme® | Enzyme replacement therapy | J1306 | Accredo Health Group AllianceRx Walgreens Pharmacy Caremark (CVS Specialty) Option Care … | AleraCare FloMed Infusion Services Amerita |

**Error 2:** one column was cut into two

Before:

| | | | | |
|---|---|---|---|---|
| Medication name | Therapeutic class | Code(s) | Specialty pharmacy | National ancillary network infusion provider(s) |
| Krystexxa® | Anti-gout agents | J2507 | Accredo Health Group Caremark (CVS Specialty) Optum Specialty Pharmacy | AleraCare CarePoint Infusion Center Palmetto Infusion Services |
| Lamzede® | Enzyme replacement therapy | J0217 | Eversana | Option Care Health |
| Lemtrada® | Multiple sclerosis | J0202 | Accredo Health Group Caremark (CVS Specialty) Optum Specialty Pharmacy | AleraCare FloMed Infusion Services Metro Infusion Center |
| Leqembi® | CNS agents | J0174 | CareMed | Option Care Health AleraCare FloMed Infusion Services |
| Leqvio® | Cardiology | J0221 | Amber Specialty Pharmacy Orsini Pharmaceutical Services Vital Care Infusion Services | Palmetto Infusion Services Vital Care Infusion Services |

After:

| | | | | | |
|---|---|---|---|---|---|
| Medication name | Therapeutic class | Code(s) | Specialty | pharmacy | National ancillary network infusion provider(s) |
| Krystexxa® | Anti-gout agents | J2507 | Accredo Health Group Caremark (CVS | Specialty) Optum Specialty Pharmacy | AleraCare CarePoint Infusion Center Palmetto Infusion Services |
| Lamzede® | Enzyme replacement therapy | J0217 | Eversana |  | Option Care Health |
| Lemtrada® | Multiple sclerosis | J0202 | Accredo Health Group Caremark (CVS | Specialty) Optum Specialty Pharmacy | AleraCare FloMed Infusion Services Metro Infusion Center |
| Leqembi® | CNS agents | J0174 | CareMed |  | Option Care Health AleraCare FloMed Infusion Services |
| Leqvio® | Cardiology | J0221 | Amber Specialty Pharmacy Orsini Pharmaceutical | Services Vital Care Infusion Services | Palmetto Infusion Services Vital Care Infusion Services |

**Error 3:** these words were removed everywhere on the page: (CVS AleraCare CarePoint Caremark Infusion Optum Pharmacy Specialty Specialty)

**Error 4:** this word was written twice each time: J1306

### Dev 2: Sample-Medical-Policy-MA-SHOP-Choice-EPO-2025.pdf, page 125

**Kind:** Table cells, columns or rows moved

![dev page 2 with red boxes](synthetic_errors/43cbea800450.jpg)

**Error 1:** two cells were swapped

Before:

| | | |
|---|---|---|
| Activity Marker | Activity Target | Reward |
| Active - Fitness | 30 minutes or more of activity as designated by the program or 10,000 or more steps per … | ^^ |
| Other Actions and/or Activities | One or more actions and/or activities defined by us and aimed at the following: • Health… | ^^ |

After:

| | | |
|---|---|---|
| Activity Marker | Activity Target | Reward |
| Other Actions and/or Activities | 30 minutes or more of activity as designated by the program or 10,000 or more steps per … | ^^ |
| Active - Fitness | One or more actions and/or activities defined by us and aimed at the following: • Health… | ^^ |

### Dev 3: Sample-Medical-Policy-MA-SHOP-Choice-Plus-2026.pdf, page 155

**Kind:** Table cells, columns or rows moved

![dev page 3 with red boxes](synthetic_errors/6efc5976955f.jpg)

**Error 1:** two cells were swapped

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| noble metal. D2781 - Crown - 3/4 cast predominately base metal. D2783 - Crown - 3/4 porc… |  |  |

After:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? |  | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| noble metal. D2781 - Crown - 3/4 cast predominately base metal. D2783 - Crown - 3/4 porc… | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. |  |

### Dev 4: Sample-Medical-Policy-MA-SHOP-Navigate-EPO-2026.pdf, page 149

**Kind:** Table and words

![dev page 4 with red boxes](synthetic_errors/9f42b2714392.jpg)

**Error 1:** two cells were swapped

Before:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |
| frequency limit. D6210 - Pontic - cast high noble metal. D6211 - Pontic - cast predomina… |  |

After:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? |  |
| frequency limit. D6210 - Pontic - cast high noble metal. D6211 - Pontic - cast predomina… | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |

**Error 2:** two cells were swapped

Before:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< |
| The following services are not subject to a frequency limit. D6545 - Retainer - cast met… | 50% |
| The following services are limited to one time every 60 months. D6740 - Retainer crown -… | 50% |

After:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< |
| The following services are limited to one time every 60 months. D6740 - Retainer crown -… | 50% |
| The following services are not subject to a frequency limit. D6545 - Retainer - cast met… | 50% |

**Error 3:** one column was cut into two

Before:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? |  |
| frequency limit. D6210 - Pontic - cast high noble metal. D6211 - Pontic - cast predomina… | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |
| The following services are limited to one time every 60 months. D6740 - Retainer crown -… | 50% |
| The following services are not subject to a frequency limit. D6545 - Retainer - cast met… | 50% |

After:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in | the Schedule of Benefits are based on Allowed Dental Amounts. | \<\< |
| What Are the Procedure Codes, | Benefit Description and Frequency Limitations? |  |
| frequency limit. D6210 - Pontic - cast high noble metal. D6211 - Pontic - cast predomina… | metal. D6241 - Pontic - porcelain fused to predominately base metal. D6242 - Pontic - po… | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |
| The following services are limited to one time every 60 months. D6740 - Retainer crown -… | titanium and titanium alloys. D6780 - Retainer crown - 3/4 cast high noble metal. D6781 … | 50% |
| The following services are not subject to a frequency limit. D6545 - Retainer - cast met… | resin bonded fixed prosthesis. D6548 - Retainer - porcelain/ceramic for resin bonded fix… | 50% |

**Error 4:** these words were removed everywhere on the page: - Amount Pay The Which You cast high metal. noble

**Error 5:** this word was written twice each time: to

### Dev 5: Sample-Medical-Policy-MA-SHOP-Choice-Plus-2025.pdf, page 163

**Kind:** Garbled letters

![dev page 5 with red boxes](synthetic_errors/17b35cec045a.jpg)

**Error 1:** 31 different words were turned into unreadable signs

Before:

| |
|---|
| required to pay as shown below in the Schedule of Benefits are based on Allowed |

After:

| |
|---|
| �������� to pay �� shown below in ��� �������� of Benefits are based on Allowed |

### Dev 6: MTRO-NG-2540125080-EPO-ME-26-GOLD-NS-INN-DEP-25-Calendar-Year-2026.pdf, page 1

**Kind:** Garbled letters

![dev page 6 with red boxes](synthetic_errors/effc63432cd3.jpg)

**Error 1:** 100 different words were turned into unreadable signs

Before:

| |
|---|
| Summary of Benefits and Coverage: What this Plan Covers & What You Pay for Covered |

After:

| |
|---|
| ������� of Benefits and Coverage: ���� ���� Plan Covers & ���� ��� Pay for ������� |

### Dev 7: 02110-choosing-a-medigap-policy.pdf, page 20

**Kind:** Table and words

![dev page 7 with red boxes](synthetic_errors/552af366a504.jpg)

**Error 1:** the table was turned into loose lines of text

Before:

| | | |
|---|---|---|
| You have a guaranteed issue right if... | You have the right to buy... | You can/must apply for a Medigap policy... |
| You joined a Medicare Advantage Plan or Program of All-inclusive Care for the Elderly (P… | Any Medigap policy that’s sold by an insurance company in your state.\* | • 60 days before your coverage ends. OR • No more than 63 days after your coverage ends.… |
| You dropped a Medigap policy to join a Medicare Advantage Plan (or to switch to a Medica… | The Medigap policy you had before you joined the Medicare Advantage Plan or Medicare SEL… | • 60 days before the date your coverage ends. OR • No more than 63 days after your cover… |
| Your Medigap insurance company goes bankrupt and you lose your coverage, or your Medigap… | Medigap Plan A, B, C\*, D\*, F\*, or G\* that’s sold by an insurance company in your state. | No more than 63 days after your current Medigap policy ends. |
| You leave a Medicare Advantage Plan or drop a Medigap policy because the company hasn’t … | Medigap Plan A, B, C\*, D\*, F\*, or G\* that’s sold by an insurance company in your state. | No more than 63 after your coverage ends. |

After:

| |
|---|
| You have a guaranteed issue right if... You have the right to buy... You can/must apply … |
| You joined a Medicare Advantage Plan or Program of All-inclusive Care for the Elderly (P… |
| You dropped a Medigap policy to join a Medicare Advantage Plan (or to switch to a Medica… |
| Your Medigap insurance company goes bankrupt and you lose your coverage, or your Medigap… |
| You leave a Medicare Advantage Plan or drop a Medigap policy because the company hasn’t … |

**Error 2:** these words were removed everywhere on the page: (Trial Medicare Note: Plan SELECT The Your coverage ends. if may or policy, policy. right) rights the

### Dev 8: MTRO-NG-4075650050-EPO-HSA-26-BRONZE-NS-INN-DEP-25-Policy-Year-2026.pdf, page 1

**Kind:** No stored text, picture only

![dev page 8 with red boxes](synthetic_errors/e45b8bb32cc8.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Dev 9: WV-OCI-Accessplan_py2022.pdf, page 12

**Kind:** Table cells, columns or rows moved

![dev page 9 with red boxes](synthetic_errors/e329daa45fd8.jpg)

**Error 1:** two columns were run together

Before:

| | | | | |
|---|---|---|---|---|
| Procedure code | Procedure description | Total requested | Start date | End date |
| \[Insert code\] | \[Insert description\] | \[Insert amt\] | \[Insert date\] | \[Insert date\] |

After:

| | | | |
|---|---|---|---|
| Procedure code | Procedure description | Total requested | Start date End date |
| \[Insert code\] | \[Insert description\] | \[Insert amt\] | \[Insert date\] \[Insert date\] |

### Dev 10: Sample-Medical-Policy-MA-SHOP-Choice-Plus-2025.pdf, page 172

**Kind:** Table cells, columns or rows moved

![dev page 10 with red boxes](synthetic_errors/4680aa88a936.jpg)

**Error 1:** two cells were swapped

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| retainer for porcelain fused to metal FPD (high noble metal). D6070 - Abutment supported… |  |  |

After:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| retainer for porcelain fused to metal FPD (high noble metal). D6070 - Abutment supported… | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? |  |  |

**Error 2:** one column was cut into two

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| retainer for porcelain fused to metal FPD (high noble metal). D6070 - Abutment supported… | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? |  |  |

After:

| | | | |
|---|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< |  |  |
| retainer for porcelain fused to metal FPD (high noble metal). D6070 - Abutment supported… | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is | Shown as a Percentage of Allowed Dental Amounts. |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? |  |  |  |

### Dev 11: 02110-choosing-a-medigap-policy.pdf, page 24

**Kind:** Table cells, columns or rows moved

![dev page 11 with red boxes](synthetic_errors/9baa8611da03.jpg)

**Error 1:** two rows were run together

Before:

| | | |
|---|---|---|
| Ask each insurance company… | Company 1 | Company 2 |
| “Do you use medical underwriting for this Medigap policy?” Note: If you’re in your Medig… |  |  |
| “Do you have a waiting period for pre-existing conditions?” Note: If the answer is YES, … |  |  |

After:

| | | |
|---|---|---|
| Ask each insurance company… | Company 1 | Company 2 |
| “Do you use medical underwriting for this Medigap policy?” Note: If you’re in your Medig… |  |  |

**Error 2:** two rows were run together

Before:

| | | |
|---|---|---|
| Ask each insurance company… | Company 1 | Company 2 |
| “I’m \_\_\_ years old. What would my premium be under this Medigap policy?” Note: If it’s p… |  |  |
| “Has the premium for this Medigap policy increased in the last 3 years due to inflation … |  |  |

After:

| | | |
|---|---|---|
| Ask each insurance company… | Company 1 | Company 2 |
| “I’m \_\_\_ years old. What would my premium be under this Medigap policy?” Note: If it’s p… |  |  |

### Dev 12: dental_product_portfolio_overview_brochure.pdf, page 6

**Kind:** Table cells, columns or rows moved

![dev page 12 with red boxes](synthetic_errors/7d5695b142a7.jpg)

**Error 1:** two columns were run together

Before:

| | | | | |
|---|---|---|---|---|
|  | PPO/Open Access | INO | Exclusive Network | Value |
| Plan design |  |  |  |  |
| Cost | \$\$\$ | \$\$ | \$ | \$ |
| Plan highlights | • 100% preventive care in the network • Flexible plan designs available • Traditional or… | • 100% preventive care in the network • Flexible plan designs available | • 100% preventive care in the network • No deductible, no annual maximum, no waiting per… | • 100% preventive care and diagnostics services in the network¹¹ • Discounts of 20%‒50% … |
| Available states | All | 35 | 23 | 20 |
| Network | National Options PPO 30 | National Options PPO 20 | National Exclusive Network | Options PPO 15 |

After:

| | | | |
|---|---|---|---|
|  | PPO/Open Access | INO | Exclusive Network Value |
| Plan design |  |  |  |
| Cost | \$\$\$ | \$\$ | \$ \$ |
| Plan highlights | • 100% preventive care in the network • Flexible plan designs available • Traditional or… | • 100% preventive care in the network • Flexible plan designs available | • 100% preventive care in the network • No deductible, no annual maximum, no waiting per… |
| Available states | All | 35 | 23 20 |
| Network | National Options PPO 30 | National Options PPO 20 | National Exclusive Network Options PPO 15 |

2 changed cells could not be placed on the picture, so they have no box.

### Dev 13: health-savings-account-contributions-guidelines-6-20.pdf, page 1

**Kind:** No stored text, picture only

![dev page 13 with red boxes](synthetic_errors/b37ad1a14da7.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Dev 14: Sample-Medical-Policy-MA-SHOP-Choice-Plus-2025.pdf, page 164

**Kind:** Table cells, columns or rows moved

![dev page 14 with red boxes](synthetic_errors/0f99187ebc4a.jpg)

**Error 1:** one column was cut into two

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| maxillary. D5422 - Adjust partial denture - mandibular. D5511 - Repair broken complete d… |  |  |
| The following services are limited to rebasing performed more than 6 months after the in… | 50% | 50% |

After:

| | | | |
|---|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |  |  | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount | You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| maxillary. D5422 - Adjust partial denture - mandibular. D5511 - Repair broken complete d… |  |  |  |
| The following services are limited to rebasing performed more than 6 months after the in… |  | 50% | 50% |

**Error 2:** two columns were run together

Before:

| | | | |
|---|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |  |  | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount | You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| maxillary. D5422 - Adjust partial denture - mandibular. D5511 - Repair broken complete d… |  |  |  |
| The following services are limited to rebasing performed more than 6 months after the in… |  | 50% | 50% |

After:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |  |  |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount | You Pay Which May Include a Co-insurance or Co-Payment. Out-of-Network Benefits - The Am… |
| maxillary. D5422 - Adjust partial denture - mandibular. D5511 - Repair broken complete d… |  |  |
| The following services are limited to rebasing performed more than 6 months after the in… |  | 50% 50% |

**Error 3:** the table was turned into loose lines of text

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |  |  |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount | You Pay Which May Include a Co-insurance or Co-Payment. Out-of-Network Benefits - The Am… |
| maxillary. D5422 - Adjust partial denture - mandibular. D5511 - Repair broken complete d… |  |  |
| The following services are limited to rebasing performed more than 6 months after the in… |  | 50% 50% |

After:

| |
|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? Network Ben… |
| maxillary. D5422 - Adjust partial denture - mandibular. D5511 - Repair broken complete d… |
| The following services are limited to rebasing performed more than 6 months after the in… |

### Dev 15: KS_LTC_Supplement.pdf, page 21

**Kind:** Table cells, columns or rows moved

![dev page 15 with red boxes](synthetic_errors/f076c1b93f1f.jpg)

**Error 1:** one column was cut into two

Before:

| | | | |
|---|---|---|---|
| Service | Description | Requirement | Home and Community-Based (HCBS) Waiver |
| Wellness Monitoring | Allows regular scheduled nursing visits to check health status and monitor changes in he… | Prior Authorization | • Frail Elderly • Intellectual/Developmental Disabilities |

After:

| | | | | |
|---|---|---|---|---|
| Service |  | Description | Requirement | Home and Community-Based (HCBS) Waiver |
| Wellness Monitoring | Allows regular scheduled nursing visits | to check health status and monitor changes in health and wellbeing. | Prior Authorization | • Frail Elderly • Intellectual/Developmental Disabilities |

### Dev 16: Sample-Medical-Policy-MA-SHOP-Navigate-EPO-2026.pdf, page 157

**Kind:** Table cells, columns or rows moved

![dev page 16 with red boxes](synthetic_errors/328220222b80.jpg)

**Error 1:** one column was cut into two

Before:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |
| associated with orthognathic surgery. D8680 - Orthodontic retention. D8695 - Removal of … |  |

After:

| | | |
|---|---|---|
| Amounts which you are required to pay as | shown below in the Schedule of Benefits are based on Allowed Dental Amounts. | \<\< |
| What Are the Procedure | Codes, Benefit Description and Frequency Limitations? | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |
| associated with orthognathic surgery. D8680 - Orthodontic retention. D8695 - Removal of … | - maxillary. D8697 - Repair of orthodontic appliance - mandibular. D8698 - Re-cement or … |  |

**Error 2:** one column was cut into two

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as | shown below in the Schedule of Benefits are based on Allowed Dental Amounts. | \<\< |
| What Are the Procedure | Codes, Benefit Description and Frequency Limitations? | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |
| associated with orthognathic surgery. D8680 - Orthodontic retention. D8695 - Removal of … | - maxillary. D8697 - Repair of orthodontic appliance - mandibular. D8698 - Re-cement or … |  |

After:

| | | | |
|---|---|---|---|
| Amounts which you are required to pay as | shown below in the Schedule of | Benefits are based on Allowed Dental Amounts. | \<\< |
| What Are the Procedure | Codes, Benefit Description | and Frequency Limitations? | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |
| associated with orthognathic surgery. D8680 - Orthodontic retention. D8695 - Removal of … | - maxillary. D8697 - Repair of orthodontic appliance - mandibular. D8698 - Re-cement or … | or re-bond fixed retainer - mandibular. D8701 - Repair of fixed retainer, includes reatt… |  |

**Error 3:** two columns were run together

Before:

| | | | |
|---|---|---|---|
| Amounts which you are required to pay as | shown below in the Schedule of | Benefits are based on Allowed Dental Amounts. | \<\< |
| What Are the Procedure | Codes, Benefit Description | and Frequency Limitations? | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |
| associated with orthognathic surgery. D8680 - Orthodontic retention. D8695 - Removal of … | - maxillary. D8697 - Repair of orthodontic appliance - mandibular. D8698 - Re-cement or … | or re-bond fixed retainer - mandibular. D8701 - Repair of fixed retainer, includes reatt… |  |

After:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of | Benefits are based on Allowed Dental Amounts. | \<\< |
| What Are the Procedure Codes, Benefit Description | and Frequency Limitations? | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |
| associated with orthognathic surgery. D8680 - Orthodontic retention. D8695 - Removal of … | or re-bond fixed retainer - mandibular. D8701 - Repair of fixed retainer, includes reatt… |  |

### Dev 17: Health-Tip-Natural-Disasters-Prepardeness-Resources.pdf, page 3

**Kind:** Table cells, columns or rows moved

![dev page 17 with red boxes](synthetic_errors/ea07317ac58b.jpg)

**Error 1:** one column was cut into two

Before:

| | |
|---|---|
| Immediate psychological reactions | Shock, fear, and fight-or-flight responses are natural immediate reactions to disaster s… |
| Emotional effects | Anxiety, disorientation, emotional numbing, and intrusive thoughts often follow as the b… |
| Physical and behavioral symptoms | Headaches, fatigue, appetite changes, and social withdrawal can indicate unresolved emot… |
| Importance of early recognition | Early identification helps enable timely support and reduces risk of long-term psycholog… |

After:

| | | |
|---|---|---|
| Immediate | psychological reactions | Shock, fear, and fight-or-flight responses are natural immediate reactions to disaster s… |
| Emotional | effects | Anxiety, disorientation, emotional numbing, and intrusive thoughts often follow as the b… |
| Physical | and behavioral symptoms | Headaches, fatigue, appetite changes, and social withdrawal can indicate unresolved emot… |
| Importance | of early recognition | Early identification helps enable timely support and reduces risk of long-term psycholog… |

**Error 2:** part of a column was moved by one row

Before:

| | | |
|---|---|---|
| Immediate | psychological reactions | Shock, fear, and fight-or-flight responses are natural immediate reactions to disaster s… |
| Emotional | effects | Anxiety, disorientation, emotional numbing, and intrusive thoughts often follow as the b… |
| Physical | and behavioral symptoms | Headaches, fatigue, appetite changes, and social withdrawal can indicate unresolved emot… |
| Importance | of early recognition | Early identification helps enable timely support and reduces risk of long-term psycholog… |

After:

| | | |
|---|---|---|
| Immediate | psychological reactions | Shock, fear, and fight-or-flight responses are natural immediate reactions to disaster s… |
| Emotional | effects | Headaches, fatigue, appetite changes, and social withdrawal can indicate unresolved emot… |
| Physical | and behavioral symptoms | Early identification helps enable timely support and reduces risk of long-term psycholog… |
| Importance | of early recognition | Anxiety, disorientation, emotional numbing, and intrusive thoughts often follow as the b… |

**Error 3:** one column was cut into two

Before:

| | | |
|---|---|---|
| Immediate | psychological reactions | Shock, fear, and fight-or-flight responses are natural immediate reactions to disaster s… |
| Emotional | effects | Headaches, fatigue, appetite changes, and social withdrawal can indicate unresolved emot… |
| Physical | and behavioral symptoms | Early identification helps enable timely support and reduces risk of long-term psycholog… |
| Importance | of early recognition | Anxiety, disorientation, emotional numbing, and intrusive thoughts often follow as the b… |

After:

| | | | |
|---|---|---|---|
| Immediate |  | psychological reactions | Shock, fear, and fight-or-flight responses are natural immediate reactions to disaster s… |
| Emotional |  | effects | Headaches, fatigue, appetite changes, and social withdrawal can indicate unresolved emot… |
| Physical |  | and behavioral symptoms | Early identification helps enable timely support and reduces risk of long-term psycholog… |
| Importance |  | of early recognition | Anxiety, disorientation, emotional numbing, and intrusive thoughts often follow as the b… |

1 changed cell could not be placed on the picture, so it has no box.

### Dev 18: Sample-Medical-Policy-MA-SHOP-Navigate-EPO-2026.pdf, page 124

**Kind:** Garbled letters

![dev page 18 with red boxes](synthetic_errors/2e9ab0db9a7c.jpg)

**Error 1:** 110 different words were turned into unreadable signs

Before:

| |
|---|
| IEXSBN26.NAV.I.2018.MA.EP-H3 136 Note: Referrals as described in this table must be subm… |

After:

| |
|---|
| ���������������������������� ��� ����� ��������� �� ��������� �� ���� ����� ���� �� ����… |

### Dev 19: Sample-Medical-Policy-MA-SHOP-Choice-Plus-2025.pdf, page 176

**Kind:** Table cells, columns or rows moved

![dev page 19 with red boxes](synthetic_errors/16b4bdc82fa2.jpg)

**Error 1:** two cells were swapped

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| orthodontic treatment of the adolescent dentition. D8210 - Removable appliance therapy. … |  |  |

After:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? |  | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| orthodontic treatment of the adolescent dentition. D8210 - Removable appliance therapy. … | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. |  |

**Error 2:** two rows were run together

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? |  | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| orthodontic treatment of the adolescent dentition. D8210 - Removable appliance therapy. … | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. |  |

After:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? orthodontic… | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |

### Dev 20: Sample-Medical-Policy-MA-SHOP-Choice-Plus-2026.pdf, page 173

**Kind:** Table cells, columns or rows moved

![dev page 20 with red boxes](synthetic_errors/9e0fc184446a.jpg)

**Error 1:** two columns were run together

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| defect. D6102 - Debridement and osseous contouring of a peri-implant defect. D6103 - Bon… |  |  |

After:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |  |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. Ou… |
| defect. D6102 - Debridement and osseous contouring of a peri-implant defect. D6103 - Bon… |  |

**Error 2:** two rows were run together

Before:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |  |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. Ou… |
| defect. D6102 - Debridement and osseous contouring of a peri-implant defect. D6103 - Bon… |  |

After:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |  |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? defect. D61… | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. Ou… |

1 changed cell could not be placed on the picture, so it has no box.

### Dev 21: HRA-Comparison-Brochure-SP.pdf, page 2

**Kind:** Garbled letters

![dev page 21 with red boxes](synthetic_errors/86574f58f275.jpg)

**Error 1:** 147 different words were turned into unreadable signs

Before:

| |
|---|
| Sus decisiones de compra para el cuidado de la salud Este plan le ayuda a |

After:

| |
|---|
| ��� ���������� �� ������ ���� �� ������� �� �� ����� ���� ���� �� ����� � |

### Dev 22: KS_LTC_Supplement.pdf, page 20

**Kind:** Table and words

![dev page 22 with red boxes](synthetic_errors/a860f76b93b7.jpg)

**Error 1:** one column was cut into two

Before:

| | | | |
|---|---|---|---|
| Service | Description | Requirement | Home and Community-Based (HCBS) Waiver |
| Professional Resource Family Care | Provide short-term and intensive supportive resources for the member and his or her fami… | Prior Authorization | • Serious Emotional Disturbance |
| Financial Management Services (FMS) | Provides administrative and payroll services for those who choose to self-direct their c… | Prior Authorization | • Frail Elderly • Physically Disabled • Brain Injury • Technology Assisted • Intellectua… |
| Nursing Evaluation Visit | Evaluation completed by a nurse to see which personal care services worker may best meet… | Prior Authorization | • Frail Elderly |

After:

| | | | | |
|---|---|---|---|---|
| Service |  | Description | Requirement | Home and Community-Based (HCBS) Waiver |
| Professional Resource Family Care | Provide short-term and intensive supportive resources for the member and his or her fami… | provided to the member in a surrogate family setting. Limited: • May not be provided sim… | Prior Authorization | • Serious Emotional Disturbance |
| Financial Management Services (FMS) | Provides administrative and payroll services for | those who choose to self-direct their care services. | Prior Authorization | • Frail Elderly • Physically Disabled • Brain Injury • Technology Assisted • Intellectua… |
| Nursing Evaluation Visit | Evaluation completed by a nurse to see which | personal care services worker may best meet the care needs. | Prior Authorization | • Frail Elderly |

**Error 2:** these words were removed everywhere on the page: (HCBS) Community-Based Professional Resource Waiver because best care foster in may meet members services that the worker

**Error 3:** this word was written twice each time: Prior

### Dev 23: omh_readmissions_guide.pdf, page 30

**Kind:** Garbled letters

![dev page 23 with red boxes](synthetic_errors/2da141163248.jpg)

**Error 1:** 188 different words were turned into unreadable signs

Before:

| |
|---|
| 30 Resource Description Source Resource Type Recommendation Guide to Providing Effective… |

After:

| |
|---|
| �� �������� ����������� ������ �������� ���� �������������� ����� �� ��������� ���������… |

### Dev 24: MTRO-GT-7250100-EPO-HSA-25-BRONZE-NS-INN-DEP-25-Policy-Year-2025.pdf, page 4

**Kind:** Table and words

![dev page 24 with red boxes](synthetic_errors/5baeaef03c90.jpg)

**Error 1:** one column was cut into two

Before:

| | | | | |
|---|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
| ^^ | ^^ | Network Provider (You will pay the least) | Out-of-Network Provider (You will pay the most) | ^^ |
| If you need mental health, behavioral health, or substance abuse services | Outpatient services | 0% coinsurance | Not Covered | Network partial hospitalization/intensive outpatient treatment/high intensity outpatient… |
| ^^ | Inpatient services | 0% coinsurance | Not Covered | None |
| If you are pregnant | Office visits | No Charge | Not Covered | Cost sharing does not apply for preventive services. Depending on the type of services, … |
| ^^ | Childbirth/delivery professional services | 0% coinsurance | Not Covered | Maternity care may include tests and services described elsewhere in the SBC (i.e. ultra… |

After:

| | | | | | |
|---|---|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other | Important Information |
| ^^ | ^^ | Network Provider (You will pay the least) | Out-of-Network Provider (You will pay the most) |  |  |
| If you need mental health, behavioral health, or substance abuse services | Outpatient services | 0% coinsurance | Not Covered | Network partial hospitalization/intensive outpatient treatment/high intensity outpatient… | Behavior Therapy (ABA): 0% coinsurance |
| ^^ | Inpatient services | 0% coinsurance | Not Covered | None |  |
| If you are pregnant | Office visits | No Charge | Not Covered | Cost sharing does not apply for preventive services. Depending on the type of | services, a copayment, deductibles, or coinsurance may apply. |
| ^^ | Childbirth/delivery professional services | 0% coinsurance | Not Covered | Maternity care may include tests and services described elsewhere | in the SBC (i.e. ultrasound.) |

**Error 2:** two rows were run together

Before:

| | | | | | |
|---|---|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other | Important Information |
| ^^ | Children's glasses | 50% coinsurance | Not Covered | One pair every 12 months. Costs may increase depending on the frames selected. You may c… | benefit doesn't cover both. Covered for individuals up to the age of 19. |
| ^^ | Children's dental check-up | 0% coinsurance | Not Covered | Cleanings are covered 2 times per 12 months. Additional limitations may apply. Covered | for individuals up to the age of 19. |

After:

| | | | | | |
|---|---|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other | Important Information |
|  | Children's glasses Children's dental check-up | 50% coinsurance 0% coinsurance | Not Covered Not Covered | One pair every 12 months. Costs may increase depending on the frames selected. You may c… | benefit doesn't cover both. Covered for individuals up to the age of 19. for individuals… |

**Error 3:** these words were removed everywhere on the page: 0% hospitalization/intensive intensity outpatient outpatient: treatment/high

**Error 4:** this word was written twice each time: required

### Dev 25: 02110-choosing-a-medigap-policy.pdf, page 38

**Kind:** Table cells, columns or rows moved

![dev page 25 with red boxes](synthetic_errors/15e6d3e05c9b.jpg)

**Error 1:** part of a column was moved by one row

Before:

| | |
|---|---|
| Medigap benefits | Basic Plan |
| Part A skilled nursing facility (SNF) coinsurance | ✓ |
| Inpatient mental health coverage | 175 days per lifetime in addition to what Medicare covers |
| Home health care | 40 visits per year in addition to what Medicare covers |
| Benefits that Wisconsin must offer (known as state-mandated benefits) | ✓ |

After:

| | |
|---|---|
| Medigap benefits | Basic Plan |
| Part A skilled nursing facility (SNF) coinsurance | 175 days per lifetime in addition to what Medicare covers |
| Inpatient mental health coverage | 40 visits per year in addition to what Medicare covers |
| Home health care | ✓ |
| Benefits that Wisconsin must offer (known as state-mandated benefits) | ✓ |

**Error 2:** two rows were run together

Before:

| | |
|---|---|
| Medigap benefits | Basic Plan |
| Home health care | ✓ |
| Benefits that Wisconsin must offer (known as state-mandated benefits) | ✓ |

After:

| | |
|---|---|
| Medigap benefits | Basic Plan |
| Home health care Benefits that Wisconsin must offer (known as state-mandated benefits) | ✓ ✓ |

3 changed cells could not be placed on the picture, so they have no box.

### Dev 26: omh_readmissions_guide.pdf, page 25

**Kind:** Table cells, columns or rows moved

![dev page 26 with red boxes](synthetic_errors/52cce7faaa4b.jpg)

**Error 1:** part of a column was moved by one row

Before:

| | | | | |
|---|---|---|---|---|
| Resource | Description | Source | Resource Type | Recommendation |
| Equity of Care: A Toolkit for Eliminating Health Care Disparities | “How-to” guide to help accelerate the elimination of health care disparities and ensure … | American Hospital Association | Toolkit | Collect Critical Data Identify Root Causes Start from the Beginning Multidisciplinary Te… |
| Guide to Patient and Family Engagement in Hospital Quality and Safety | Guide to help hospitals de-velop effective partnerships with patients and family members… | Agency for Healthcare Research and Quality | Guide | Start from the Beginning Culturally Competent Care |

After:

| | | | | |
|---|---|---|---|---|
| Resource | Description | Source | Resource Type | Recommendation |
| Equity of Care: A Toolkit for Eliminating Health Care Disparities | Guide to help hospitals de-velop effective partnerships with patients and family members… | American Hospital Association | Toolkit | Collect Critical Data Identify Root Causes Start from the Beginning Multidisciplinary Te… |
| Guide to Patient and Family Engagement in Hospital Quality and Safety | “How-to” guide to help accelerate the elimination of health care disparities and ensure … | Agency for Healthcare Research and Quality | Guide | Start from the Beginning Culturally Competent Care |

2 changed cells could not be placed on the picture, so they have no box.

### Dev 27: CO-RMHP-RAE-Annual-Notice-EN.pdf, page 4

**Kind:** Table cells, columns or rows moved

![dev page 27 with red boxes](synthetic_errors/69e7c3f36e25.jpg)

**Error 1:** part of a column was moved by one row

Before:

| | | |
|---|---|---|
| Program Name | Participation Eligibility | How to Utilize the Program |
| TTEC Interactive Voice Response Program | Members who are eligible for immunizations, well visits, or prenatal care, who have not … | Live agents call eligible Members to assist them with scheduling appointments with their… |
| Scene | Select Members who meet eligibility criteria. | Medication adherence program that includes a comprehensive medication review with a phar… |
| Pyx | Complex care Members and those with an identified social isolation need. | Pyx is an application providing compassionate support for Members experiencing lonelines… |

After:

| | | |
|---|---|---|
| Program Name | Participation Eligibility | How to Utilize the Program |
| TTEC Interactive Voice Response Program | Members who are eligible for immunizations, well visits, or prenatal care, who have not … | Medication adherence program that includes a comprehensive medication review with a phar… |
| Scene | Select Members who meet eligibility criteria. | Pyx is an application providing compassionate support for Members experiencing lonelines… |
| Pyx | Complex care Members and those with an identified social isolation need. | Live agents call eligible Members to assist them with scheduling appointments with their… |

**Error 2:** two rows were run together

Before:

| | | |
|---|---|---|
| Program Name | Participation Eligibility | How to Utilize the Program |
| Scene | Select Members who meet eligibility criteria. | Pyx is an application providing compassionate support for Members experiencing lonelines… |
| Pyx | Complex care Members and those with an identified social isolation need. | Live agents call eligible Members to assist them with scheduling appointments with their… |

After:

| | | |
|---|---|---|
| Program Name | Participation Eligibility | How to Utilize the Program |
| Scene Pyx | Select Members who meet eligibility criteria. Complex care Members and those with an ide… | Pyx is an application providing compassionate support for Members experiencing lonelines… |

### Dev 28: 4006v1_Pre-Sale.pdf, page 31

**Kind:** No stored text, picture only

![dev page 28 with red boxes](synthetic_errors/d4f854a56ab4.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Dev 29: Sample-Medical-Policy-MA-SHOP-Choice-Plus-2025.pdf, page 145

**Kind:** Words missing or doubled

![dev page 29 with red boxes](synthetic_errors/b0709cb43b74.jpg)

**Error 1:** these words were removed everywhere on the page: - Amount Benefit Exam Network The Vision or

**Error 2:** this word was written twice each time: the

### Dev 30: Sample-Medical-Policy-MA-SHOP-Choice-Plus-2025.pdf, page 173

**Kind:** Table cells, columns or rows moved

![dev page 30 with red boxes](synthetic_errors/9db2bdcd1e24.jpg)

**Error 1:** one column was cut into two

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| - porcelain fused to titanium and titanium alloys. D6086 - Implant supported crown - pre… |  |  |

After:

| | | | |
|---|---|---|---|
| Amounts which you are required to pay as shown below in the | Schedule of Benefits are based on Allowed Dental Amounts. | \<\< | \<\< |
| What Are the Procedure Codes, Benefit | Description and Frequency Limitations? | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| - porcelain fused to titanium and titanium alloys. D6086 - Implant supported crown - pre… | supported crown - porcelain fused to titanium and titanium alloys. D6098 - Implant suppo… |  |  |

1 changed cell could not be placed on the picture, so it has no box.

### Dev 31: KS_LTC_Supplement-ES.pdf, page 20

**Kind:** Table cells, columns or rows moved

![dev page 31 with red boxes](synthetic_errors/ed5bfffc75f2.jpg)

**Error 1:** one column was cut into two

Before:

| | | | |
|---|---|---|---|
| Servicio | Descripción | Requisito | Exención de Casa y Comunidad - (Home & Community based – HCBS) |
| Cuidados médicos intensivos intermitentes (IIMC) | Diseñados para al miembro con opciones de servicios adicionales para llenar las necesida… | Autorización previa | • Asistencia tecnológica |
| Cuidados médicos especializados | Brinda apoyo de enfermería especializada a largo plazo. Las necesidades médicas de cuida… | Autorización previa | • Asistencia tecnológica |
| Servicio temporal de relevo médico | Un servicio temporal provisto al asistente para darle un descanso. El relevo médico lo p… | Autorización previa | • Asistencia tecnológica |

After:

| | | | | |
|---|---|---|---|---|
| Servicio | Descripción | Requisito | Exención de Casa y | Comunidad - (Home & Community based – HCBS) |
| Cuidados médicos intensivos intermitentes (IIMC) | Diseñados para al miembro con opciones de servicios adicionales para llenar las necesida… | Autorización previa | • | Asistencia tecnológica |
| Cuidados médicos especializados | Brinda apoyo de enfermería especializada a largo plazo. Las necesidades médicas de cuida… | Autorización previa | • | Asistencia tecnológica |
| Servicio temporal de relevo médico | Un servicio temporal provisto al asistente para darle un descanso. El relevo médico lo p… | Autorización previa | • | Asistencia tecnológica |

### Dev 32: Sample-Medical-Policy-MA-SHOP-Choice-Plus-2025.pdf, page 159

**Kind:** Garbled letters

![dev page 32 with red boxes](synthetic_errors/1821fd40c410.jpg)

**Error 1:** 113 different words were turned into unreadable signs

Before:

| |
|---|
| IEXRID25.PDS.NET-OON.I.2018.MA.DY-HA 161 Amounts which you are required to pay as shown … |

After:

| |
|---|
| ������������������������������������ ��� ������� ����� ��� ��� �������� �� ��� �� ����� … |

### Dev 33: CO-RHMP-PRIME-HCFA-Plan-EN.pdf, page 14

**Kind:** Table cells, columns or rows moved

![dev page 33 with red boxes](synthetic_errors/d6c9663ee947.jpg)

**Error 1:** the table was turned into loose lines of text

Before:

| | | | |
|---|---|---|---|
| Additional unmet health need Focus Areas | Has your RAE/MCO identified an unmet health need in this Focus Area? | Have you identified a population to target for this unmet health need? (If yes, please i… | Identified Target Population(s) |
| Evaluation for Patients with Diabetes |  |  |  |

After:

| |
|---|
| Additional unmet health need Focus Areas Has your RAE/MCO identified an unmet health nee… |
| Evaluation for Patients with Diabetes |

### Dev 34: WV-UHIC-Accessplan_py2022.pdf, page 91

**Kind:** Table cells, columns or rows moved

![dev page 34 with red boxes](synthetic_errors/80610b3b69e7.jpg)

**Error 1:** one column was cut into two

Before:

| | |
|---|---|
| Facility | Most Common Accrediting Bodies |
| Hospitals | JC, AOA, HFAP, AAAHC, DNV NIAHO, CIHQ |
| Skilled Nursing Facility, Nursing Home | CARF, CHAPS, JC |
| Home Health Care | CHAPS, JC, ACHC |
| Surgi-Care Centers | AAAASF, AOA, HFAP, AAAHC, IMQ, JC |
| CMS Institutional Provider/Facility | Accrediting Body Or Alternative Certification |

After:

| | | |
|---|---|---|
| Facility | Most Common Accrediting | Bodies |
| Hospitals | JC, AOA, HFAP, AAAHC, DNV | NIAHO, CIHQ |
| Skilled Nursing Facility, Nursing Home | CARF, CHAPS, | JC |
| Home Health Care | CHAPS, JC, | ACHC |
| Surgi-Care Centers | AAAASF, AOA, HFAP, AAAHC, | IMQ, JC |
| CMS Institutional Provider/Facility | Accrediting Body Or | Alternative Certification |

**Error 2:** two columns were run together

Before:

| | | |
|---|---|---|
| Facility | Most Common Accrediting | Bodies |
| Hospitals | JC, AOA, HFAP, AAAHC, DNV | NIAHO, CIHQ |
| Skilled Nursing Facility, Nursing Home | CARF, CHAPS, | JC |
| Home Health Care | CHAPS, JC, | ACHC |
| Surgi-Care Centers | AAAASF, AOA, HFAP, AAAHC, | IMQ, JC |
| CMS Institutional Provider/Facility | Accrediting Body Or | Alternative Certification |

After:

| | |
|---|---|
| Facility | Most Common Accrediting Bodies |
| Hospitals | JC, AOA, HFAP, AAAHC, DNV NIAHO, CIHQ |
| Skilled Nursing Facility, Nursing Home | CARF, CHAPS, JC |
| Home Health Care | CHAPS, JC, ACHC |
| Surgi-Care Centers | AAAASF, AOA, HFAP, AAAHC, IMQ, JC |
| CMS Institutional Provider/Facility | Accrediting Body Or Alternative Certification |

### Dev 35: MTRO-NG-3550400070-EPO-HSA-26-SILVER-NS-INN-DEP-25-Calendar-Year-2026.pdf, page 1

**Kind:** Table cells, columns or rows moved

![dev page 35 with red boxes](synthetic_errors/b08859c5c746.jpg)

**Error 1:** two cells were swapped

Before:

| | | |
|---|---|---|
| Important Questions | Answers | Why This Matters: |
| What is the overall deductible? | Network: \$4,000 Individual / \$8,000 Family Per Calendar year. | Generally, you must pay all of the costs from providers up to the deductible amount befo… |
| Are there services covered before you meet your deductible? | Yes. Preventive care is covered before you meet your deductible. | This plan covers some items and services even if you haven't yet met the deductible amou… |

After:

| | | |
|---|---|---|
| Important Questions | Answers | Why This Matters: |
| What is the overall deductible? | Yes. Preventive care is covered before you meet your deductible. | Generally, you must pay all of the costs from providers up to the deductible amount befo… |
| Are there services covered before you meet your deductible? | Network: \$4,000 Individual / \$8,000 Family Per Calendar year. | This plan covers some items and services even if you haven't yet met the deductible amou… |

### Dev 36: HRA_Comparison_Brochure.pdf, page 2

**Kind:** Table cells, columns or rows moved

![dev page 36 with red boxes](synthetic_errors/7ebf1694b998.jpg)

**Error 1:** two rows were run together

Before:

| | | |
|---|---|---|
| Compare the plans | Choice Plus plan with an HRA | Traditional copayment plan |
| Pay only for the care you need |  |  |
| A chance to save money by making decisions based on a greater awareness of costs and you… |  |  |

After:

| | | |
|---|---|---|
| Compare the plans | Choice Plus plan with an HRA | Traditional copayment plan |
| Pay only for the care you need A chance to save money by making decisions based on a gre… |  |  |

**Error 2:** two rows were run together

Before:

| | | |
|---|---|---|
| Compare the plans | Choice Plus plan with an HRA | Traditional copayment plan |
| Pay health care expenses using the money you save in an HRA |  |  |
| Pay a higher deductible |  |  |

After:

| | | |
|---|---|---|
| Compare the plans | Choice Plus plan with an HRA | Traditional copayment plan |
| Pay health care expenses using the money you save in an HRA Pay a higher deductible |  |  |

### Dev 37: MTRO-NG-3080375060-EPO-ME-26-SILVER-NS-INN-DEP-25-Policy-Year-2026.pdf, page 1

**Kind:** Table and words

![dev page 37 with red boxes](synthetic_errors/6516b84c3ded.jpg)

**Error 1:** two rows were run together

Before:

| | | |
|---|---|---|
| Important Questions | Answers | Why This Matters: |
| Are there services covered before you meet your deductible? | Yes. Preventive care and certain benefit categories with a copay are covered before you … | This plan covers some items and services even if you haven't yet met the deductible amou… |
| Are there other deductibles for specific services? | Yes, Prescription drugs -- \$200 per person does not apply to Tier 1 drugs. There are no … | You must pay all of the costs for these services up to the specific deductible amount be… |

After:

| | | |
|---|---|---|
| Important Questions | Answers | Why This Matters: |
| Are there services covered before you meet your deductible? Are there other deductibles … | Yes. Preventive care and certain benefit categories with a copay are covered before you … | This plan covers some items and services even if you haven't yet met the deductible amou… |

**Error 2:** part of a column was moved by one row

Before:

| | | |
|---|---|---|
| Important Questions | Answers | Why This Matters: |
| Are there services covered before you meet your deductible? Are there other deductibles … | Yes. Preventive care and certain benefit categories with a copay are covered before you … | This plan covers some items and services even if you haven't yet met the deductible amou… |
| What is the out-of-pocket limit for this plan? | Network: \$9,200 Individual / \$18,400 Family | The out-of-pocket limit is the most you could pay in a year for covered services. If you… |
| What is not included in the out-of-pocket limit? | Premiums, balance-billing charges, and health care this plan doesn’t cover. | Even though you pay these expenses, they don't count toward the out-of-pocket limit. |
| Will you pay less if you use a network provider? | Yes. See www.whyuhc.com/welcometouhc or call 1-800-444-6222 for a list of network provid… | This plan uses a provider network. You will pay less if you use a provider in the plan’s… |
| Do you need a referral to see a specialist? | No. | You can see the specialist you choose without a referral. |

After:

| | | |
|---|---|---|
| Important Questions | Answers | Why This Matters: |
| What is the out-of-pocket limit for this plan? | Yes. Preventive care and certain benefit categories with a copay are covered before you … | This plan covers some items and services even if you haven't yet met the deductible amou… |
| What is not included in the out-of-pocket limit? | Network: \$9,200 Individual / \$18,400 Family | The out-of-pocket limit is the most you could pay in a year for covered services. If you… |
| Will you pay less if you use a network provider? | Premiums, balance-billing charges, and health care this plan doesn’t cover. | Even though you pay these expenses, they don't count toward the out-of-pocket limit. |
| Do you need a referral to see a specialist? | Yes. See www.whyuhc.com/welcometouhc or call 1-800-444-6222 for a list of network provid… | This plan uses a provider network. You will pay less if you use a provider in the plan’s… |
| Are there services covered before you meet your deductible? Are there other deductibles … | No. | You can see the specialist you choose without a referral. |

**Error 3:** these words were removed everywhere on the page: Even and before cost cover. doesn’t meet pay plan sharing these though you

**Error 4:** this word was written twice each time: Answers

1 changed cell could not be placed on the picture, so it has no box.

### Dev 38: CO-RMHP-RAE-Annual-Notice-ES.pdf, page 5

**Kind:** Table cells, columns or rows moved

![dev page 38 with red boxes](synthetic_errors/53b634afdd2b.jpg)

**Error 1:** two cells were swapped

Before:

| | | |
|---|---|---|
| Nombre del programa | Elegibilidad para participar | Cómo usar el programa |
| Scene | Selecciona a los miembros que cumplan con los criterios de elegibilidad. | Programa de adhesión a los medicamentos, que incluye una revisión integral de los medica… |
| Pyx | Miembros de cuidado complejo y miembros que tienen una necesidad de aislamiento social i… | Pyx es una aplicación que brinda apoyo compasivo para los miembros que están en situació… |

After:

| | | |
|---|---|---|
| Nombre del programa | Elegibilidad para participar | Cómo usar el programa |
| Scene | Miembros de cuidado complejo y miembros que tienen una necesidad de aislamiento social i… | Programa de adhesión a los medicamentos, que incluye una revisión integral de los medica… |
| Pyx | Selecciona a los miembros que cumplan con los criterios de elegibilidad. | Pyx es una aplicación que brinda apoyo compasivo para los miembros que están en situació… |

### Dev 39: MTRO-NG-3080375060-EPO-ME-26-SILVER-NS-INN-DEP-25-Calendar-Year-2026.pdf, page 1

**Kind:** Table cells, columns or rows moved

![dev page 39 with red boxes](synthetic_errors/40ae1c94e093.jpg)

**Error 1:** two rows were run together

Before:

| | | |
|---|---|---|
| Important Questions | Answers | Why This Matters: |
| What is the overall deductible? | Network: \$3,750 Individual / \$7,500 Family Per Calendar year. | Generally, you must pay all of the costs from providers up to the deductible amount befo… |
| Are there services covered before you meet your deductible? | Yes. Preventive care and certain benefit categories with a copay are covered before you … | This plan covers some items and services even if you haven't yet met the deductible amou… |

After:

| | | |
|---|---|---|
| Important Questions | Answers | Why This Matters: |
| What is the overall deductible? Are there services covered before you meet your deductib… | Network: \$3,750 Individual / \$7,500 Family Per Calendar year. Yes. Preventive care and c… | Generally, you must pay all of the costs from providers up to the deductible amount befo… |

**Error 2:** one column was cut into two

Before:

| | | |
|---|---|---|
| Important Questions | Answers | Why This Matters: |
| What is the overall deductible? Are there services covered before you meet your deductib… | Network: \$3,750 Individual / \$7,500 Family Per Calendar year. Yes. Preventive care and c… | Generally, you must pay all of the costs from providers up to the deductible amount befo… |
| Are there other deductibles for specific services? | Yes, Prescription drugs -- \$200 per person does not apply to Tier 1 drugs. There are no … | You must pay all of the costs for these services up to the specific deductible amount be… |
| What is the out-of-pocket limit for this plan? | Network: \$9,200 Individual / \$18,400 Family | The out-of-pocket limit is the most you could pay in a year for covered services. If you… |
| What is not included in the out-of-pocket limit? | Premiums, balance-billing charges, and health care this plan doesn’t cover. | Even though you pay these expenses, they don't count toward the out-of-pocket limit. |
| Will you pay less if you use a network provider? | Yes. See www.whyuhc.com/welcometouhc or call 1-800-444-6222 for a list of network provid… | This plan uses a provider network. You will pay less if you use a provider in the plan’s… |

After:

| | | | |
|---|---|---|---|
| Important Questions | Answers | Why | This Matters: |
| What is the overall deductible? Are there services covered before you meet your deductib… | Network: \$3,750 Individual / \$7,500 Family Per Calendar year. Yes. Preventive care and c… | Generally, you must pay all of the costs from providers up to the deductible amount befo… | amount of deductible expenses paid by all family members meets the overall family deduct… |
| Are there other deductibles for specific services? | Yes, Prescription drugs -- \$200 per person does not apply to Tier 1 drugs. There are no … | You must pay all of the costs for these services | up to the specific deductible amount before this plan begins to pay for these services. |
| What is the out-of-pocket limit for this plan? | Network: \$9,200 Individual / \$18,400 Family | The out-of-pocket limit is the most you could pay in a year for covered services. If | you have other family members in this plan, they have to meet their own out-of-pocket li… |
| What is not included in the out-of-pocket limit? | Premiums, balance-billing charges, and health care this plan doesn’t cover. | Even though you pay these | expenses, they don't count toward the out-of-pocket limit. |
| Will you pay less if you use a network provider? | Yes. See www.whyuhc.com/welcometouhc or call 1-800-444-6222 for a list of network provid… | This plan uses a provider network. You will pay less if you use a provider in the plan’s… | you might receive a bill from a provider for the difference between the provider’s charg… |

3 changed cells could not be placed on the picture, so they have no box.

### Dev 40: KS_LTC_Supplement-ES.pdf, page 18

**Kind:** Words missing or doubled

![dev page 40 with red boxes](synthetic_errors/7abeab4dcf55.jpg)

**Error 1:** these words were removed everywhere on the page: 780 diarias horas y

**Error 2:** this word was written twice each time: Limitadas

### Dev 41: Sample-Medical-Policy-MA-SHOP-Choice-Plus-2025.pdf, page 167

**Kind:** Garbled letters

![dev page 41 with red boxes](synthetic_errors/5d1a2d7f65c7.jpg)

**Error 1:** 76 different words were turned into unreadable signs

Before:

| |
|---|
| IEXRID25.PDS.NET-OON.I.2018.MA.DY-HA 169 Amounts which you are required to pay as shown … |

After:

| |
|---|
| ������������������������������������ 169 ������� ����� ��� are �������� �� ��� as shown … |

### Dev 42: CO-RMHP-RAE-Annual-Notice-ES.pdf, page 4

**Kind:** Table cells, columns or rows moved

![dev page 42 with red boxes](synthetic_errors/463a710f1596.jpg)

**Error 1:** the table was turned into loose lines of text

Before:

| | | |
|---|---|---|
| Nombre del programa | Elegibilidad para participar | Cómo usar el programa |
| Wellhop para la mamá y el bebé | Miembros inscritas en Medicaid que están embarazadas. | Wellhop para la mamá y el bebé ofrece conversaciones grupales en línea y herramientas ed… |
| SimpliFed | Miembros inscritas que están embarazadas. | SimpliFed ofrece apoyo virtual para la lactancia y para la alimentación del bebé para la… |
| Babyscripts | Miembros inscritas en Medicaid que están embarazadas. | Babyscripts es una plataforma de participación para la maternidad, basada en una aplicac… |
| Administración de los eventos clínicos | RMHP recibe alertas cuando los miembros son admitidos por un problema físico o del compo… | Los coordinadores del cuidado trabajan con el personal del hospital, trabajadores social… |
| Casos donde la justicia penal está involucrada | Los miembros que actualmente estén encarcelados y sean identificados por el Departamento… | RMHP confirmará la elegibilidad de Medicaid, analizará los antecedentes de condiciones f… |

After:

| |
|---|
| Nombre del programa Elegibilidad para participar Cómo usar el programa |
| Wellhop para la mamá y el bebé Miembros inscritas en Medicaid que están embarazadas. Wel… |
| SimpliFed Miembros inscritas que están embarazadas. SimpliFed ofrece apoyo virtual para … |
| Babyscripts Miembros inscritas en Medicaid que están embarazadas. Babyscripts es una pla… |
| Administración de los eventos clínicos RMHP recibe alertas cuando los miembros son admit… |
| Casos donde la justicia penal está involucrada Los miembros que actualmente estén encarc… |

### Dev 43: KS_LTC_Supplement-ES.pdf, page 21

**Kind:** Table cells, columns or rows moved

![dev page 43 with red boxes](synthetic_errors/5488558dfd80.jpg)

The drawn change made no difference here, so the draft is still right.

### Dev 44: MTRO-NG-4075650050-EPO-HSA-26-BRONZE-NS-INN-DEP-25-Calendar-Year-2026.pdf, page 1

**Kind:** Table cells, columns or rows moved

![dev page 44 with red boxes](synthetic_errors/039d3ba6b3e4.jpg)

**Error 1:** two rows were run together

Before:

| | | |
|---|---|---|
| Important Questions | Answers | Why This Matters: |
| Are there other deductibles for specific services? | No. | You don't have to meet deductibles for specific services. |
| What is the out-of-pocket limit for this plan? | Network: \$8,000 Individual / \$16,000 Family | The out-of-pocket limit is the most you could pay in a year for covered services. If you… |

After:

| | | |
|---|---|---|
| Important Questions | Answers | Why This Matters: |
| Are there other deductibles for specific services? What is the out-of-pocket limit for t… | No. Network: \$8,000 Individual / \$16,000 Family | You don't have to meet deductibles for specific services. The out-of-pocket limit is the… |

1 changed cell could not be placed on the picture, so it has no box.

### Dev 45: Sample-Medical-Policy-MA-SHOP-Choice-Plus-2025.pdf, page 162

**Kind:** Table cells, columns or rows moved

![dev page 45 with red boxes](synthetic_errors/5685fb2c144c.jpg)

**Error 1:** one column was cut into two

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| months. D5110 - Complete denture - maxillary. D5120 - Complete denture - mandibular. D51… |  |  |

After:

| | | | |
|---|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |  |  | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount | You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| months. D5110 - Complete denture - maxillary. D5120 - Complete denture - mandibular. D51… |  |  |  |

### Dev 46: 02110-choosing-a-medigap-policy.pdf, page 14

**Kind:** Words missing or doubled

![dev page 46 with red boxes](synthetic_errors/bb3d97584d97.jpg)

**Error 1:** these words were removed everywhere on the page: \$145 \$175. 72. She Wright a and is monthly pays premium

**Error 2:** this word was written twice each time: it’ll

### Dev 47: KS_LTC_Supplement.pdf, page 18

**Kind:** Table cells, columns or rows moved

![dev page 47 with red boxes](synthetic_errors/f07cfca300a8.jpg)

**Error 1:** two columns were run together

Before:

| | | | |
|---|---|---|---|
| Service | Description | Requirement | Home and Community-Based (HCBS) Waiver |
| Wraparound Facilitation | Wraparound facilitator is to form the wraparound team consisting of the member’s family,… | Prior Authorization | • Serious Emotional Disturbance |
| Independent Living/Skills Building | Designed to assist members who are or will be transitioning to adulthood with support in… | Prior Authorization | • Serious Emotional Disturbance |
| Targeted Case Management (TCM) | A state provided service to assist a person in gaining access to medical, social, educat… | Prior Authorization | • Intellectual/Developmental Disabilities |

After:

| | | |
|---|---|---|
| Service | Description | Requirement Home and Community-Based (HCBS) Waiver |
| Wraparound Facilitation | Wraparound facilitator is to form the wraparound team consisting of the member’s family,… | Prior Authorization • Serious Emotional Disturbance |
| Independent Living/Skills Building | Designed to assist members who are or will be transitioning to adulthood with support in… | Prior Authorization • Serious Emotional Disturbance |
| Targeted Case Management (TCM) | A state provided service to assist a person in gaining access to medical, social, educat… | Prior Authorization • Intellectual/Developmental Disabilities |

**Error 2:** one column was cut into two

Before:

| | | |
|---|---|---|
| Service | Description | Requirement Home and Community-Based (HCBS) Waiver |
| Wraparound Facilitation | Wraparound facilitator is to form the wraparound team consisting of the member’s family,… | Prior Authorization • Serious Emotional Disturbance |
| Independent Living/Skills Building | Designed to assist members who are or will be transitioning to adulthood with support in… | Prior Authorization • Serious Emotional Disturbance |
| Targeted Case Management (TCM) | A state provided service to assist a person in gaining access to medical, social, educat… | Prior Authorization • Intellectual/Developmental Disabilities |

After:

| | | | |
|---|---|---|---|
| Service | Description | Requirement Home and Community-Based | (HCBS) Waiver |
| Wraparound Facilitation | Wraparound facilitator is to form the wraparound team consisting of the member’s family,… | Prior Authorization • Serious | Emotional Disturbance |
| Independent Living/Skills Building | Designed to assist members who are or will be transitioning to adulthood with support in… | Prior Authorization • Serious | Emotional Disturbance |
| Targeted Case Management (TCM) | A state provided service to assist a person in gaining access to medical, social, educat… | Prior Authorization • | Intellectual/Developmental Disabilities |

**Error 3:** part of a column was moved by one row

Before:

| | | | |
|---|---|---|---|
| Service | Description | Requirement Home and Community-Based | (HCBS) Waiver |
| Wraparound Facilitation | Wraparound facilitator is to form the wraparound team consisting of the member’s family,… | Prior Authorization • Serious | Emotional Disturbance |
| Independent Living/Skills Building | Designed to assist members who are or will be transitioning to adulthood with support in… | Prior Authorization • Serious | Emotional Disturbance |
| Targeted Case Management (TCM) | A state provided service to assist a person in gaining access to medical, social, educat… | Prior Authorization • | Intellectual/Developmental Disabilities |

After:

| | | | |
|---|---|---|---|
| Service | Description | Requirement Home and Community-Based | (HCBS) Waiver |
| Wraparound Facilitation | Designed to assist members who are or will be transitioning to adulthood with support in… | Prior Authorization • Serious | Emotional Disturbance |
| Independent Living/Skills Building | A state provided service to assist a person in gaining access to medical, social, educat… | Prior Authorization • Serious | Emotional Disturbance |
| Targeted Case Management (TCM) | Wraparound facilitator is to form the wraparound team consisting of the member’s family,… | Prior Authorization • | Intellectual/Developmental Disabilities |

### Dev 48: Sample-Medical-Policy-MA-SHOP-Choice-EPO-2025.pdf, page 150

**Kind:** Table cells, columns or rows moved

![dev page 48 with red boxes](synthetic_errors/5b567efbe792.jpg)

**Error 1:** two cells were swapped

Before:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |
| porcelain fused to high noble alloys. D6077 - Implant supported retainer for metal FPD -… |  |

After:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< |
| porcelain fused to high noble alloys. D6077 - Implant supported retainer for metal FPD -… | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? |  |

**Error 2:** the table was turned into loose lines of text

Before:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< |
| porcelain fused to high noble alloys. D6077 - Implant supported retainer for metal FPD -… | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? |  |

After:

| |
|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |
| porcelain fused to high noble alloys. D6077 - Implant supported retainer for metal FPD -… |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? |

2 changed cells could not be placed on the picture, so they have no box.

### Dev 49: KS_LTC_Supplement-ES.pdf, page 19

**Kind:** Words missing or doubled

![dev page 49 with red boxes](synthetic_errors/ffe063420c5e.jpg)

**Error 1:** these words were removed everywhere on the page: Autorización cuidadores. previa y •

**Error 2:** this word was written twice each time: en

### Dev 50: KS_LTC_Supplement.pdf, page 16

**Kind:** Table cells, columns or rows moved

![dev page 50 with red boxes](synthetic_errors/f9ee78be7fb9.jpg)

**Error 1:** the table was turned into loose lines of text

Before:

| | | | |
|---|---|---|---|
| Service | Description | Requirement | Home and Community-Based (HCBS) Waiver |
| Residential Supports | Provides supervision and/or physical assistance with instrumental activities of daily li… | Prior Authorization | • Intellectual/Developmental Disabilities |
| Overnight Respite | A service that provides temporary direct care and supervision of the person, in order to… | Prior Authorization | • Intellectual/Developmental Disabilities |
| Supported Employment | Provides job support to people who work in, or want to work in, a competitive and integr… | Prior Authorization | • Intellectual/Developmental Disabilities |
| Intermittent Intensive Medical Care (IIMC) | Designed to provide the member with an additional service choice in order to meet specif… | Prior Authorization | • Technology Assisted |

After:

| |
|---|
| Service Description Requirement Home and Community-Based (HCBS) Waiver |
| Residential Supports Provides supervision and/or physical assistance with instrumental a… |
| Overnight Respite A service that provides temporary direct care and supervision of the p… |
| Supported Employment Provides job support to people who work in, or want to work in, a c… |
| Intermittent Intensive Medical Care (IIMC) Designed to provide the member with an additi… |

### Dev 51: KS_LTC_Supplement-ES.pdf, page 16

**Kind:** No stored text, picture only

![dev page 51 with red boxes](synthetic_errors/cba8c5894cdd.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Dev 52: omh_readmissions_guide.pdf, page 24

**Kind:** Words missing or doubled

![dev page 52 with red boxes](synthetic_errors/9a39f5a80bdd.jpg)

**Error 1:** these words were removed everywhere on the page: External Foster Partnerships Secure an and care, community, compe- competency cultural develop institutional involve linguistically make tent the

**Error 2:** this word was written twice each time: Resource

### Dev 53: MTRO-NG-3550400070-EPO-HSA-26-SILVER-NS-INN-DEP-25-Policy-Year-2026.pdf, page 1

**Kind:** Table cells, columns or rows moved

![dev page 53 with red boxes](synthetic_errors/1635d0473ae3.jpg)

**Error 1:** part of a column was moved by one row

Before:

| | | |
|---|---|---|
| Important Questions | Answers | Why This Matters: |
| What is the overall deductible? | Network: \$4,000 Individual / \$8,000 Family Per Policy year. | Generally, you must pay all of the costs from providers up to the deductible amount befo… |
| Are there services covered before you meet your deductible? | Yes. Preventive care is covered before you meet your deductible. | This plan covers some items and services even if you haven't yet met the deductible amou… |
| Are there other deductibles for specific services? | No. | You don't have to meet deductibles for specific services. |
| What is the out-of-pocket limit for this plan? | Network: \$7,200 Individual / \$14,400 Family | The out-of-pocket limit is the most you could pay in a year for covered services. If you… |
| What is not included in the out-of-pocket limit? | Premiums, balance-billing charges, and health care this plan doesn’t cover. | Even though you pay these expenses, they don't count toward the out-of-pocket limit. |

After:

| | | |
|---|---|---|
| Important Questions | Answers | Why This Matters: |
| What is the overall deductible? | Yes. Preventive care is covered before you meet your deductible. | Generally, you must pay all of the costs from providers up to the deductible amount befo… |
| Are there services covered before you meet your deductible? | No. | This plan covers some items and services even if you haven't yet met the deductible amou… |
| Are there other deductibles for specific services? | Network: \$7,200 Individual / \$14,400 Family | You don't have to meet deductibles for specific services. |
| What is the out-of-pocket limit for this plan? | Premiums, balance-billing charges, and health care this plan doesn’t cover. | The out-of-pocket limit is the most you could pay in a year for covered services. If you… |
| What is not included in the out-of-pocket limit? | Yes. See www.whyuhc.com/welcometouhc or call 1-800-444-6222 for a list of network provid… | Even though you pay these expenses, they don't count toward the out-of-pocket limit. |

**Error 2:** one column was cut into two

Before:

| | | |
|---|---|---|
| Important Questions | Answers | Why This Matters: |
| What is the overall deductible? | Yes. Preventive care is covered before you meet your deductible. | Generally, you must pay all of the costs from providers up to the deductible amount befo… |
| Are there services covered before you meet your deductible? | No. | This plan covers some items and services even if you haven't yet met the deductible amou… |
| Are there other deductibles for specific services? | Network: \$7,200 Individual / \$14,400 Family | You don't have to meet deductibles for specific services. |
| What is the out-of-pocket limit for this plan? | Premiums, balance-billing charges, and health care this plan doesn’t cover. | The out-of-pocket limit is the most you could pay in a year for covered services. If you… |
| What is not included in the out-of-pocket limit? | Yes. See www.whyuhc.com/welcometouhc or call 1-800-444-6222 for a list of network provid… | Even though you pay these expenses, they don't count toward the out-of-pocket limit. |

After:

| | | | |
|---|---|---|---|
| Important Questions | Answers | Why This | Matters: |
| What is the overall deductible? | Yes. Preventive care is covered before you meet your deductible. | Generally, you must pay all of the costs from providers up to the deductible amount befo… | other family members on the policy, the overall family deductible must be met before the… |
| Are there services covered before you meet your deductible? | No. | This plan covers some items and services even if you haven't yet met the deductible amou… | certain preventive services without cost sharing and before you meet your deductible. Se… |
| Are there other deductibles for specific services? | Network: \$7,200 Individual / \$14,400 Family | You don't have to meet | deductibles for specific services. |
| What is the out-of-pocket limit for this plan? | Premiums, balance-billing charges, and health care this plan doesn’t cover. | The out-of-pocket limit is the most you could pay in a year for covered services. If you… | plan, they have to meet their own out-of-pocket limits until the overall family out-of-p… |
| What is not included in the out-of-pocket limit? | Yes. See www.whyuhc.com/welcometouhc or call 1-800-444-6222 for a list of network provid… | Even though you pay these expenses, they | don't count toward the out-of-pocket limit. |

2 changed cells could not be placed on the picture, so they have no box.

### Dev 54: MTRO-NG-4075650050-EPO-HSA-26-BRONZE-NS-INN-DEP-25-Policy-Year-2026.pdf, page 4

**Kind:** Table cells, columns or rows moved

![dev page 54 with red boxes](synthetic_errors/aec48829b4ab.jpg)

**Error 1:** two cells were swapped

Before:

| | | | | |
|---|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
| ^^ | Inpatient services | 50% coinsurance | Not Covered | None |
| If you are pregnant | Office visits | No Charge | Not Covered | Cost sharing does not apply for preventive services. Depending on the type of services, … |

After:

| | | | | |
|---|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
| ^^ | Inpatient services | No Charge | Not Covered | None |
| If you are pregnant | Office visits | 50% coinsurance | Not Covered | Cost sharing does not apply for preventive services. Depending on the type of services, … |

**Error 2:** two rows were run together

Before:

| | | | | |
|---|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
| If you are pregnant | Office visits | 50% coinsurance | Not Covered | Cost sharing does not apply for preventive services. Depending on the type of services, … |
| ^^ | Childbirth/delivery professional services | 50% coinsurance | Not Covered | Maternity care may include tests and services described elsewhere in the SBC (i.e. ultra… |

After:

| | | | | |
|---|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
| If you are pregnant | Office visits Childbirth/delivery professional services | 50% coinsurance 50% coinsurance | Not Covered Not Covered | Cost sharing does not apply for preventive services. Depending on the type of services, … |

### Dev 55: KS_LTC_Supplement.pdf, page 15

**Kind:** Table cells, columns or rows moved

![dev page 55 with red boxes](synthetic_errors/b6a0dcf88473.jpg)

**Error 1:** two columns were run together

Before:

| | | | |
|---|---|---|---|
| Service | Description | Requirement | Home and Community-Based (HCBS) Waiver |
| Personal Care Services – Provider or Self-Directed | An attendant is trained to assist the member with activities he/she cannot perform or fo… | Prior Authorization | • Physically Disabled • Brain Injury • Technology Assisted • Intellectual/Developmental … |
| Therapies (Behavior, Cognitive, Occupational, Physical, and Speech/Language) | Therapy Services for Brain Injuries. Limited to 780 hours per calendar year for any comb… | Prior Authorization | • Brain Injury |
| Transitional Living Skills | Provide opportunities to develop and/or relearn skills for independence and quality of l… | Prior Authorization | • Brain Injury |
| Health Maintenance Monitoring | This service is available to members that choose to receive provider directed or self-di… | Prior Authorization Limited to 1 visit every 3 months | • Technology Assisted |

After:

| | | |
|---|---|---|
| Service | Description Requirement | Home and Community-Based (HCBS) Waiver |
| Personal Care Services – Provider or Self-Directed | An attendant is trained to assist the member with activities he/she cannot perform or fo… | • Physically Disabled • Brain Injury • Technology Assisted • Intellectual/Developmental … |
| Therapies (Behavior, Cognitive, Occupational, Physical, and Speech/Language) | Therapy Services for Brain Injuries. Limited to 780 hours per calendar year for any comb… | • Brain Injury |
| Transitional Living Skills | Provide opportunities to develop and/or relearn skills for independence and quality of l… | • Brain Injury |
| Health Maintenance Monitoring | This service is available to members that choose to receive provider directed or self-di… | • Technology Assisted |

**Error 2:** two cells were swapped

Before:

| | | |
|---|---|---|
| Service | Description Requirement | Home and Community-Based (HCBS) Waiver |
| Therapies (Behavior, Cognitive, Occupational, Physical, and Speech/Language) | Therapy Services for Brain Injuries. Limited to 780 hours per calendar year for any comb… | • Brain Injury |
| Transitional Living Skills | Provide opportunities to develop and/or relearn skills for independence and quality of l… | • Brain Injury |

After:

| | | |
|---|---|---|
| Service | Description Requirement | Home and Community-Based (HCBS) Waiver |
| Therapies (Behavior, Cognitive, Occupational, Physical, and Speech/Language) | Provide opportunities to develop and/or relearn skills for independence and quality of l… | • Brain Injury |
| Transitional Living Skills | Therapy Services for Brain Injuries. Limited to 780 hours per calendar year for any comb… | • Brain Injury |

### Dev 56: Sample-Medical-Policy-MA-SHOP-Choice-EPO-2025.pdf, page 149

**Kind:** Table cells, columns or rows moved

![dev page 56 with red boxes](synthetic_errors/49cfb0093255.jpg)

**Error 1:** two rows were run together

Before:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |
| D6057 - Custom fabricated abutment - includes placement. D6058 - Abutment supported porc… |  |

After:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? D6057 - Cus… | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |

### Dev 57: omh_readmissions_guide.pdf, page 29

**Kind:** Table and words

![dev page 57 with red boxes](synthetic_errors/9945d226bc55.jpg)

**Error 1:** one column was cut into two

Before:

| | | | | |
|---|---|---|---|---|
| Resource | Description | Source | Resource Type | Recommendation |
| Improving Quality and Achieving Equity: A Guide for Hospital Leaders | Guide aims to present evi-dence for racial and ethnic disparities in health care and pro… | The Disparities Solutions Center, Massachusetts General Hospital | Guide | Secure Buy-In |
| Disparities Impact Statement | Worksheet to support organizations in defining goals and establishing a strategy. | CMS Office of Minority Health | Tool | Collect Critical Data Multidisciplinary Team Secure Buy-In |
| CMS Framework for Health Equity 2022–2032 | Provides action oriented, results-driven approach for advancing health equity by improvi… | CMS Office of Minority Health | Framework | Collect Critical Data Identify Root Causes Respond to SDOH Culturally Competent Care |
| Screening for Social Determinants of Health in Populations with Complex Needs: Implement… | Examines organizations participating in Transform-ing Complex Care (TCC) Initiative cons… | Center for Health Care Strategies Inc. | Report | Collect Critical Data |
| ICD-10-CM Coding for Social Determinants of Health | Information on guidance for using Z codes, including ad-ditional tools and resources to … | Centers for Medicare & Medicaid Services | Tool | Collect Critical Data |

After:

| | | | | | |
|---|---|---|---|---|---|
| Resource | Description | Source | Resource Type |  | Recommendation |
| Improving Quality and Achieving Equity: A Guide for Hospital Leaders | Guide aims to present evi-dence for racial and ethnic disparities in health care and pro… | The Disparities Solutions Center, Massachusetts General Hospital | Guide | Secure | Buy-In |
| Disparities Impact Statement | Worksheet to support organizations in defining goals and establishing a strategy. | CMS Office of Minority Health | Tool | Collect Critical Data | Multidisciplinary Team Secure Buy-In |
| CMS Framework for Health Equity 2022–2032 | Provides action oriented, results-driven approach for advancing health equity by improvi… | CMS Office of Minority Health | Framework | Collect Critical Data Identify | Root Causes Respond to SDOH Culturally Competent Care |
| Screening for Social Determinants of Health in Populations with Complex Needs: Implement… | Examines organizations participating in Transform-ing Complex Care (TCC) Initiative cons… | Center for Health Care Strategies Inc. | Report | Collect | Critical Data |
| ICD-10-CM Coding for Social Determinants of Health | Information on guidance for using Z codes, including ad-ditional tools and resources to … | Centers for Medicare & Medicaid Services | Tool | Collect | Critical Data |

**Error 2:** two rows were run together

Before:

| | | | | | |
|---|---|---|---|---|---|
| Resource | Description | Source | Resource Type |  | Recommendation |
| CMS Framework for Health Equity 2022–2032 | Provides action oriented, results-driven approach for advancing health equity by improvi… | CMS Office of Minority Health | Framework | Collect Critical Data Identify | Root Causes Respond to SDOH Culturally Competent Care |
| Screening for Social Determinants of Health in Populations with Complex Needs: Implement… | Examines organizations participating in Transform-ing Complex Care (TCC) Initiative cons… | Center for Health Care Strategies Inc. | Report | Collect | Critical Data |

After:

| | | | | | |
|---|---|---|---|---|---|
| Resource | Description | Source | Resource Type |  | Recommendation |
| CMS Framework for Health Equity 2022–2032 Screening for Social Determinants of Health in… | Provides action oriented, results-driven approach for advancing health equity by improvi… | CMS Office of Minority Health Center for Health Care Strategies Inc. | Framework Report | Collect Critical Data Identify Collect | Root Causes Respond to SDOH Culturally Competent Care Critical Data |

**Error 3:** these words were removed everywhere on the page: CMS Data. Office disparities ethnic health in

**Error 4:** this word was written twice each time: Health

1 changed cell could not be placed on the picture, so it has no box.

### Dev 58: Sample-Medical-Policy-MA-SHOP-Choice-EPO-2025.pdf, page 153

**Kind:** Table and words

![dev page 58 with red boxes](synthetic_errors/4c9cb43a523d.jpg)

**Error 1:** two cells were swapped

Before:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |
| reattachment - maxillary. D8702 - Repair of fixed retainer, includes reattachment - mand… |  |

After:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< |
| reattachment - maxillary. D8702 - Repair of fixed retainer, includes reattachment - mand… | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? |  |

**Error 2:** these words were removed everywhere on the page: a available for only treatment

**Error 3:** this word was written twice each time: Procedure

### Dev 59: KS_LTC_Supplement-ES.pdf, page 17

**Kind:** Table cells, columns or rows moved

![dev page 59 with red boxes](synthetic_errors/38c5b8907e0b.jpg)

**Error 1:** one column was cut into two

Before:

| | | | |
|---|---|---|---|
| Servicio | Descripción | Requisito | Exención de Casa y Comunidad - (Home & Community based – HCBS) |
| Salud bucal | Procedimientos dentales (diagnóstico, cuidado profiláctico y reparador) y compra, ajuste… | Autorización previa HCBS | • Personas débiles de edad avanzada (si se cumplen ciertos criterios) |
| Servicios de cuidados personales – dirigida por un proveedor o auto-dirigida | Un asistente entrenado para asistirle al miembro con actividades que no puede hacer o pa… | Autorización previa | • Físicamente discapacitados • Lesión cerebral • Asistencia tecnológica • Discapacidades… |
| Terapias (de comportamiento, cognitiva, ocupacional, física y del habla/lenguaje) | Servicios de terapia para personas con lesiones del cerebro. Limitadas a 780 horas al añ… | Autorización previa | • Lesión cerebral |

After:

| | | | | |
|---|---|---|---|---|
| Servicio | Descripción |  | Requisito | Exención de Casa y Comunidad - (Home & Community based – HCBS) |
| Salud bucal | Procedimientos dentales (diagnóstico, cuidado profiláctico y reparador) y | compra, ajuste y reparación de dentaduras postizas. | Autorización previa HCBS | • Personas débiles de edad avanzada (si se cumplen ciertos criterios) |
| Servicios de cuidados personales – dirigida por un proveedor o auto-dirigida | Un asistente entrenado para asistirle al miembro con actividades que no puede hacer o pa… | lavar ropa, actividades de mantenimiento de salud, etc. Auto-dirección se encuentra disp… | Autorización previa | • Físicamente discapacitados • Lesión cerebral • Asistencia tecnológica • Discapacidades… |
| Terapias (de comportamiento, cognitiva, ocupacional, física y del habla/lenguaje) | Servicios de terapia para personas con lesiones del cerebro. Limitadas a 780 horas al añ… | combinación de terapias de BI (comportamiento, cognitiva, ocupacional, físico y de habla… | Autorización previa | • Lesión cerebral |

### Dev 60: KS_LTC_Supplement-ES.pdf, page 22

**Kind:** Words missing or doubled

![dev page 60 with red boxes](synthetic_errors/6809d82e51ad.jpg)

**Error 1:** these words were removed everywhere on the page: - Descripción Largo Plazo Servicio apoyo, de el la plan por proporcionado referencia y

**Error 2:** this word was written twice each time: a

### Dev 61: MD-Provider-Satisfaction-Report.pdf, page 7

**Kind:** Table cells, columns or rows moved

![dev page 61 with red boxes](synthetic_errors/85efeaf94f0f.jpg)

**Error 1:** two columns were run together

Before:

| | | |
|---|---|---|
| Attribute\`s | 2017 (Summary Rate – Excellent or Very Good) | 2016 (Summary Rate – Excellent or Very Good) |
| Finance Issues: |  |  |
| Accuracy of claims processing | 33.2% | 33.0% |
| Timeliness of initial claims processing | 31.7% | 34.2% |
| Timeliness of adjustment/appeal claims processing | 20.7% | 22.1% |
| Customer Service/Provider Relations: |  |  |

After:

| | |
|---|---|
| Attribute\`s 2017 (Summary Rate – Excellent or Very Good) | 2016 (Summary Rate – Excellent or Very Good) |
| Finance Issues: |  |
| Accuracy of claims processing 33.2% | 33.0% |
| Timeliness of initial claims processing 31.7% | 34.2% |
| Timeliness of adjustment/appeal claims processing 20.7% | 22.1% |
| Customer Service/Provider Relations: |  |

**Error 2:** two cells were swapped

Before:

| | |
|---|---|
| Attribute\`s 2017 (Summary Rate – Excellent or Very Good) | 2016 (Summary Rate – Excellent or Very Good) |
| Specialist network has an adequate number of specialists to whom I can refer patients 15… | 18.4% |
| Utilization Management: |  |

After:

| | |
|---|---|
| Attribute\`s 2017 (Summary Rate – Excellent or Very Good) | 2016 (Summary Rate – Excellent or Very Good) |
| Utilization Management: | 18.4% |
| Specialist network has an adequate number of specialists to whom I can refer patients 15… |  |

### Dev 62: Sample-Medical-Policy-MA-SHOP-Choice-Plus-2026.pdf, page 172

**Kind:** Table cells, columns or rows moved

![dev page 62 with red boxes](synthetic_errors/6ccc8e06f3de.jpg)

**Error 1:** one column was cut into two

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| D6082 - Implant supported crown - porcelain fused to predominantly base alloys. D6083 - … |  |  |

After:

| | | | |
|---|---|---|---|
| Amounts which you are required to pay as shown below | in the Schedule of Benefits are based on Allowed Dental Amounts. | \<\< | \<\< |
| What Are the Procedure Codes, | Benefit Description and Frequency Limitations? | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| D6082 - Implant supported crown - porcelain fused to predominantly base alloys. D6083 - … | screw per screw. D6090 - Repair of implant/abutment supported prosthesis. D6091 - Replac… |  |  |

**Error 2:** two cells were swapped

Before:

| | | | |
|---|---|---|---|
| Amounts which you are required to pay as shown below | in the Schedule of Benefits are based on Allowed Dental Amounts. | \<\< | \<\< |
| What Are the Procedure Codes, | Benefit Description and Frequency Limitations? | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| D6082 - Implant supported crown - porcelain fused to predominantly base alloys. D6083 - … | screw per screw. D6090 - Repair of implant/abutment supported prosthesis. D6091 - Replac… |  |  |

After:

| | | | |
|---|---|---|---|
| Amounts which you are required to pay as shown below | in the Schedule of Benefits are based on Allowed Dental Amounts. | \<\< | \<\< |
| What Are the Procedure Codes, | screw per screw. D6090 - Repair of implant/abutment supported prosthesis. D6091 - Replac… | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| D6082 - Implant supported crown - porcelain fused to predominantly base alloys. D6083 - … | Benefit Description and Frequency Limitations? |  |  |

### Dev 63: Sample-Medical-Policy-MA-SHOP-Choice-Plus-2026.pdf, page 157

**Kind:** Table cells, columns or rows moved

![dev page 63 with red boxes](synthetic_errors/a768d192401a.jpg)

**Error 1:** two cells were swapped

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| D3310 - Endodontic therapy, anterior tooth (excluding final restoration). D3320 - Endodo… |  |  |

After:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| D3310 - Endodontic therapy, anterior tooth (excluding final restoration). D3320 - Endodo… | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? |  |  |

**Error 2:** two columns were run together

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| D3310 - Endodontic therapy, anterior tooth (excluding final restoration). D3320 - Endodo… | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? |  |  |
| The following services are not subject to a frequency limit. D3351 - Apexification/recal… | 20% | 40% |
| The following services are not subject to a frequency limit. D3410 - Apicoectomy - anter… | 20% | 40% |

After:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |  |
| D3310 - Endodontic therapy, anterior tooth (excluding final restoration). D3320 - Endodo… | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. Ou… |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? |  |
| The following services are not subject to a frequency limit. D3351 - Apexification/recal… | 20% 40% |
| The following services are not subject to a frequency limit. D3410 - Apicoectomy - anter… | 20% 40% |

### Dev 64: KS_LTC_Supplement.pdf, page 14

**Kind:** Words missing or doubled

![dev page 64 with red boxes](synthetic_errors/dea7fb5e7c4a.jpg)

**Error 1:** these words were removed everywhere on the page: A Brain Disabled Home Injury Limited Telehealth calendar date. monitoring remote •

**Error 2:** this word was written twice each time: out

### Dev 65: Sample-Medical-Policy-MA-SHOP-Choice-Plus-2025.pdf, page 168

**Kind:** Table cells, columns or rows moved

![dev page 65 with red boxes](synthetic_errors/00cacd0f9682.jpg)

**Error 1:** two columns were run together

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| tooth - partially bony. D7240 - Removal of impacted tooth - completely bony. D7241 - Rem… |  |  |
| The following service is not subject to a frequency limit. D7270 - Tooth reimplantation … | 20% | 40% |
| The following service is not subject to a frequency limit. D7280 - Surgical access expos… | 20% | 40% |
| The following services are not subject to a frequency limit. D7310 - Alveoloplasty in co… | 20% | 40% |

After:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |  |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. Ou… |
| tooth - partially bony. D7240 - Removal of impacted tooth - completely bony. D7241 - Rem… |  |
| The following service is not subject to a frequency limit. D7270 - Tooth reimplantation … | 20% 40% |
| The following service is not subject to a frequency limit. D7280 - Surgical access expos… | 20% 40% |
| The following services are not subject to a frequency limit. D7310 - Alveoloplasty in co… | 20% 40% |

### Dev 66: Sample-Medical-Policy-MA-SHOP-Choice-Plus-2025.pdf, page 156

**Kind:** Table cells, columns or rows moved

![dev page 66 with red boxes](synthetic_errors/6c83ee486681.jpg)

**Error 1:** part of a column was moved by one row

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| noble metal. D2781 - Crown - 3/4 cast predominately base metal. D2783 - Crown - 3/4 porc… |  |  |
| The following service is not subject to a frequency limit. D2940 - Protective restoration. | 50% | 50% |
| The following services are limited to one time per tooth every 60 months. D2950 - Core b… | 50% | 50% |

After:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| noble metal. D2781 - Crown - 3/4 cast predominately base metal. D2783 - Crown - 3/4 porc… | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| The following service is not subject to a frequency limit. D2940 - Protective restoration. |  |  |
| The following services are limited to one time per tooth every 60 months. D2950 - Core b… | 50% | 50% |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | 50% | 50% |

**Error 2:** one column was cut into two

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| noble metal. D2781 - Crown - 3/4 cast predominately base metal. D2783 - Crown - 3/4 porc… | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| The following service is not subject to a frequency limit. D2940 - Protective restoration. |  |  |
| The following services are limited to one time per tooth every 60 months. D2950 - Core b… | 50% | 50% |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | 50% | 50% |

After:

| | | | |
|---|---|---|---|
| Amounts which you are required to pay | as shown below in the Schedule of Benefits are based on Allowed Dental Amounts. | \<\< | \<\< |
| noble metal. D2781 - Crown - 3/4 cast predominately base metal. D2783 - Crown - 3/4 porc… | - Crown - full cast noble metal. D2794 - Crown - titanium and titanium alloys. D2930 - P… | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| The following service is | not subject to a frequency limit. D2940 - Protective restoration. |  |  |
| The following services are limited to | one time per tooth every 60 months. D2950 - Core buildup, including | 50% | 50% |
| What Are the | Procedure Codes, Benefit Description and Frequency Limitations? | 50% | 50% |

### Dev 67: Sample-Medical-Policy-MA-SHOP-Choice-Plus-2026.pdf, page 163

**Kind:** Table cells, columns or rows moved

![dev page 67 with red boxes](synthetic_errors/05b9d1901688.jpg)

**Error 1:** two columns were run together

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. | Out-of-Network Benefits - The Amount You Pay Which is Shown as a Percentage of Allowed D… |
| maxillary. D5422 - Adjust partial denture - mandibular. D5511 - Repair broken complete d… |  |  |
| The following services are limited to rebasing performed more than 6 months after the in… | 50% | 50% |

After:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |  |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. Ou… |
| maxillary. D5422 - Adjust partial denture - mandibular. D5511 - Repair broken complete d… |  |
| The following services are limited to rebasing performed more than 6 months after the in… | 50% 50% |

**Error 2:** part of a column was moved by one row

Before:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |  |
| maxillary. D5422 - Adjust partial denture - mandibular. D5511 - Repair broken complete d… |  |
| The following services are limited to rebasing performed more than 6 months after the in… | 50% 50% |

After:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |  |
| The following services are limited to rebasing performed more than 6 months after the in… |  |
| maxillary. D5422 - Adjust partial denture - mandibular. D5511 - Repair broken complete d… | 50% 50% |

**Error 3:** two cells were swapped

Before:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |  |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. Ou… |
| The following services are limited to rebasing performed more than 6 months after the in… |  |

After:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |  |
| The following services are limited to rebasing performed more than 6 months after the in… | Network Benefits - The Amount You Pay Which May Include a Co-insurance or Co-Payment. Ou… |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? |  |

### Dev 68: Sample-Medical-Policy-MA-SHOP-Choice-Plus-2026.pdf, page 165

**Kind:** Table and words

![dev page 68 with red boxes](synthetic_errors/ceb4bfa89c7e.jpg)

**Error 1:** two cells were swapped

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| D6210 - Pontic - cast high noble metal. D6211 - Pontic - cast predominately base metal. … |  |  |
| The following services are not subject to a frequency limit. D6545 - Retainer - cast met… | 50% | 50% |

After:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| The following services are not subject to a frequency limit. D6545 - Retainer - cast met… |  |  |
| D6210 - Pontic - cast high noble metal. D6211 - Pontic - cast predominately base metal. … | 50% | 50% |

**Error 2:** these words were removed everywhere on the page: The following services

**Error 3:** this word was written twice each time: noble

### Dev 69: UHC-Admin-Drug-Chart.pdf, page 5

**Kind:** Table and words

![dev page 69 with red boxes](synthetic_errors/9342ebbf8eb3.jpg)

**Error 1:** two rows were run together

Before:

| | | | | |
|---|---|---|---|---|
| Medication name | Therapeutic class | Code(s) | Specialty pharmacy | National ancillary network infusion provider(s) |
| Elelyso® | Enzyme deficiency (Gaucher disease) | J3060 | Accredo Health Group Caremark (CVS Specialty) Option Care Health Orsini Pharmaceutical S… | AleraCare FloMed Infusion Services Metro Infusion Center |
| Elfabrio® | Enzyme replacement therapy | J2508 | Eversana | Option Care Health |

After:

| | | | | |
|---|---|---|---|---|
| Medication name | Therapeutic class | Code(s) | Specialty pharmacy | National ancillary network infusion provider(s) |
| Elelyso® Elfabrio® | Enzyme deficiency (Gaucher disease) Enzyme replacement therapy | J3060 J2508 | Accredo Health Group Caremark (CVS Specialty) Option Care Health Orsini Pharmaceutical S… | AleraCare FloMed Infusion Services Metro Infusion Center Option Care Health |

**Error 2:** two cells were swapped

Before:

| | | | | |
|---|---|---|---|---|
| Medication name | Therapeutic class | Code(s) | Specialty pharmacy | National ancillary network infusion provider(s) |
| Cutaquig® | Immune globulin | J1551 | Accredo Health Group Optum Infusion | Option Care Health PromptCare Home Infusion Soleo Health |
| Cuvitru™ | Immune globulin | J1555 | Accredo Health Group Optum Infusion | AleraCare FloMed Infusion Services Metro Infusion Center |

After:

| | | | | |
|---|---|---|---|---|
| Medication name | Therapeutic class | Code(s) | Specialty pharmacy | National ancillary network infusion provider(s) |
| Cutaquig® | Immune globulin | J1555 | Accredo Health Group Optum Infusion | Option Care Health PromptCare Home Infusion Soleo Health |
| Cuvitru™ | Immune globulin | J1551 | Accredo Health Group Optum Infusion | AleraCare FloMed Infusion Services Metro Infusion Center |

**Error 3:** these words were removed everywhere on the page: (CVS Accredo Caremark Enzyme Group Health J1743 Specialty) replacement therapy

### Dev 70: Sample-Medical-Policy-MA-SHOP-Choice-Plus-2026.pdf, page 167

**Kind:** Table cells, columns or rows moved

![dev page 70 with red boxes](synthetic_errors/bdc2044c4705.jpg)

**Error 1:** part of a column was moved by one row

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| The following service is not subject to a frequency limit. D7270 - Tooth reimplantation … | 20% | 40% |
| The following service is not subject to a frequency limit. D7280 - Surgical access expos… | 20% | 40% |
| The following services are not subject to a frequency limit. D7310 - Alveoloplasty in co… | 20% | 40% |

After:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< | \<\< |
| The following service is not subject to a frequency limit. D7280 - Surgical access expos… | 20% | 40% |
| The following services are not subject to a frequency limit. D7310 - Alveoloplasty in co… | 20% | 40% |
| The following service is not subject to a frequency limit. D7270 - Tooth reimplantation … | 20% | 40% |

### Dev 71: UHC_Broker_Compensation_Guide.pdf, page 3

**Kind:** Table and words

![dev page 71 with red boxes](synthetic_errors/17ce354d194b.jpg)

**Error 1:** two rows were run together

Before:

| | |
|---|---|
| Required Information | Location |
| Base commissions, service fees and consulting fees | Small Group: Producer Performance Guide UHC Global, Large and Key Accounts: In the Quote… |
| Service Fee or Consulting Fee | Small Group: Quote or Renewal Package, Medical base commissions Large and Key: In the Qu… |

After:

| | |
|---|---|
| Required Information | Location |
| Base commissions, service fees and consulting fees Service Fee or Consulting Fee | Small Group: Producer Performance Guide UHC Global, Large and Key Accounts: In the Quote… |

**Error 2:** these words were removed everywhere on the page: Please advice. contact general information intended is legal or provide tax to your,

**Error 3:** this word was written twice each time: Service

### Dev 72: KS_LTC_Supplement-ES.pdf, page 24

**Kind:** Words missing or doubled

![dev page 72 with red boxes](synthetic_errors/885b9a7634be.jpg)

**Error 1:** these words were removed everywhere on the page: Casa Exención de un utilización

**Error 2:** this word was written twice each time: Este

### Dev 73: Large-Group-Aggregate-Rate-and-Prescription-Drug-Cost-Data-UHCCA-2023.pdf, page 16

**Kind:** Words missing or doubled

![dev page 73 with red boxes](synthetic_errors/fbae5558e7b4.jpg)

**Error 1:** these words were removed everywhere on the page: actuarial and briefly describing distribution of rate the

**Error 2:** this word was written twice each time: Total

### Dev 74: UHC-Admin-Drug-Chart.pdf, page 7

**Kind:** Garbled letters

![dev page 74 with red boxes](synthetic_errors/bd15d35a4f79.jpg)

**Error 1:** 20 different words were turned into unreadable signs

Before:

| |
|---|
| PCA-1-26-01337-E&I-QRG\_07152026 Medication name Therapeutic class Code(s) Specialty phar… |

After:

| |
|---|
| ������������������������������� Medication name Therapeutic class Code(s) Specialty phar… |

### Dev 75: MTRO-NG-2540125080-EPO-ME-26-GOLD-NS-INN-DEP-25-Policy-Year-2026.pdf, page 4

**Kind:** Table cells, columns or rows moved

![dev page 75 with red boxes](synthetic_errors/4104e3326df7.jpg)

**Error 1:** two rows were run together

Before:

| | | | | |
|---|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
| If you need mental health, behavioral health, or substance abuse services | Outpatient services | \$40 copay per visit, deductible does not apply | Not Covered | Network partial hospitalization/intensive outpatient treatment/high intensity outpatient… |
| ^^ | Inpatient services | 20% coinsurance | Not Covered | None |

After:

| | | | | |
|---|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
| If you need mental health, behavioral health, or substance abuse services | Outpatient services Inpatient services | \$40 copay per visit, deductible does not apply 20% coinsurance | Not Covered Not Covered | Network partial hospitalization/intensive outpatient treatment/high intensity outpatient… |

**Error 2:** two columns were run together

Before:

| | | | | |
|---|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
| ^^ | ^^ | Network Provider (You will pay the least) | Out-of-Network Provider (You will pay the most) | ^^ |
| If you need mental health, behavioral health, or substance abuse services | Outpatient services Inpatient services | \$40 copay per visit, deductible does not apply 20% coinsurance | Not Covered Not Covered | Network partial hospitalization/intensive outpatient treatment/high intensity outpatient… |
| If you are pregnant | Office visits | No Charge | Not Covered | Cost sharing does not apply for preventive services. Depending on the type of services, … |
| ^^ | Childbirth/delivery professional services | 20% coinsurance | Not Covered | Maternity care may include tests and services described elsewhere in the SBC (i.e. ultra… |
| ^^ | Childbirth/delivery facility services | 20% coinsurance | Not Covered | None |

After:

| | | | |
|---|---|---|---|
| Common Medical Event Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
|  | Network Provider (You will pay the least) | Out-of-Network Provider (You will pay the most) | ^^ |
| If you need mental health, behavioral health, or substance abuse services Outpatient ser… | \$40 copay per visit, deductible does not apply 20% coinsurance | Not Covered Not Covered | Network partial hospitalization/intensive outpatient treatment/high intensity outpatient… |
| If you are pregnant Office visits | No Charge | Not Covered | Cost sharing does not apply for preventive services. Depending on the type of services, … |
| Childbirth/delivery professional services | 20% coinsurance | Not Covered | Maternity care may include tests and services described elsewhere in the SBC (i.e. ultra… |
| Childbirth/delivery facility services | 20% coinsurance | Not Covered | None |

**Error 3:** one column was cut into two

Before:

| | | | |
|---|---|---|---|
| Common Medical Event Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
|  | Network Provider (You will pay the least) | Out-of-Network Provider (You will pay the most) | ^^ |
| If you need mental health, behavioral health, or substance abuse services Outpatient ser… | \$40 copay per visit, deductible does not apply 20% coinsurance | Not Covered Not Covered | Network partial hospitalization/intensive outpatient treatment/high intensity outpatient… |
| If you are pregnant Office visits | No Charge | Not Covered | Cost sharing does not apply for preventive services. Depending on the type of services, … |
| Childbirth/delivery professional services | 20% coinsurance | Not Covered | Maternity care may include tests and services described elsewhere in the SBC (i.e. ultra… |
| Childbirth/delivery facility services | 20% coinsurance | Not Covered | None |

After:

| | | | | |
|---|---|---|---|---|
| Common Medical Event Services You May Need | What You | Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
|  | Network Provider (You | will pay the least) | Out-of-Network Provider (You will pay the most) | ^^ |
| If you need mental health, behavioral health, or substance abuse services Outpatient ser… | \$40 copay per visit, deductible | does not apply 20% coinsurance | Not Covered Not Covered | Network partial hospitalization/intensive outpatient treatment/high intensity outpatient… |
| If you are pregnant Office visits | No | Charge | Not Covered | Cost sharing does not apply for preventive services. Depending on the type of services, … |
| Childbirth/delivery professional services | 20% | coinsurance | Not Covered | Maternity care may include tests and services described elsewhere in the SBC (i.e. ultra… |
| Childbirth/delivery facility services | 20% | coinsurance | Not Covered | None |

### Dev 76: KS_LTC_Supplement-ES.pdf, page 15

**Kind:** Table cells, columns or rows moved

![dev page 76 with red boxes](synthetic_errors/491b70c7132c.jpg)

**Error 1:** two rows were run together

Before:

| | | | |
|---|---|---|---|
| Servicio | Descripción | Requisito | Exención de Casa y Comunidad - (Home & Community based – HCBS) |
| Servicios de cuidados personales – de un proveedor o auto-dirigido (continuación) | Nivel 2 – las actividades pueden incluir: • Asistencia física para bañarse, vestirse, ca… | Autorización previa | • Personas débiles de edad avanzada |
| Recordatorio de medicamentos/Sistema de dispensación de medicación | Este sistema le provee al miembro con recordatorios para tomar sus medicamentos a la hor… | Autorización previa | • Personas débiles de edad avanzada • Físicamente discapacitados • Lesión cerebral |

After:

| | | | |
|---|---|---|---|
| Servicio | Descripción | Requisito | Exención de Casa y Comunidad - (Home & Community based – HCBS) |
| Servicios de cuidados personales – de un proveedor o auto-dirigido (continuación) Record… | Nivel 2 – las actividades pueden incluir: • Asistencia física para bañarse, vestirse, ca… | Autorización previa Autorización previa | • Personas débiles de edad avanzada • Personas débiles de edad avanzada • Físicamente di… |

**Error 2:** one column was cut into two

Before:

| | | | |
|---|---|---|---|
| Servicio | Descripción | Requisito | Exención de Casa y Comunidad - (Home & Community based – HCBS) |
| Servicios de cuidados personales – de un proveedor o auto-dirigido (continuación) Record… | Nivel 2 – las actividades pueden incluir: • Asistencia física para bañarse, vestirse, ca… | Autorización previa Autorización previa | • Personas débiles de edad avanzada • Personas débiles de edad avanzada • Físicamente di… |

After:

| | | | | |
|---|---|---|---|---|
| Servicio |  | Descripción | Requisito | Exención de Casa y Comunidad - (Home & Community based – HCBS) |
| Servicios de cuidados personales – de un proveedor o auto-dirigido (continuación) Record… | Nivel 2 – las actividades pueden incluir: • Asistencia física para bañarse, vestirse, ca… | 3 – las actividades incluyen niveles 1 y 2 arriba mencionados pero se hacen en casas de … | Autorización previa Autorización previa | • Personas débiles de edad avanzada • Personas débiles de edad avanzada • Físicamente di… |

**Error 3:** one column was cut into two

Before:

| | | | | |
|---|---|---|---|---|
| Servicio |  | Descripción | Requisito | Exención de Casa y Comunidad - (Home & Community based – HCBS) |
| Servicios de cuidados personales – de un proveedor o auto-dirigido (continuación) Record… | Nivel 2 – las actividades pueden incluir: • Asistencia física para bañarse, vestirse, ca… | 3 – las actividades incluyen niveles 1 y 2 arriba mencionados pero se hacen en casas de … | Autorización previa Autorización previa | • Personas débiles de edad avanzada • Personas débiles de edad avanzada • Físicamente di… |

After:

| | | | | | |
|---|---|---|---|---|---|
| Servicio |  | Descripción | Requisito | Exención de Casa y Comunidad - (Home & | Community based – HCBS) |
| Servicios de cuidados personales – de un proveedor o auto-dirigido (continuación) Record… | Nivel 2 – las actividades pueden incluir: • Asistencia física para bañarse, vestirse, ca… | 3 – las actividades incluyen niveles 1 y 2 arriba mencionados pero se hacen en casas de … | Autorización previa Autorización previa | • Personas débiles de edad avanzada • Personas débiles de edad avanzada | • Físicamente discapacitados • Lesión cerebral |

### Dev 77: MTRO-NG-2540125080-EPO-ME-26-GOLD-NS-INN-DEP-25-Policy-Year-2026.pdf, page 1

**Kind:** Table cells, columns or rows moved

![dev page 77 with red boxes](synthetic_errors/a7472f441766.jpg)

**Error 1:** the table was turned into loose lines of text

Before:

| | | |
|---|---|---|
| Important Questions | Answers | Why This Matters: |
| What is the overall deductible? | Network: \$1,250 Individual / \$2,500 Family Per Policy year. | Generally, you must pay all of the costs from providers up to the deductible amount befo… |
| Are there services covered before you meet your deductible? | Yes. Preventive care and certain benefit categories with a copay are covered before you … | This plan covers some items and services even if you haven't yet met the deductible amou… |
| Are there other deductibles for specific services? | Yes, Prescription drugs -- \$150 per person does not apply to Tier 1 drugs. There are no … | You must pay all of the costs for these services up to the specific deductible amount be… |
| What is the out-of-pocket limit for this plan? | Network: \$6,700 Individual / \$13,400 Family | The out-of-pocket limit is the most you could pay in a year for covered services. If you… |
| What is not included in the out-of-pocket limit? | Premiums, balance-billing charges, and health care this plan doesn’t cover. | Even though you pay these expenses, they don't count toward the out-of-pocket limit. |

After:

| |
|---|
| Important Questions Answers Why This Matters: |
| What is the overall deductible? Network: \$1,250 Individual / \$2,500 Family Per Policy ye… |
| Are there services covered before you meet your deductible? Yes. Preventive care and cer… |
| Are there other deductibles for specific services? Yes, Prescription drugs -- \$150 per p… |
| What is the out-of-pocket limit for this plan? Network: \$6,700 Individual / \$13,400 Fami… |
| What is not included in the out-of-pocket limit? Premiums, balance-billing charges, and … |

2 changed cells could not be placed on the picture, so they have no box.

### Dev 78: KS_LTC_Supplement-ES.pdf, page 13

**Kind:** No stored text, picture only

![dev page 78 with red boxes](synthetic_errors/750b17e88c0b.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Dev 79: MTRO-GT-4075650050-EPO-HSA-25-BRONZE-NS-INN-DEP-25-Policy-Year-2025.pdf, page 4

**Kind:** Table and words

![dev page 79 with red boxes](synthetic_errors/c5ad400a4b76.jpg)

**Error 1:** two columns were run together

Before:

| | | | | |
|---|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
| ^^ | ^^ | Network Provider (You will pay the least) | Out-of-Network Provider (You will pay the most) | ^^ |
| If you have a hospital stay | Facility fee (e.g., hospital room) | 50% coinsurance | Not Covered | None |
| ^^ | Physician/surgeon fees | 50% coinsurance | Not Covered | None |
| If you need mental health, behavioral health, or substance abuse services | Outpatient services | \$75 copay per visit | Not Covered | Network partial hospitalization/intensive outpatient treatment/high intensity outpatient… |
| ^^ | Inpatient services | 50% coinsurance | Not Covered | None |

After:

| | | | |
|---|---|---|---|
| Common Medical Event | Services You May Need What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
| ^^ | Network Provider (You will pay the least) | Out-of-Network Provider (You will pay the most) | ^^ |
| If you have a hospital stay | Facility fee (e.g., hospital room) 50% coinsurance | Not Covered | None |
| ^^ | Physician/surgeon fees 50% coinsurance | Not Covered | None |
| If you need mental health, behavioral health, or substance abuse services | Outpatient services \$75 copay per visit | Not Covered | Network partial hospitalization/intensive outpatient treatment/high intensity outpatient… |
| ^^ | Inpatient services 50% coinsurance | Not Covered | None |

**Error 2:** the table was turned into loose lines of text

Before:

| | | | |
|---|---|---|---|
| Common Medical Event | Services You May Need What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
| ^^ | Network Provider (You will pay the least) | Out-of-Network Provider (You will pay the most) | ^^ |
| If you have a hospital stay | Facility fee (e.g., hospital room) 50% coinsurance | Not Covered | None |
| ^^ | Physician/surgeon fees 50% coinsurance | Not Covered | None |
| If you need mental health, behavioral health, or substance abuse services | Outpatient services \$75 copay per visit | Not Covered | Network partial hospitalization/intensive outpatient treatment/high intensity outpatient… |
| ^^ | Inpatient services 50% coinsurance | Not Covered | None |

After:

| |
|---|
| Common Medical Event Services You May Need What You Will Pay Limitations, Exceptions, & … |
| Network Provider (You will pay the least) Out-of-Network Provider (You will pay the most) |
| If you have a hospital stay Facility fee (e.g., hospital room) 50% coinsurance Not Cover… |
| Physician/surgeon fees 50% coinsurance Not Covered None |
| If you need mental health, behavioral health, or substance abuse services Outpatient ser… |
| Inpatient services 50% coinsurance Not Covered None |

**Error 3:** these words were removed everywhere on the page: 50% Childbirth/delivery Covered Not Physical, Speech and coinsurance policy professional services year:

**Error 4:** this word was written twice each time: Provider

### Dev 80: KS_LTC_Supplement.pdf, page 19

**Kind:** Table and words

![dev page 80 with red boxes](synthetic_errors/2c93bdd7c96b.jpg)

**Error 1:** the table was turned into loose lines of text

Before:

| | | | |
|---|---|---|---|
| Service | Description | Requirement | Home and Community-Based (HCBS) Waiver |
| Short Term Respite Care | Provides temporary direct care and supervision for the member. The primary purpose is to… | Prior Authorization | • Serious Emotional Disturbance • Autism |
| Parent Support and Training | Designed to benefit members experiencing a serious emotional disturbance who without wai… | Prior Authorization | • Serious Emotional Disturbance • Autism |

After:

| |
|---|
| Service Description Requirement Home and Community-Based (HCBS) Waiver |
| Short Term Respite Care Provides temporary direct care and supervision for the member. T… |
| Parent Support and Training Designed to benefit members experiencing a serious emotional… |

**Error 2:** these words were removed everywhere on the page: a and disturbance emotional experiencing for member. members serious supervision the who without

**Error 3:** this word was written twice each time: families/caregivers

### Dev 81: KS_LTC_Supplement.pdf, page 10

**Kind:** Table cells, columns or rows moved

![dev page 81 with red boxes](synthetic_errors/c3f6791ae6af.jpg)

**Error 1:** part of a column was moved by one row

Before:

| | | | |
|---|---|---|---|
| Service | Description | Requirement | Home and Community-Based (HCBS) Waiver |
| Personal Emergency Response System (PERS) | A call button so the member can get help in an emergency. Use it when the caregiver is n… | Prior Authorization | • Frail Elderly • Physically Disabled • Brain Injury • Intellectual/Developmental Disabi… |
| Adult Day Care | A place that provides supervised care and activities during the day. | Prior Authorization | • Frail Elderly |
| Day Supports | Out of home activities that help adults who are no longer eligible for school services m… | Prior Authorization | • Intellectual/Developmental Disabilities |

After:

| | | | |
|---|---|---|---|
| Service | Description | Requirement | Home and Community-Based (HCBS) Waiver |
| Personal Emergency Response System (PERS) | A call button so the member can get help in an emergency. Use it when the caregiver is n… | Prior Authorization | • Frail Elderly |
| Adult Day Care | A place that provides supervised care and activities during the day. | Prior Authorization | • Intellectual/Developmental Disabilities |
| Day Supports | Out of home activities that help adults who are no longer eligible for school services m… | Prior Authorization | • Frail Elderly • Physically Disabled • Brain Injury • Intellectual/Developmental Disabi… |

### Dev 82: KS_LTC_Supplement-ES.pdf, page 12

**Kind:** Table and words

![dev page 82 with red boxes](synthetic_errors/2b0f175c2d92.jpg)

**Error 1:** one column was cut into two

Before:

| | | | |
|---|---|---|---|
| Servicio | Descripción | Requisito | Exención de Casa y Comunidad - (Home & Community based – HCBS) |
| Centros de cuidados para adultos durante el día | Un sitio que provee cuidados y actividades supervisados durante el día. | Autorización previa | • Personas débiles de edad avanzada |
| Apoyos diurnos | Actividades fuera del hogar que ayudan a los adultos que ya no son elegibles para los se… | Autorización previa | • Discapacidades intelectuales/del desarrollo |
| Asistencia tecnológica y/o modificaciones en el hogar | La asistencia tecnológica son actividades que mejoran o asisten la vida diaria, pueden i… | Autorización previa | • Físicamente discapacitados • Asistencia tecnológica • Lesión cerebral • Personas débil… |

After:

| | | | | |
|---|---|---|---|---|
|  | Servicio | Descripción | Requisito | Exención de Casa y Comunidad - (Home & Community based – HCBS) |
| Centros de cuidados | para adultos durante el día | Un sitio que provee cuidados y actividades supervisados durante el día. | Autorización previa | • Personas débiles de edad avanzada |
| Apoyos | diurnos | Actividades fuera del hogar que ayudan a los adultos que ya no son elegibles para los se… | Autorización previa | • Discapacidades intelectuales/del desarrollo |
| Asistencia tecnológica | y/o modificaciones en el hogar | La asistencia tecnológica son actividades que mejoran o asisten la vida diaria, pueden i… | Autorización previa | • Físicamente discapacitados • Asistencia tecnológica • Lesión cerebral • Personas débil… |

**Error 2:** the table was turned into loose lines of text

Before:

| | | | | |
|---|---|---|---|---|
|  | Servicio | Descripción | Requisito | Exención de Casa y Comunidad - (Home & Community based – HCBS) |
| Centros de cuidados | para adultos durante el día | Un sitio que provee cuidados y actividades supervisados durante el día. | Autorización previa | • Personas débiles de edad avanzada |
| Apoyos | diurnos | Actividades fuera del hogar que ayudan a los adultos que ya no son elegibles para los se… | Autorización previa | • Discapacidades intelectuales/del desarrollo |
| Asistencia tecnológica | y/o modificaciones en el hogar | La asistencia tecnológica son actividades que mejoran o asisten la vida diaria, pueden i… | Autorización previa | • Físicamente discapacitados • Asistencia tecnológica • Lesión cerebral • Personas débil… |

After:

| |
|---|
| Servicio Descripción Requisito Exención de Casa y Comunidad - (Home & Community based – … |
| Centros de cuidados para adultos durante el día Un sitio que provee cuidados y actividad… |
| Apoyos diurnos Actividades fuera del hogar que ayudan a los adultos que ya no son elegib… |
| Asistencia tecnológica y/o modificaciones en el hogar La asistencia tecnológica son acti… |

**Error 3:** these words were removed everywhere on the page: Limitadas a rampas.

**Error 4:** this word was written twice each time: Casa

### Dev 83: KS_LTC_Supplement-ES.pdf, page 25

**Kind:** Table and words

![dev page 83 with red boxes](synthetic_errors/d0d88fabdf13.jpg)

**Error 1:** two rows were run together

Before:

| | | | |
|---|---|---|---|
| Servicio | Descripción | Requisito | Exención de Casa y Comunidad - (Home & Community based – HCBS) |
| Visita de evaluación de enfermería | Evaluación completada por una enfermera para conocer cuál trabajador de servicios de los… | Autorización previa | • Personas débiles de edad avanzada |
| Supervisión del bienestar | Permite visitas regulares de enfermería programadas para controlar el estado de salud y … | Autorización previa | • Personas débiles de edad avanzada • Discapacidades intelectuales/del desarrollo |

After:

| | | | |
|---|---|---|---|
| Servicio | Descripción | Requisito | Exención de Casa y Comunidad - (Home & Community based – HCBS) |
| Visita de evaluación de enfermería Supervisión del bienestar | Evaluación completada por una enfermera para conocer cuál trabajador de servicios de los… | Autorización previa Autorización previa | • Personas débiles de edad avanzada • Personas débiles de edad avanzada • Discapacidades… |

**Error 2:** these words were removed everywhere on the page: Supervisión avanzada edad

**Error 3:** this word was written twice each time: regulares

### Dev 84: KS_LTC_Supplement-ES.pdf, page 11

**Kind:** Table cells, columns or rows moved

![dev page 84 with red boxes](synthetic_errors/2ba1efadc7e3.jpg)

**Error 1:** two cells were swapped

Before:

| | | | |
|---|---|---|---|
| Servicio | Descripción | Requisito | Exención de Casa y Comunidad (Home & Community-based – HCBS) |
| Centro de atención custodial/residencial | El miembro se muda de su casa a un centro de atención custodial/residencial. | No requiere autorización previa | • Todos los miembros con cuidados a largo plazo son elegibles |
| Centro de enfermería | El miembro se muda de su casa a un centro de enfermería. | Autorización previa | • Todos los miembros con cuidados a largo plazo son elegibles |

After:

| | | | |
|---|---|---|---|
| Servicio | Descripción | Requisito | Exención de Casa y Comunidad (Home & Community-based – HCBS) |
| Centro de enfermería | El miembro se muda de su casa a un centro de atención custodial/residencial. | No requiere autorización previa | • Todos los miembros con cuidados a largo plazo son elegibles |
| Centro de atención custodial/residencial | El miembro se muda de su casa a un centro de enfermería. | Autorización previa | • Todos los miembros con cuidados a largo plazo son elegibles |

**Error 2:** two cells were swapped

Before:

| | | | |
|---|---|---|---|
| Servicio | Descripción | Requisito | Exención de Casa y Comunidad (Home & Community-based – HCBS) |
| Centro de enfermería | El miembro se muda de su casa a un centro de atención custodial/residencial. | No requiere autorización previa | • Todos los miembros con cuidados a largo plazo son elegibles |
| Centro de atención custodial/residencial | El miembro se muda de su casa a un centro de enfermería. | Autorización previa | • Todos los miembros con cuidados a largo plazo son elegibles |

After:

| | | | |
|---|---|---|---|
| Servicio | Descripción | Requisito | Exención de Casa y Comunidad (Home & Community-based – HCBS) |
| Centro de atención custodial/residencial | El miembro se muda de su casa a un centro de atención custodial/residencial. | No requiere autorización previa | • Todos los miembros con cuidados a largo plazo son elegibles |
| Centro de enfermería | El miembro se muda de su casa a un centro de enfermería. | Autorización previa | • Todos los miembros con cuidados a largo plazo son elegibles |

**Error 3:** two rows were run together

Before:

| | | | |
|---|---|---|---|
| Servicio | Descripción | Requisito | Exención de Casa y Comunidad (Home & Community-based – HCBS) |
| Centro de enfermería | El miembro se muda de su casa a un centro de enfermería. | Autorización previa | • Todos los miembros con cuidados a largo plazo son elegibles |
| Sistema de respuesta a emergencias personales (PERS) | Botón para que el miembro pueda obtener ayuda en caso de una emergencia. Se usa cuando e… | Autorización previa | • Personas débiles de edad avanzada • Físicamente discapacitados • Lesión cerebral • Dis… |

After:

| | | | |
|---|---|---|---|
| Servicio | Descripción | Requisito | Exención de Casa y Comunidad (Home & Community-based – HCBS) |
| Centro de enfermería Sistema de respuesta a emergencias personales (PERS) | El miembro se muda de su casa a un centro de enfermería. Botón para que el miembro pueda… | Autorización previa Autorización previa | • Todos los miembros con cuidados a largo plazo son elegibles • Personas débiles de edad… |

### Dev 85: KS_LTC_Supplement.pdf, page 17

**Kind:** No stored text, picture only

![dev page 85 with red boxes](synthetic_errors/7d7992db1e2f.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Dev 86: UHC-Admin-Drug-Chart.pdf, page 15

**Kind:** No stored text, picture only

![dev page 86 with red boxes](synthetic_errors/181e93b2ab92.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Dev 87: KS_LTC_Supplement.pdf, page 13

**Kind:** Table cells, columns or rows moved

![dev page 87 with red boxes](synthetic_errors/1762b5a57ee1.jpg)

**Error 1:** one column was cut into two

Before:

| | | | |
|---|---|---|---|
| Service | Description | Requirement | Home and Community-Based (HCBS) Waiver |
| Personal Care Services – Provider or Self-Directed (continued) | Level Two activities may include: • Physical assistance with bathing, dressing, walking,… | Prior Authorization | • Frail Elderly |
| Medication Reminder/Medication Dispensing System | System provides the member with a scheduled reminder to when it’s time to take his/her m… | Prior Authorization | • Frail Elderly • Physically Disabled • Brain Injury |

After:

| | | | | |
|---|---|---|---|---|
|  | Service | Description | Requirement | Home and Community-Based (HCBS) Waiver |
| Personal Care Services | – Provider or Self-Directed (continued) | Level Two activities may include: • Physical assistance with bathing, dressing, walking,… | Prior Authorization | • Frail Elderly |
| Medication Reminder/Medication | Dispensing System | System provides the member with a scheduled reminder to when it’s time to take his/her m… | Prior Authorization | • Frail Elderly • Physically Disabled • Brain Injury |

**Error 2:** two rows were run together

Before:

| | | | | |
|---|---|---|---|---|
|  | Service | Description | Requirement | Home and Community-Based (HCBS) Waiver |
| Personal Care Services | – Provider or Self-Directed (continued) | Level Two activities may include: • Physical assistance with bathing, dressing, walking,… | Prior Authorization | • Frail Elderly |
| Medication Reminder/Medication | Dispensing System | System provides the member with a scheduled reminder to when it’s time to take his/her m… | Prior Authorization | • Frail Elderly • Physically Disabled • Brain Injury |

After:

| | | | | |
|---|---|---|---|---|
|  | Service | Description | Requirement | Home and Community-Based (HCBS) Waiver |
| Personal Care Services Medication Reminder/Medication | – Provider or Self-Directed (continued) Dispensing System | Level Two activities may include: • Physical assistance with bathing, dressing, walking,… | Prior Authorization Prior Authorization | • Frail Elderly • Frail Elderly • Physically Disabled • Brain Injury |

### Dev 88: KS_LTC_Supplement-ES.pdf, page 23

**Kind:** Table and words

![dev page 88 with red boxes](synthetic_errors/6b1de902e3d8.jpg)

**Error 1:** two rows were run together

Before:

| | | | |
|---|---|---|---|
| Servicio | Descripción | Requisito | Exención de Casa y Comunidad - (Home & Community based – HCBS) |
| Cuidados de relevo a corto plazo | Provee con cuidados temporales directos y supervisión de los miembros. El propósito prim… | Autorización previa | • Disturbios emocionales serios • Autismo |
| Apoyo y entrenamiento para los padres | Diseñado para el beneficio de los miembros que experimentan serios problemas emocionales… | Autorización previa | • Disturbios emocionales serios • Autismo |

After:

| | | | |
|---|---|---|---|
| Servicio | Descripción | Requisito | Exención de Casa y Comunidad - (Home & Community based – HCBS) |
| Cuidados de relevo a corto plazo Apoyo y entrenamiento para los padres | Provee con cuidados temporales directos y supervisión de los miembros. El propósito prim… | Autorización previa Autorización previa | • Disturbios emocionales serios • Autismo • Disturbios emocionales serios • Autismo |

**Error 2:** these words were removed everywhere on the page: - Descripción Plazo Servicio

**Error 3:** this word was written twice each time: los

## Test pages (158)

These pages are for your review only. Please keep what you notice here out of the harness, so that the test error rate stays fair.

### Test 1: HI-QUEST-Integration-Handbook-EN.pdf, page 129

**Kind:** Garbled letters

![test page 1 with red boxes](synthetic_errors/5735126a20b7.jpg)

**Error 1:** 94 different words were turned into unreadable signs

Before:

| |
|---|
| Questions? Visit myuhc.com/CommunityPlan, or call Member Services at 1-888-980-8728 (TTY… |

After:

| |
|---|
| ���������� ����� ������������������������ �� call ������ Services �� �������������� ����… |

### Test 2: HI-QUEST-Handbook-Addendum-Transportation-EN.pdf, page 65

**Kind:** Table cells, columns or rows moved

![test page 2 with red boxes](synthetic_errors/cd7505bbf415.jpg)

**Error 1:** two columns were run together

Before:

| | | |
|---|---|---|
| Covered benefits | Description | Limitations |
| Durable Medical Equipment and Supplies | Equipment and supplies for medical purpose May include, but are not limited to: oxygen t… | Prior authorization needed for any item over \$500. Prior authorization is needed for ent… |

After:

| | |
|---|---|
| Covered benefits Description | Limitations |
| Durable Medical Equipment and Supplies Equipment and supplies for medical purpose May in… | Prior authorization needed for any item over \$500. Prior authorization is needed for ent… |

### Test 3: HI-QUEST-Integration-Handbook-EN.pdf, page 80

**Kind:** Garbled letters

![test page 3 with red boxes](synthetic_errors/57729d669260.jpg)

**Error 1:** 30 different words were turned into unreadable signs

Before:

| |
|---|
| myuhc.com/CommunityPlan, or call Member Services at 1-888-980-8728 (TTY users 711). 80 B… |

After:

| |
|---|
| ������������������������ or call ������ Services at 1-888-980-8728 ���� ����� ����� 80 B… |

### Test 4: FL-OTC-Benefit-Catalog-ES.pdf, page 14

**Kind:** Table cells, columns or rows moved

![test page 4 with red boxes](synthetic_errors/ca38a366226a.jpg)

**Error 1:** the table was turned into loose lines of text

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| AYUDA AUDITIVA | \<\< |  |  |  |
| B75 | 102535 | BATERÍAS PARA APARATO AUDITIVO TAMAÑO 13 | 12 CT | \$13 |
| B76 | 102516 | BATERÍAS PARA APARATO AUDITIVO TAMAÑO 312 | 12 CT | \$13 |
| B77 | 102489 | BATERÍAS PARA APARATO AUDITIVO TAMAÑO 675 | 12 CT | \$13 |
| REMEDIOS PARA NIÑOS | \<\< |  |  |  |

After:

| |
|---|
| UPC SKU DESCRIPCIÓN TAMAÑO PRECIO |
| AYUDA AUDITIVA |
| B75 102535 BATERÍAS PARA APARATO AUDITIVO TAMAÑO 13 12 CT \$13 |
| B76 102516 BATERÍAS PARA APARATO AUDITIVO TAMAÑO 312 12 CT \$13 |
| B77 102489 BATERÍAS PARA APARATO AUDITIVO TAMAÑO 675 12 CT \$13 |
| REMEDIOS PARA NIÑOS |

### Test 5: LA_Handbook_EN.pdf, page 34

**Kind:** No stored text, picture only

![test page 5 with red boxes](synthetic_errors/a02c0d589df1.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Test 6: HI-QUEST-Integration-Handbook-EN.pdf, page 87

**Kind:** Table and words

![test page 6 with red boxes](synthetic_errors/51df47c928bc.jpg)

**Error 1:** one column was cut into two

Before:

| | | |
|---|---|---|
| Covered benefits | Description | Limitations |
| Transportation (air and ground) | Non-emergency transportation: Transportation to and from covered appointments if you qua… | Must meet definition of medical necessity. Refer to page 159 for additional information … |
| Vaccinations | Services include all necessary childhood immunizations. | Provided through the health plan. Vaccines for children under the age of 18 are availabl… |

After:

| | | | |
|---|---|---|---|
| Covered benefits | Description | Limitations |  |
| Transportation (air and ground) | Non-emergency transportation: Transportation to and from covered appointments if you qua… | Must meet definition of medical necessity. Refer to page 159 for additional information … | authorization needed (only for non-emergency transportation). Trips to the pharmacy and … |
| Vaccinations | Services include all necessary childhood immunizations. | Provided through the health plan. Vaccines for children under the age of 18 are availabl… | will cover or pay only for the vaccine administration fee for the vaccines that are avai… |

**Error 2:** these words were removed everywhere on the page: Coverage Insurance Must air ambulance. and definition is medical meet of other that

**Error 3:** this word was written twice each time: 1-888-980-8728

### Test 7: LA_Handbook_ES.pdf, page 38

**Kind:** No stored text, picture only

![test page 7 with red boxes](synthetic_errors/641c644cbb49.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Test 8: LA_Handbook_ES.pdf, page 44

**Kind:** Table cells, columns or rows moved

![test page 8 with red boxes](synthetic_errors/6c255bb13b8e.jpg)

**Error 1:** the table was turned into loose lines of text

Before:

| | | | |
|---|---|---|---|
| Beneficio | Servicios incluidos | Limitaciones | A quién contactar |
| Servicios médicos/profesionales | Los servicios médicos profesionales incluyen los de un médico, personal de enfermería, p… | Cubiertos para todos los miembros. | Contacte a su PCP. |
| Servicios de podiatría | Las visitas al consultorio están cubiertas. Hable con su PCP para obtener una lista de l… | Cubiertos para todos los miembros. | Contacte a su PCP. |
| Servicios de atención prenatal | Visitas al consultorio. Otra atención pre y posnatal, y el parto. Servicios de laborator… | Cubierto para todas las mujeres embarazadas que sean miembros. Contacte a HFS (Healthy F… | Healthy First Steps: 1-877-813-3417, TTY 711. Fax de Healthy First Steps: 1-877-353-6913. |
| Servicios clínicos de rehabilitación/habilitación | Consulte: Terapia ocupacional. Fisioterapia. Terapia del habla, lenguaje y audición. | Cubiertos para todos los miembros. | Contacte a su PCP. |

After:

| |
|---|
| Beneficio Servicios incluidos Limitaciones A quién contactar |
| Servicios médicos/profesionales Los servicios médicos profesionales incluyen los de un m… |
| Servicios de podiatría Las visitas al consultorio están cubiertas. Hable con su PCP para… |
| Servicios de atención prenatal Visitas al consultorio. Otra atención pre y posnatal, y e… |
| Servicios clínicos de rehabilitación/habilitación Consulte: Terapia ocupacional. Fisiote… |

### Test 9: KS-MemberHandbook.pdf, page 43

**Kind:** Table cells, columns or rows moved

![test page 9 with red boxes](synthetic_errors/009aad2414ea.jpg)

**Error 1:** one column was cut into two

Before:

| | | |
|---|---|---|
| Benefit | Services included | Limitations |
| Hearing Services | Includes diagnostic screening, preventive visits and hearing aids. Hearing aids, both an… | Covered Prior Authorization needed. 1 routine visit every 12 months. 1 hearing aid per e… |
| HIV Testing and Counseling | HIV testing and counseling is covered. | Covered |
| Home and Community-Based Services (HCBS) | Including the following waivers: PD, TA, FE, Autism, BI, SED and Money Follows the Perso… | All HCBS services must be included on the member’s Plan of Care/Prior Authorization. |
| Home Health Services | Services in the home include visits by Aides, Private Duty Nursing, Physical Therapy/Occ… | Covered Some Home Health Services require Prior Authorization and may be subject to limi… |

After:

| | | | |
|---|---|---|---|
| Benefit | Services included |  | Limitations |
| Hearing Services | Includes diagnostic screening, preventive visits and hearing aids. Hearing aids, both an… | Covered Prior Authorization needed. 1 routine visit every 12 months. 1 hearing aid | per ear every 4 years. Covered Covered but are limited to 6 per month for monaural and 1… |
| HIV Testing and Counseling | HIV testing and counseling is covered. |  | Covered |
| Home and Community-Based Services (HCBS) | Including the following waivers: PD, TA, FE, Autism, BI, SED and Money Follows the Perso… | All HCBS services must be | included on the member’s Plan of Care/Prior Authorization. |
| Home Health Services | Services in the home include visits by Aides, Private Duty Nursing, Physical Therapy/Occ… | Covered Some Home Health Services | require Prior Authorization and may be subject to limitations. |

### Test 10: LA-Integrated-Health-Services-Handbook-ES.pdf, page 37

**Kind:** Garbled letters

![test page 10 with red boxes](synthetic_errors/962a437fdb37.jpg)

**Error 1:** 22 different words were turned into unreadable signs

Before:

| |
|---|
| ¿Tiene preguntas? Visite myuhc.com/CommunityPlan, o llame a Servicios para Miembros al 1… |

After:

| |
|---|
| ¿����� ���������� Visite myuhc.com/CommunityPlan, o llame a ��������� para Miembros al 1… |

### Test 11: LA-Integrated-Health-Services-Handbook-EN.pdf, page 35

**Kind:** No stored text, picture only

![test page 11 with red boxes](synthetic_errors/447ce8be4af4.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Test 12: LA-Integrated-Health-Services-Handbook-EN.pdf, page 52

**Kind:** Garbled letters

![test page 12 with red boxes](synthetic_errors/b7a54fa8e236.jpg)

**Error 1:** 147 different words were turned into unreadable signs

Before:

| |
|---|
| Questions? Visit myuhc.com/CommunityPlan, or call Member Services at 1-866-675-1607, TTY… |

After:

| |
|---|
| ���������� ����� ������������������������ �� ���� ������ �������� �� ��������������� ���… |

### Test 13: ICER_2025_Launch-Price-and-Access-Final-Report_For-Publication.pdf, page 85

**Kind:** Table cells, columns or rows moved

![test page 13 with red boxes](synthetic_errors/8557d0265c1b.jpg)

**Error 1:** two rows were run together

Before:

| | | | | | |
|---|---|---|---|---|---|
| Predictor/Covariate | List Price Estimate | p-Value | Net Price Estimate | p-Value | VIF |
| Accelerated Approval | -0.002 | 0.99 | -0.005 | 0.99 | 1.31 |
| First Approved in US | -0.06 | 0.82 | -0.04 | 0.87 | 1.23 |

After:

| | | | | | |
|---|---|---|---|---|---|
| Predictor/Covariate | List Price Estimate | p-Value | Net Price Estimate | p-Value | VIF |
| Accelerated Approval First Approved in US | -0.002 -0.06 | 0.99 0.82 | -0.005 -0.04 | 0.99 0.87 | 1.31 1.23 |

**Error 2:** part of a column was moved by one row

Before:

| | | | | | |
|---|---|---|---|---|---|
| Predictor/Covariate | List Price Estimate | p-Value | Net Price Estimate | p-Value | VIF |
| Year | 0.23 | 0.12 | 0.29 | 0.054 | 1.02 |
| Oncology | 0.97 | 0.002 | 1.01 | 0.002 | 1.55 |
| Dermatology | -0.15 | 0.72 | -0.25 | 0.56 | 1.28 |
| Endocrine or Metabolic | 0.88 | 0.03 | 0.88 | 0.03 | 1.44 |
| Hematology | 0.76 | 0.10 | 0.73 | 0.13 | 1.55 |

After:

| | | | | | |
|---|---|---|---|---|---|
| Predictor/Covariate | List Price Estimate | p-Value | Net Price Estimate | p-Value | VIF |
| Year | 0.23 | 0.12 | 0.29 | 0.054 | 1.55 |
| Oncology | 0.97 | 0.002 | 1.01 | 0.002 | 1.28 |
| Dermatology | -0.15 | 0.72 | -0.25 | 0.56 | 1.44 |
| Endocrine or Metabolic | 0.88 | 0.03 | 0.88 | 0.03 | 1.55 |
| Hematology | 0.76 | 0.10 | 0.73 | 0.13 | 1.51 |

### Test 14: 2025-HI-EK-H2406-051-000-EN.pdf, page 10

**Kind:** Table cells, columns or rows moved

![test page 14 with red boxes](synthetic_errors/d908017ee624.jpg)

**Error 1:** two columns were run together

Before:

| | | |
|---|---|---|
| Medical premium, deductible and limits |  |  |
|  | In-network | Out-of-network |
| Monthly plan premium | \$0 You may need to continue to pay your Medicare Part B premium | \<\< |
| Annual medical deductible | Your medical deductible is \$0 or \$257 combined in and out-of-network for covered medical… | \<\< |
| Maximum out-of-pocket amount (does not include prescription drugs) | \$0 This is the most you will pay out-of-pocket each year for Medicare-covered services a… | \$0 or \$14,000 This is the most you will pay out-of-pocket each year for Medicare-covered… |
| Medicare cost-sharing | If you have full Medicaid benefits, you will pay \$0 for your Medicare-covered services a… | If you have full Medicaid benefits and your provider accepts Medicaid, you will pay \$0 f… |

After:

| | |
|---|---|
| Medical premium, deductible and limits |  |
|  | In-network Out-of-network |
| Monthly plan premium | \$0 You may need to continue to pay your Medicare Part B premium |
| Annual medical deductible | Your medical deductible is \$0 or \$257 combined in and out-of-network for covered medical… |
| Maximum out-of-pocket amount (does not include prescription drugs) | \$0 This is the most you will pay out-of-pocket each year for Medicare-covered services a… |
| Medicare cost-sharing | If you have full Medicaid benefits, you will pay \$0 for your Medicare-covered services a… |

4 changed cells could not be placed on the picture, so they have no box.

### Test 15: NY_EP_Subscriber_Contract_4_ES_2026.pdf, page 129

**Kind:** Garbled letters

![test page 15 with red boxes](synthetic_errors/bb564fc3f72a.jpg)

**Error 1:** 37 different words were turned into unreadable signs

Before:

| |
|---|
| Costo compartido Plan Essential 4 Recompensas por completar actividades saludables Prueb… |

After:

| |
|---|
| ����� ���������� Plan Essential � Recompensas ��� completar actividades saludables Prueb… |

### Test 16: FL-OTC-Benefit-Catalog-ES.pdf, page 22

**Kind:** Words missing or doubled

![test page 16 with red boxes](synthetic_errors/5dfc64929b17.jpg)

**Error 1:** these words were removed everywhere on the page: \$15 287461 5.3 6 ARTRITIS CT E90 EN GEL LA SALONPAS

**Error 2:** this word was written twice each time: OZ

### Test 17: LA-Integrated-Health-Services-Handbook-EN.pdf, page 31

**Kind:** Table cells, columns or rows moved

![test page 17 with red boxes](synthetic_errors/ee838deb38a5.jpg)

**Error 1:** two cells were swapped

Before:

| | | | |
|---|---|---|---|
| Benefit | Services included | Limitations | Who to contact |
| EPSDT Dental Services | Screening with exam, X-rays, cleaning, topical fluoride treatment and lessons in oral hy… | Covered, members under the age of 21. | For covered members, through your Medicaid dental provider: DentaQuest 1-800-685-0143, T… |
| EPSDT Personal Care Services | Services include help with activities of daily living such as grooming, eating, preparin… | Covered, Medicaid members under the age of 21, not receiving Individual Family Support s… | Contact your PCP. |

After:

| | | | |
|---|---|---|---|
| Benefit | Services included | Limitations | Who to contact |
| EPSDT Dental Services | Screening with exam, X-rays, cleaning, topical fluoride treatment and lessons in oral hy… | Covered, Medicaid members under the age of 21, not receiving Individual Family Support s… | For covered members, through your Medicaid dental provider: DentaQuest 1-800-685-0143, T… |
| EPSDT Personal Care Services | Services include help with activities of daily living such as grooming, eating, preparin… | Covered, members under the age of 21. | Contact your PCP. |

**Error 2:** one column was cut into two

Before:

| | | | |
|---|---|---|---|
| Benefit | Services included | Limitations | Who to contact |
| EPSDT Dental Services | Screening with exam, X-rays, cleaning, topical fluoride treatment and lessons in oral hy… | Covered, Medicaid members under the age of 21, not receiving Individual Family Support s… | For covered members, through your Medicaid dental provider: DentaQuest 1-800-685-0143, T… |
| EPSDT Personal Care Services | Services include help with activities of daily living such as grooming, eating, preparin… | Covered, members under the age of 21. | Contact your PCP. |

After:

| | | | | |
|---|---|---|---|---|
| Benefit |  | Services included | Limitations | Who to contact |
| EPSDT Dental | Services | Screening with exam, X-rays, cleaning, topical fluoride treatment and lessons in oral hy… | Covered, Medicaid members under the age of 21, not receiving Individual Family Support s… | For covered members, through your Medicaid dental provider: DentaQuest 1-800-685-0143, T… |
| EPSDT Personal Care | Services | Services include help with activities of daily living such as grooming, eating, preparin… | Covered, members under the age of 21. | Contact your PCP. |

### Test 18: LA_Handbook_ES.pdf, page 43

**Kind:** No stored text, picture only

![test page 18 with red boxes](synthetic_errors/b9d39b1a545e.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Test 19: HI-QUEST-Integration-Handbook-IL.pdf, page 154

**Kind:** Table cells, columns or rows moved

![test page 19 with red boxes](synthetic_errors/7d687839e94f.jpg)

**Error 1:** the table was turned into loose lines of text

Before:

| | | | |
|---|---|---|---|
| Pasilidad ti emerhensia | Siudad | Telepono | Address |
| Isla ti Hawai‘i |  |  |  |
| Hale Ho‘ola Hamakua | Honokaa | 808-932-4100 | 45-547 Plumeria Street Honokaa, HI 96727 |
| Hilo Medical Center | Hilo | 808-932-3000 | 1190 Waianuenue Avenue Hilo, HI 96720 |
| Ka‘u Hospital | Pahala | 808-932-4200 | 1 Kamani Street Pahala, HI 96777 |

After:

| |
|---|
| Pasilidad ti emerhensia Siudad Telepono Address |
| Isla ti Hawai‘i |
| Hale Ho‘ola Hamakua Honokaa 808-932-4100 45-547 Plumeria Street Honokaa, HI 96727 |
| Hilo Medical Center Hilo 808-932-3000 1190 Waianuenue Avenue Hilo, HI 96720 |
| Ka‘u Hospital Pahala 808-932-4200 1 Kamani Street Pahala, HI 96777 |

### Test 20: KS-MemberHandbook-SP.pdf, page 46

**Kind:** Table cells, columns or rows moved

![test page 20 with red boxes](synthetic_errors/a4ec85aae2a3.jpg)

**Error 1:** two columns were run together

Before:

| | | |
|---|---|---|
| Beneficio | Servicios incluidos | Limitaciones |
| Pruebas de detección de KAN Be Healthy | KAN Be Healthy (KBH) es un programa de Medicaid para niños, adolescentes y adultos jóven… |  |
| Servicios de atención a largo plazo y en centros de enfermería | Puede permanecer en su residencia de ancianos actual independientemente del plan KanCare… | Puede encontrar información adicional en el Suplemento de Atención a Largo Plazo/Servici… |

After:

| | |
|---|---|
| Beneficio Servicios incluidos | Limitaciones |
| Pruebas de detección de KAN Be Healthy KAN Be Healthy (KBH) es un programa de Medicaid p… |  |
| Servicios de atención a largo plazo y en centros de enfermería Puede permanecer en su re… | Puede encontrar información adicional en el Suplemento de Atención a Largo Plazo/Servici… |

### Test 21: HI-QUEST-Integration-Handbook-IL.pdf, page 151

**Kind:** Table and words

![test page 21 with red boxes](synthetic_errors/2f0da08f4aa1.jpg)

**Error 1:** two columns were run together

Before:

| | | |
|---|---|---|
| Insentibo | Nakumpleto nga aksion | Value |
| 1 | Panagpalista iti Babyscripts | \$30 |
| 2 | Panagbisita sakbay ti panaganak | \$30 |
| 3 | Panagbisita kalpasan ti panaganak | \$30 |

After:

| | |
|---|---|
| Insentibo Nakumpleto nga aksion | Value |
| 1 Panagpalista iti Babyscripts | \$30 |
| 2 Panagbisita sakbay ti panaganak | \$30 |
| 3 Panagbisita kalpasan ti panaganak | \$30 |

**Error 2:** the table was turned into loose lines of text

Before:

| | |
|---|---|
| Insentibo Nakumpleto nga aksion | Value |
| 1 Panagpalista iti Babyscripts | \$30 |
| 2 Panagbisita sakbay ti panaganak | \$30 |
| 3 Panagbisita kalpasan ti panaganak | \$30 |

After:

| |
|---|
| Insentibo Nakumpleto nga aksion Value |
| 1 Panagpalista iti Babyscripts \$30 |
| 2 Panagbisita sakbay ti panaganak \$30 |
| 3 Panagbisita kalpasan ti panaganak \$30 |

**Error 3:** these words were removed everywhere on the page: (kayatna Handbook, HealthTalk Lunes–Biernes, Member a dagiti instruksion iti ken kiddawem maikonektaka pamay-an sawen, website,

**Error 4:** this word was written twice each time: serbisio

### Test 22: HI-QUEST-Integration-Handbook-EN.pdf, page 147

**Kind:** Table and words

![test page 22 with red boxes](synthetic_errors/30478e67e144.jpg)

**Error 1:** two columns were run together

Before:

| | | | |
|---|---|---|---|
| Urgent Care center | City | Phone | Address |
| The Island of Maui (continued) | \<\< |  |  |
| Minit Medical Urgent Care | Lahaina | 808-667-6161 | 305 Keaw Street, Suite 507 Lahaina, HI 96761 |
| Urgent Care West Maui | Lahaina | 808-667-9721 | 2580 Kekaa Drive, Suite 111 Lahaina, HI 96761 |
| The Island of O‘ahu |  |  |  |
| Access Medical Clinics Urgent Care | Ewa Beach | 808-685-0330 | 91 1401 Fort Weaver Road Ewa Beach, HI 96706 |

After:

| | | |
|---|---|---|
| Urgent Care center City | Phone | Address |
| The Island of Maui (continued) |  |  |
| Minit Medical Urgent Care Lahaina | 808-667-6161 | 305 Keaw Street, Suite 507 Lahaina, HI 96761 |
| Urgent Care West Maui Lahaina | 808-667-9721 | 2580 Kekaa Drive, Suite 111 Lahaina, HI 96761 |
| The Island of O‘ahu |  |  |
| Access Medical Clinics Urgent Care Ewa Beach | 808-685-0330 | 91 1401 Fort Weaver Road Ewa Beach, HI 96706 |

**Error 2:** these words were removed everywhere on the page: 507 96761 Address HI Island Lahaina, Street, Suite The Urgent

**Error 3:** this word was written twice each time: Maui

### Test 23: KS-MemberHandbook.pdf, page 44

**Kind:** Garbled letters

![test page 23 with red boxes](synthetic_errors/97b6508b8466.jpg)

**Error 1:** 30 different words were turned into unreadable signs

Before:

| |
|---|
| myuhc.com/CommunityPlan, or call Member Services toll-free at 1-877-542-9238, TTY 711. B… |

After:

| |
|---|
| ������������������������ or ���� Member Services toll-free at 1-877-542-9238, TTY 711. B… |

### Test 24: TN-MemberHandbook-EN.pdf, page 3

**Kind:** Garbled letters

![test page 24 with red boxes](synthetic_errors/90f44d27e7cf.jpg)

**Error 1:** 72 different words were turned into unreadable signs

Before:

| |
|---|
| TENNCARE MEMBER HANDBOOK 2026 3 FREE Phone Numbers to call for help FREE Phone Numbers |

After:

| |
|---|
| �������� ������ �������� 2026 � ���� Phone ������� to ���� for ���� ���� Phone ������� |

### Test 25: ICER_2025_Launch-Price-and-Access-Final-Report_For-Publication.pdf, page 35

**Kind:** Table cells, columns or rows moved

![test page 25 with red boxes](synthetic_errors/1c4c85aa9a2a.jpg)

**Error 1:** part of a column was moved by one row

Before:

| | | | | |
|---|---|---|---|---|
| Drug | Estimated Drug Spending with the Actual Net Price\* | Expected Drug Spending with ICER HBPB† | Excess Drug Spending† | Share of Total Excess Spending‡ |
| Approved in 2022 (N=4) | \$463M | \$146M \~ \$223M | \$240M \~ \$317M | 19% \~ 21.3% |
| Carvykti | \$203M | \$100M \~ \$136M | \$67M \~ \$103M | 5.3% \~ 6.9% |
| Camzyos | \$96M | \$18M \~ \$22M | \$74M \~ \$78M | 5.2% \~ 5.8% |
| Relyvrio§ | \$75M | \$5M \~ \$18M | \$58M \~ \$70M | 4.6% \~ 4.7% |
| Briumvi | \$89M | \$22M \~ \$47M | \$42M \~ \$67M | 3.3% \~ 4.5% |

After:

| | | | | |
|---|---|---|---|---|
| Drug | Estimated Drug Spending with the Actual Net Price\* | Expected Drug Spending with ICER HBPB† | Excess Drug Spending† | Share of Total Excess Spending‡ |
| Carvykti | \$463M | \$146M \~ \$223M | \$240M \~ \$317M | 19% \~ 21.3% |
| Camzyos | \$203M | \$100M \~ \$136M | \$67M \~ \$103M | 5.3% \~ 6.9% |
| Relyvrio§ | \$96M | \$18M \~ \$22M | \$74M \~ \$78M | 5.2% \~ 5.8% |
| Briumvi | \$75M | \$5M \~ \$18M | \$58M \~ \$70M | 4.6% \~ 4.7% |
| Approved in 2023 (N=6) | \$89M | \$22M \~ \$47M | \$42M \~ \$67M | 3.3% \~ 4.5% |

**Error 2:** two columns were run together

Before:

| | | | | |
|---|---|---|---|---|
| Drug | Estimated Drug Spending with the Actual Net Price\* | Expected Drug Spending with ICER HBPB† | Excess Drug Spending† | Share of Total Excess Spending‡ |
| All drugs (N=16) | \$1,924M | \$431M \~ \$661M | \$1,264M \~ \$1,493M | 100% |
| Carvykti | \$463M | \$146M \~ \$223M | \$240M \~ \$317M | 19% \~ 21.3% |
| Camzyos | \$203M | \$100M \~ \$136M | \$67M \~ \$103M | 5.3% \~ 6.9% |
| Relyvrio§ | \$96M | \$18M \~ \$22M | \$74M \~ \$78M | 5.2% \~ 5.8% |
| Briumvi | \$75M | \$5M \~ \$18M | \$58M \~ \$70M | 4.6% \~ 4.7% |

After:

| | | | |
|---|---|---|---|
| Drug | Estimated Drug Spending with the Actual Net Price\* Expected Drug Spending with ICER HBPB† | Excess Drug Spending† | Share of Total Excess Spending‡ |
| All drugs (N=16) | \$1,924M \$431M \~ \$661M | \$1,264M \~ \$1,493M | 100% |
| Carvykti | \$463M \$146M \~ \$223M | \$240M \~ \$317M | 19% \~ 21.3% |
| Camzyos | \$203M \$100M \~ \$136M | \$67M \~ \$103M | 5.3% \~ 6.9% |
| Relyvrio§ | \$96M \$18M \~ \$22M | \$74M \~ \$78M | 5.2% \~ 5.8% |
| Briumvi | \$75M \$5M \~ \$18M | \$58M \~ \$70M | 4.6% \~ 4.7% |

### Test 26: TN-MemberHandbook-EN.pdf, page 227

**Kind:** Words missing or doubled

![test page 26 with red boxes](synthetic_errors/15e7540f5ca8.jpg)

**Error 1:** these words were removed everywhere on the page: No a more once strengths than will year you ✓

**Error 2:** this word was written twice each time: want

### Test 27: NY-2026-EP-4-SBC.pdf, page 2

**Kind:** Garbled letters

![test page 27 with red boxes](synthetic_errors/abc4d1329778.jpg)

**Error 1:** 97 different words were turned into unreadable signs

Before:

| |
|---|
| For more information about limitations and exceptions, see the plan or policy document a… |

After:

| |
|---|
| ��� more information ����� ����������� ��� ����������� see the plan �� ������ �������� a… |

### Test 28: NJ-MemberHandbook-SP.pdf, page 24

**Kind:** Garbled letters

![test page 28 with red boxes](synthetic_errors/3c7227b1afef.jpg)

**Error 1:** 49 different words were turned into unreadable signs

Before:

| |
|---|
| Visite myuhc.com/CommunityPlan, o llame a Servicios para Miembros al 1-800-941-4647, TTY… |

After:

| |
|---|
| ������ ������������������������ o ����� a ��������� para �������� al 1-800-941-4647, TTY… |

### Test 29: FL-OTC-Benefit-Catalog-ES.pdf, page 30

**Kind:** Table cells, columns or rows moved

![test page 29 with red boxes](synthetic_errors/f1e87d465a14.jpg)

**Error 1:** two cells were swapped

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| O19 | 213330 | TABLETAS EFERVESCENTES LIMPIADORAS DE DENTADURAS | 40 CT | \$3 |
| O20 | 122340 | LIMPIADOR DE DENTADURAS TABLETAS EFERVESCENTES MENTA | 84 CT | \$7 |

After:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| O19 | 213330 | TABLETAS EFERVESCENTES LIMPIADORAS DE DENTADURAS | 84 CT | \$3 |
| O20 | 122340 | LIMPIADOR DE DENTADURAS TABLETAS EFERVESCENTES MENTA | 40 CT | \$7 |

**Error 2:** one column was cut into two

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| N3 | 398338 | PASTILLAS DE NICOTINA 4MG SIN AZUCAR SABOR CITRICO | 20 CT | \$12 |
| N4 | 971444 | PASTILLAS DE NICOTINA 4MG SIN AZÚCAR SABOR MENTA | 20 CT | \$12 |
| CHICLE DE NICOTINA | \<\< |  |  |  |
| N9 | 968554 | CHICLE DE NICOTINA 2MG SIN AZÚCAR SABOR SURTIDO DE FRUTA | 20 CT | \$12 |
| N10 | 720014 | CHICLE DE NICOTINA 2MG SIN AZÚCAR SABOR ORIGINAL | 20 CT | \$12 |

After:

| | | | | | |
|---|---|---|---|---|---|
|  | UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
|  | N3 | 398338 | PASTILLAS DE NICOTINA 4MG SIN AZUCAR SABOR CITRICO | 20 CT | \$12 |
|  | N4 | 971444 | PASTILLAS DE NICOTINA 4MG SIN AZÚCAR SABOR MENTA | 20 CT | \$12 |
| CHICLE | DE NICOTINA | \<\< |  |  |  |
|  | N9 | 968554 | CHICLE DE NICOTINA 2MG SIN AZÚCAR SABOR SURTIDO DE FRUTA | 20 CT | \$12 |
|  | N10 | 720014 | CHICLE DE NICOTINA 2MG SIN AZÚCAR SABOR ORIGINAL | 20 CT | \$12 |

**Error 3:** one column was cut into two

Before:

| | | | | | |
|---|---|---|---|---|---|
|  | UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
|  | N3 | 398338 | PASTILLAS DE NICOTINA 4MG SIN AZUCAR SABOR CITRICO | 20 CT | \$12 |
|  | N4 | 971444 | PASTILLAS DE NICOTINA 4MG SIN AZÚCAR SABOR MENTA | 20 CT | \$12 |
| CHICLE | DE NICOTINA | \<\< |  |  |  |
|  | N9 | 968554 | CHICLE DE NICOTINA 2MG SIN AZÚCAR SABOR SURTIDO DE FRUTA | 20 CT | \$12 |
|  | N10 | 720014 | CHICLE DE NICOTINA 2MG SIN AZÚCAR SABOR ORIGINAL | 20 CT | \$12 |

After:

| | | | | | | |
|---|---|---|---|---|---|---|
|  | UPC | SKU | DESCRIPCIÓN | TAMAÑO |  | PRECIO |
|  | N3 | 398338 | PASTILLAS DE NICOTINA 4MG SIN AZUCAR SABOR CITRICO | 20 | CT | \$12 |
|  | N4 | 971444 | PASTILLAS DE NICOTINA 4MG SIN AZÚCAR SABOR MENTA | 20 | CT | \$12 |
| CHICLE | DE NICOTINA | \<\< |  |  |  |  |
|  | N9 | 968554 | CHICLE DE NICOTINA 2MG SIN AZÚCAR SABOR SURTIDO DE FRUTA | 20 | CT | \$12 |
|  | N10 | 720014 | CHICLE DE NICOTINA 2MG SIN AZÚCAR SABOR ORIGINAL | 20 | CT | \$12 |

### Test 30: FL-OTC-Benefit-Catalog.pdf, page 25

**Kind:** Table cells, columns or rows moved

![test page 30 with red boxes](synthetic_errors/56b6b6fce7e8.jpg)

**Error 1:** two cells were swapped

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPTION | SIZE | PRICE |
| F187 | 996568 | SILICONE SCAR TREATMENT SHEETS 1.5”X3” | 8 CT | \$20 |
| F188 | 489905 | SURGICAL FACE MASKS | 25 CT | \$14 |

After:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPTION | SIZE | PRICE |
| F187 | 996568 | SILICONE SCAR TREATMENT SHEETS 1.5”X3” | 8 CT | \$14 |
| F188 | 489905 | SURGICAL FACE MASKS | 25 CT | \$20 |

**Error 2:** the table was turned into loose lines of text

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPTION | SIZE | PRICE |
| F149 | 482649 | EPSOM SALT | 22 OZ | \$6 |
| F150 | 963880 | EXEDERM FLARE CONTROL CREAM | 2 OZ | \$15 |
| F151 | 832864 | FREEZE WART REMOVER | 12 CT | \$17 |
| F152 | 373019 | HYDROCORTISONE 1% CREAM | 1 OZ | \$6 |
| F153 | 690242 | HYDROCORTISONE 1% INTENSIVE HEALING CREAM | 1 OZ | \$5 |

After:

| |
|---|
| UPC SKU DESCRIPTION SIZE PRICE |
| F149 482649 EPSOM SALT 22 OZ \$6 |
| F150 963880 EXEDERM FLARE CONTROL CREAM 2 OZ \$15 |
| F151 832864 FREEZE WART REMOVER 12 CT \$17 |
| F152 373019 HYDROCORTISONE 1% CREAM 1 OZ \$6 |
| F153 690242 HYDROCORTISONE 1% INTENSIVE HEALING CREAM 1 OZ \$5 |

### Test 31: KS-MemberHandbook.pdf, page 41

**Kind:** No stored text, picture only

![test page 31 with red boxes](synthetic_errors/15e76ac6ed7d.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Test 32: HI-QUEST-Handbook-Addendum-Transportation-EN.pdf, page 115

**Kind:** Table and words

![test page 32 with red boxes](synthetic_errors/387c7a66a177.jpg)

**Error 1:** two rows were run together

Before:

| | |
|---|---|
| Preventive health care for women\* |  |
| Services | Ages: All women of childbearing age |
| Gynecology/family planning |  |

After:

| | |
|---|---|
| Preventive health care for women\* |  |
| Services Gynecology/family planning | Ages: All women of childbearing age |

**Error 2:** these words were removed everywhere on the page: Behavioral Gynecology/family Screening age childbearing health history of planning

**Error 3:** this word was written twice each time: think

### Test 33: FL-OTC-Benefit-Catalog-ES.pdf, page 20

**Kind:** Table cells, columns or rows moved

![test page 33 with red boxes](synthetic_errors/8281e0cf0898.jpg)

**Error 1:** two rows were run together

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| D160 | 919055 | PROBIOTICO DIARIO 4 CEPAS 24 BILLONES CPU | 30 CT | \$21 |
| D161 | 883948 | PROBIOTICO DIARIO 9 CEPAS EN CAPSULAS | 15 CT | \$15 |

After:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| D160 D161 | 919055 883948 | PROBIOTICO DIARIO 4 CEPAS 24 BILLONES CPU PROBIOTICO DIARIO 9 CEPAS EN CAPSULAS | 30 CT 15 CT | \$21 \$15 |

**Error 2:** two rows were run together

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| E19 | 524694 | MEDIAS ANTIEMBOLIA HASTA LA RODILLA M | 1 CT | \$40 |
| E20 | 259258 | SOPORTE DE ESPALDA CON ESTABILIZADOR S/M | 1 CT | \$45 |

After:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| E19 E20 | 524694 259258 | MEDIAS ANTIEMBOLIA HASTA LA RODILLA M SOPORTE DE ESPALDA CON ESTABILIZADOR S/M | 1 CT 1 CT | \$40 \$45 |

### Test 34: MS-CAN-Member-Handbook.pdf, page 39

**Kind:** Garbled letters

![test page 34 with red boxes](synthetic_errors/a84df11b1bb7.jpg)

**Error 1:** 20 different words were turned into unreadable signs

Before:

| |
|---|
| Visit myuhc.com/CommunityPlan, or call Member Services at 1-877-743-8731, TTY 711. 39 Be… |

After:

| |
|---|
| ����� myuhc.com/CommunityPlan, or call ������ Services �� 1-877-743-8731, ��� 711. 39 Be… |

### Test 35: ICER_2025_Launch-Price-and-Access-Final-Report_For-Publication.pdf, page 87

**Kind:** Table and words

![test page 35 with red boxes](synthetic_errors/4f80a6487913.jpg)

**Error 1:** the table was turned into loose lines of text

Before:

| | | | | | |
|---|---|---|---|---|---|
| Predictor/Covariate | List Price Estimate | p-Value | Net Price Estimate | p-Value | VIF† |
| Year \* Drug Type: Biologic vs. Non-Biologic | -0.04 | 0.96 | 0.10 | 0.89 | 152.07 |
| Year \* Drug Type: Biologic vs. Small Molecule | -0.21 | 0.57 | -0.11 | 0.78 | ^^ |
| Year \* Gene or Cell Therapy | -0.18 | 0.74 | -0.12 | 0.83 | 11.01 |
| Year \* First-in-Class | -0.18 | 0.60 | -0.17 | 0.63 | 13.04 |
| Year \* Orphan Product | 0.35 | 0.34 | 0.22 | 0.56 | 14.65 |

After:

| |
|---|
| Predictor/Covariate List Price Estimate p-Value Net Price Estimate p-Value VIF† |
| Year \* Drug Type: Biologic vs. Non-Biologic -0.04 0.96 0.10 0.89 152.07 |
| Year \* Drug Type: Biologic vs. Small Molecule -0.21 0.57 -0.11 0.78 |
| Year \* Gene or Cell Therapy -0.18 0.74 -0.12 0.83 11.01 |
| Year \* First-in-Class -0.18 0.60 -0.17 0.63 13.04 |
| Year \* Orphan Product 0.35 0.34 0.22 0.56 14.65 |

**Error 2:** these words were removed everywhere on the page: \* -0.18 0.83 11.01 A15 First-in-Class Launch Page Year

**Error 3:** this word was written twice each time: the

### Test 36: 2025-HI-EK-H2406-051-000-ES.pdf, page 22

**Kind:** Table cells, columns or rows moved

![test page 36 with red boxes](synthetic_errors/4486166c41b6.jpg)

**Error 1:** the table was turned into loose lines of text

Before:

| | | |
|---|---|---|
| Beneficios | Medicaid | UHC Dual Complete HI-S001 (PPO D-SNP) |
| Transporte (de Rutina) | Con cobertura | Con cobertura |
| Beneficios de Medicamentos con Receta | Con cobertura | Con cobertura |
| Cuidado Quiropráctico | Sin Cobertura | Con cobertura |
| Suministros y Servicios para la Diabetes | Con cobertura | Con cobertura |
| Equipo Médico Duradero | Con cobertura | Con cobertura |

After:

| |
|---|
| Beneficios Medicaid UHC Dual Complete HI-S001 (PPO D-SNP) |
| Transporte (de Rutina) Con cobertura Con cobertura |
| Beneficios de Medicamentos con Receta Con cobertura Con cobertura |
| Cuidado Quiropráctico Sin Cobertura Con cobertura |
| Suministros y Servicios para la Diabetes Con cobertura Con cobertura |
| Equipo Médico Duradero Con cobertura Con cobertura |

### Test 37: HI-QUEST-Handbook-Addendum-Transportation-EN.pdf, page 76

**Kind:** Table cells, columns or rows moved

![test page 37 with red boxes](synthetic_errors/ad14a126415f.jpg)

**Error 1:** two cells were swapped

Before:

| | | |
|---|---|---|
| Covered benefits | Description | Limitations |
| Immunizations | Includes but not limited to influenza, pneumococcal, diphtheria, COVID-19, and tetanus. … |  |
| LTSS Services: Skilled Nursing Facility (SNF)/ Intermediate Care Facility | Care by licensed nursing professionals in a nursing facility to members who need 24-hour… | Prior authorization needed. Facility must notify the Plan. |

After:

| | | |
|---|---|---|
| Covered benefits | Description | Limitations |
| Immunizations | Care by licensed nursing professionals in a nursing facility to members who need 24-hour… |  |
| LTSS Services: Skilled Nursing Facility (SNF)/ Intermediate Care Facility | Includes but not limited to influenza, pneumococcal, diphtheria, COVID-19, and tetanus. … | Prior authorization needed. Facility must notify the Plan. |

### Test 38: 2025-HI-EK-H2406-051-000-EN.pdf, page 19

**Kind:** Table cells, columns or rows moved

![test page 38 with red boxes](synthetic_errors/9ac3e07c009b.jpg)

**Error 1:** two rows were run together

Before:

| | | |
|---|---|---|
| Benefits | Medicaid | UHC Dual Complete HI-S001 (PPO D-SNP) |
| Renal Dialysis | Covered | Covered |
| Prosthetic Devices | Covered | Covered |

After:

| | | |
|---|---|---|
| Benefits | Medicaid | UHC Dual Complete HI-S001 (PPO D-SNP) |
| Renal Dialysis Prosthetic Devices | Covered Covered | Covered Covered |

**Error 2:** two cells were swapped

Before:

| | | |
|---|---|---|
| Benefits | Medicaid | UHC Dual Complete HI-S001 (PPO D-SNP) |
| Outpatient Hospital Services | Covered | Covered |
| Renal Dialysis Prosthetic Devices | Covered Covered | Covered Covered |

After:

| | | |
|---|---|---|
| Benefits | Medicaid | UHC Dual Complete HI-S001 (PPO D-SNP) |
| Outpatient Hospital Services | Covered | Covered Covered |
| Renal Dialysis Prosthetic Devices | Covered Covered | Covered |

### Test 39: HI-QUEST-Integration-Handbook-EN.pdf, page 72

**Kind:** Table cells, columns or rows moved

![test page 39 with red boxes](synthetic_errors/fa3ffa22e7f5.jpg)

**Error 1:** two rows were run together

Before:

| | | |
|---|---|---|
| Covered benefits | Description | Limitations |
| Hearing Services (continued) |  | Hearing aid devices can be obtained from any of our participating providers. Call Member… |
| Home Health | Includes medical equipment and supplies, therapy or rehabilitative services such as phys… | Prior authorization needed. |

After:

| | | |
|---|---|---|
| Covered benefits | Description | Limitations |
| Hearing Services (continued) Home Health | Includes medical equipment and supplies, therapy or rehabilitative services such as phys… | Hearing aid devices can be obtained from any of our participating providers. Call Member… |

### Test 40: TN-MemberHandbook-EN.pdf, page 224

**Kind:** Garbled letters

![test page 40 with red boxes](synthetic_errors/461db0231cdf.jpg)

**Error 1:** 33 different words were turned into unreadable signs

Before:

| |
|---|
| MEMBER HANDBOOK 2026 224 CHOICES Community-Based Residential Alternatives Choices commun… |

After:

| |
|---|
| ������ �������� 2026 224 CHOICES ��������������� ����������� ������������ ������� ������… |

### Test 41: HI-QUEST-Integration-Handbook-EN.pdf, page 57

**Kind:** Table cells, columns or rows moved

![test page 41 with red boxes](synthetic_errors/36248e870ea7.jpg)

**Error 1:** two columns were run together

Before:

| | | |
|---|---|---|
| Covered benefits | Description | Limitations |
| Acute Waitlisted Intermediate Care Facility (ICF) or Skilled Nursing Facility (SNF) | ICF or SNF level of care services provided in an acute care hospital in an acute care ho… | Prior authorization needed. Notification and Concurrent Review required. Facility must n… |

After:

| | |
|---|---|
| Covered benefits | Description Limitations |
| Acute Waitlisted Intermediate Care Facility (ICF) or Skilled Nursing Facility (SNF) | ICF or SNF level of care services provided in an acute care hospital in an acute care ho… |

**Error 2:** one column was cut into two

Before:

| | |
|---|---|
| Covered benefits | Description Limitations |
| Acute Waitlisted Intermediate Care Facility (ICF) or Skilled Nursing Facility (SNF) | ICF or SNF level of care services provided in an acute care hospital in an acute care ho… |

After:

| | | |
|---|---|---|
| Covered | benefits | Description Limitations |
| Acute Waitlisted Intermediate Care Facility (ICF) | or Skilled Nursing Facility (SNF) | ICF or SNF level of care services provided in an acute care hospital in an acute care ho… |

### Test 42: LA_Handbook_EN.pdf, page 45

**Kind:** Words missing or doubled

![test page 42 with red boxes](synthetic_errors/83c41bc2c6c9.jpg)

**Error 1:** these words were removed everywhere on the page: Limitations Occupational Physical See: Services Speech Therapy. included only). settings

**Error 2:** this word was written twice each time: system.

### Test 43: LA-Medicaid-Mental-Health-Substance-Handbook-EN.pdf, page 31

**Kind:** Words missing or doubled

![test page 43 with red boxes](synthetic_errors/24498c7ec4c9.jpg)

**Error 1:** these words were removed everywhere on the page: Crisis Intervention Yes a are crisis. health in mental personal plan. the treatment you

### Test 44: KS-MemberHandbook-SP.pdf, page 44

**Kind:** Garbled letters

![test page 44 with red boxes](synthetic_errors/d0294adb26aa.jpg)

**Error 1:** 158 different words were turned into unreadable signs

Before:

| |
|---|
| 44 ¿Tiene preguntas? Visite myuhc.com/CommunityPlan o llame al número gratuito de Servic… |

After:

| |
|---|
| �� ¿����� ���������� ������ ����������������������� � ����� �� �ú���� �������� �� ������… |

### Test 45: HI-QUEST-Integration-Handbook-EN.pdf, page 115

**Kind:** Table cells, columns or rows moved

![test page 45 with red boxes](synthetic_errors/6d2670d95818.jpg)

**Error 1:** two rows were run together

Before:

| | |
|---|---|
| Preventive health care for women\* |  |
| Gynecology/family planning |  |
| Pap smear Pelvic exam Clinical breast exam Chlamydia screen Rubella screen Screening and… | Pap smear recommended starting at age 21. See your PCP or midwife when you become sexual… |

After:

| | |
|---|---|
| Preventive health care for women\* |  |
| Gynecology/family planning Pap smear Pelvic exam Clinical breast exam Chlamydia screen R… | Pap smear recommended starting at age 21. See your PCP or midwife when you become sexual… |

### Test 46: LA-Integrated-Health-Services-Handbook-EN.pdf, page 17

**Kind:** Table cells, columns or rows moved

![test page 46 with red boxes](synthetic_errors/a9d7166341ff.jpg)

**Error 1:** part of a column was moved by one row

Before:

| | |
|---|---|
| How long it should take to see your PCP: |  |
| Urgent (but not an emergency) | Within 1 day or 24 hours |
| Routine | Within 1 week or 7 days |
| Preventive, Well-Child and Regular | Within 1 month |

After:

| | |
|---|---|
| How long it should take to see your PCP: |  |
| Urgent (but not an emergency) | Within 1 week or 7 days |
| Routine | Within 1 month |
| Preventive, Well-Child and Regular | Within 1 day or 24 hours |

### Test 47: 1P890-Options-PPO-20-Passive-Contrib-FS20-100-17969.pdf, page 13

**Kind:** Garbled letters

![test page 47 with red boxes](synthetic_errors/36dd8beef52b.jpg)

**Error 1:** 44 different words were turned into unreadable signs

Before:

| |
|---|
| OF FIXED ORTHODONTIC APPLIANCES FOR REASONS OTHER THAN COMPLETION OF TREATMENT UP TO PLA… |

After:

| |
|---|
| �� FIXED ORTHODONTIC ���������� FOR REASONS OTHER THAN ���������� �� ��������� UP TO PLA… |

### Test 48: NY_EP_Subscriber_Contract_2_Native_Am_EN_2026.pdf, page 131

**Kind:** Table cells, columns or rows moved

![test page 48 with red boxes](synthetic_errors/06c66203351b.jpg)

**Error 1:** two rows were run together

Before:

| | |
|---|---|
| Cost-Sharing | Essential Plan 2 for our Native American Communities |
| Colorectal cancer screening (ages 45–75) | \$25/calendar year |
| Diabetes eye exam | \$25/calendar year Retinal of dilated eye exam |

After:

| | |
|---|---|
| Cost-Sharing | Essential Plan 2 for our Native American Communities |
| Colorectal cancer screening (ages 45–75) Diabetes eye exam | \$25/calendar year \$25/calendar year Retinal of dilated eye exam |

**Error 2:** two cells were swapped

Before:

| | |
|---|---|
| Cost-Sharing | Essential Plan 2 for our Native American Communities |
| Diabetes HbA1C control | \$20/calendar year A1c level below 9 |
| Controlling high blood pressure | \$20/calendar year Blood pressure below 140/90 in doctor's office |

After:

| | |
|---|---|
| Cost-Sharing | Essential Plan 2 for our Native American Communities |
| Controlling high blood pressure | \$20/calendar year A1c level below 9 |
| Diabetes HbA1C control | \$20/calendar year Blood pressure below 140/90 in doctor's office |

### Test 49: 2025-HI-EK-H2406-051-000-ES.pdf, page 10

**Kind:** No stored text, picture only

![test page 49 with red boxes](synthetic_errors/656f65b46c45.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Test 50: FL-OTC-Benefit-Catalog-ES.pdf, page 21

**Kind:** Table cells, columns or rows moved

![test page 50 with red boxes](synthetic_errors/789df5f09f46.jpg)

**Error 1:** two columns were run together

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| E22 | 449079 | GUANTES DE COMPRESIÓN COPPER FIT ICE L/XL | 1 CT | \$26 |
| E23 | 449080 | GUANTES DE COMPRESIÓN COPPER FIT ICE S/M | 1 CT | \$26 |
| E24 | 259257 | SOPORTE ESTABILIZADOR DE ESPALDA | 1 CT | \$45 |
| E25 | 482566 | SOPORTE PARA CODOS L | 1 CT | \$25 |
| E26 | 144056 | GUANTE DE COMPRESIÓN MANO/MUÑECA L/XL | 1 CT | \$18 |

After:

| | | | |
|---|---|---|---|
| UPC | SKU DESCRIPCIÓN | TAMAÑO | PRECIO |
| E22 | 449079 GUANTES DE COMPRESIÓN COPPER FIT ICE L/XL | 1 CT | \$26 |
| E23 | 449080 GUANTES DE COMPRESIÓN COPPER FIT ICE S/M | 1 CT | \$26 |
| E24 | 259257 SOPORTE ESTABILIZADOR DE ESPALDA | 1 CT | \$45 |
| E25 | 482566 SOPORTE PARA CODOS L | 1 CT | \$25 |
| E26 | 144056 GUANTE DE COMPRESIÓN MANO/MUÑECA L/XL | 1 CT | \$18 |

### Test 51: LA_Handbook_EN.pdf, page 49

**Kind:** Table cells, columns or rows moved

![test page 51 with red boxes](synthetic_errors/3a94e8a9443c.jpg)

**Error 1:** one column was cut into two

Before:

| | |
|---|---|
|  | Technology |
| Benefit | Services included |
| Cellphones | No mobile phone? Get one at no cost from the federal Lifeline program. Call 1-866-675-16… |
| Social Media on Facebook, Twitter: @UHCPregnantCare (In Spanish: @UHCEmbarazada) | Delivers health and wellness information relating to pregnancy, childbirth and general h… |
| Mobile Apps | UnitedHealthcare® app UnitedHealthcare Community Plan has a new member app. It’s called … |
| Online Resources | Live and Work Well www.liveandworkwell.com Online site includes help for members to find… |

After:

| | | |
|---|---|---|
|  |  | Technology |
|  | Benefit | Services included |
|  | Cellphones | No mobile phone? Get one at no cost from the federal Lifeline program. Call 1-866-675-16… |
| Social Media on Facebook, | Twitter: @UHCPregnantCare (In Spanish: @UHCEmbarazada) | Delivers health and wellness information relating to pregnancy, childbirth and general h… |
| Mobile | Apps | UnitedHealthcare® app UnitedHealthcare Community Plan has a new member app. It’s called … |
| Online | Resources | Live and Work Well www.liveandworkwell.com Online site includes help for members to find… |

**Error 2:** part of a column was moved by one row

Before:

| | | |
|---|---|---|
|  |  | Technology |
| Mobile | Apps | UnitedHealthcare® app UnitedHealthcare Community Plan has a new member app. It’s called … |
| Online | Resources | Live and Work Well www.liveandworkwell.com Online site includes help for members to find… |

After:

| | | |
|---|---|---|
|  |  | Technology |
| Mobile | Apps | Live and Work Well www.liveandworkwell.com Online site includes help for members to find… |
| Online | Resources | UnitedHealthcare® app UnitedHealthcare Community Plan has a new member app. It’s called … |

**Error 3:** two rows were run together

Before:

| | | |
|---|---|---|
|  |  | Technology |
| Social Media on Facebook, | Twitter: @UHCPregnantCare (In Spanish: @UHCEmbarazada) | Delivers health and wellness information relating to pregnancy, childbirth and general h… |
| Mobile | Apps | Live and Work Well www.liveandworkwell.com Online site includes help for members to find… |

After:

| | | |
|---|---|---|
|  |  | Technology |
| Social Media on Facebook, Mobile | Twitter: @UHCPregnantCare (In Spanish: @UHCEmbarazada) Apps | Delivers health and wellness information relating to pregnancy, childbirth and general h… |

### Test 52: KS-MemberHandbook.pdf, page 47

**Kind:** Table cells, columns or rows moved

![test page 52 with red boxes](synthetic_errors/2b69ed633cb2.jpg)

**Error 1:** one column was cut into two

Before:

| | | |
|---|---|---|
| Benefit | Services included | Limitations |
| Non-Emergency Transportation | Transportation to and from covered appointments if you qualify and have no other way to … | Covered Prior Authorization required for more than 250 miles one way and/or if requestin… |
| Nutritional Counseling | Nutritional Counseling. | Covered Children age 0 to 20. |
| Outpatient and Physician Visits | Services at a hospital or care center when you stay less than a day. Routine and prevent… | Covered |
| Outpatient Surgery | Services include, but are not limited to: Medically necessary surgeries are covered when… | Covered Some surgeries require Prior Authorization. Please work with your PCP. |

After:

| | | | |
|---|---|---|---|
| Benefit |  | Services included | Limitations |
| Non-Emergency | Transportation | Transportation to and from covered appointments if you qualify and have no other way to … | Covered Prior Authorization required for more than 250 miles one way and/or if requestin… |
| Nutritional | Counseling | Nutritional Counseling. | Covered Children age 0 to 20. |
| Outpatient and Physician | Visits | Services at a hospital or care center when you stay less than a day. Routine and prevent… | Covered |
| Outpatient | Surgery | Services include, but are not limited to: Medically necessary surgeries are covered when… | Covered Some surgeries require Prior Authorization. Please work with your PCP. |

**Error 2:** two columns were run together

Before:

| | | | |
|---|---|---|---|
| Benefit |  | Services included | Limitations |
| Non-Emergency | Transportation | Transportation to and from covered appointments if you qualify and have no other way to … | Covered Prior Authorization required for more than 250 miles one way and/or if requestin… |
| Nutritional | Counseling | Nutritional Counseling. | Covered Children age 0 to 20. |
| Outpatient and Physician | Visits | Services at a hospital or care center when you stay less than a day. Routine and prevent… | Covered |
| Outpatient | Surgery | Services include, but are not limited to: Medically necessary surgeries are covered when… | Covered Some surgeries require Prior Authorization. Please work with your PCP. |

After:

| | | |
|---|---|---|
| Benefit | Services included | Limitations |
| Non-Emergency Transportation | Transportation to and from covered appointments if you qualify and have no other way to … | Covered Prior Authorization required for more than 250 miles one way and/or if requestin… |
| Nutritional Counseling | Nutritional Counseling. | Covered Children age 0 to 20. |
| Outpatient and Physician Visits | Services at a hospital or care center when you stay less than a day. Routine and prevent… | Covered |
| Outpatient Surgery | Services include, but are not limited to: Medically necessary surgeries are covered when… | Covered Some surgeries require Prior Authorization. Please work with your PCP. |

### Test 53: HI-QUEST-Handbook-Addendum-Transportation-EN.pdf, page 141

**Kind:** Table cells, columns or rows moved

![test page 53 with red boxes](synthetic_errors/807ee96a598e.jpg)

**Error 1:** part of a column was moved by one row

Before:

| | | | |
|---|---|---|---|
| Emergency facility | City | Phone | Address |
| Wilcox Memorial Hospital | Lihu‘e | 808-245-1100 | 3-3420 Kuhio Highway Lihu‘e, HI 96766 |
| The Island of Lana‘i |  |  |  |
| Lana‘i Community Hospital | Lana‘i City | 808-565-8450 | 628 7th Street Lana‘i City, HI 96763 |
| The Island of Maui |  |  |  |
| Kula Hospital | Kula | 808-878-1221 | 100 Keokea Place Kula, HI 96790 |

After:

| | | | |
|---|---|---|---|
| Emergency facility | City | Phone | Address |
| The Island of Lana‘i | Lihu‘e | 808-245-1100 | 3-3420 Kuhio Highway Lihu‘e, HI 96766 |
| Lana‘i Community Hospital |  |  |  |
| The Island of Maui | Lana‘i City | 808-565-8450 | 628 7th Street Lana‘i City, HI 96763 |
| Kula Hospital |  |  |  |
| Maui Memorial Medical Center | Kula | 808-878-1221 | 100 Keokea Place Kula, HI 96790 |

**Error 2:** two columns were run together

Before:

| | | | |
|---|---|---|---|
| Emergency facility | City | Phone | Address |
| The Island of Hawai‘i (continued) | \<\< |  |  |
| Kohala Hospital | Kapaau | 808-889-6211 | 54-383 Hospital Road Kapaau, HI 96755 |
| Kona Community Hospital | Kealakekua | 808-322-9311 | 79-1019 Haukapila Street Kealakekua, HI 96750 |
| North Hawai‘i Community Hospital | Kamuela | 808-885-4444 | 67-1125 Mamalahoa Highway 67 Kamuela, HI 96743 |
| The Island of Kaua‘i |  |  |  |

After:

| | | |
|---|---|---|
| Emergency facility City | Phone | Address |
| The Island of Hawai‘i (continued) |  |  |
| Kohala Hospital Kapaau | 808-889-6211 | 54-383 Hospital Road Kapaau, HI 96755 |
| Kona Community Hospital Kealakekua | 808-322-9311 | 79-1019 Haukapila Street Kealakekua, HI 96750 |
| North Hawai‘i Community Hospital Kamuela | 808-885-4444 | 67-1125 Mamalahoa Highway 67 Kamuela, HI 96743 |
| The Island of Kaua‘i |  |  |

### Test 54: TN-MemberHandbook-EN.pdf, page 50

**Kind:** Table cells, columns or rows moved

![test page 54 with red boxes](synthetic_errors/f8b3eccf30d8.jpg)

**Error 1:** two columns were run together

Before:

| | | |
|---|---|---|
| Speech therapy services | Covered | Covered |
| Vision services | Covered with limits. See “Care with limits” starting on page 49. | Covered with limits. See “Care with limits” starting on page 49. |

After:

| | |
|---|---|
| Speech therapy services Covered | Covered |
| Vision services Covered with limits. See “Care with limits” starting on page 49. | Covered with limits. See “Care with limits” starting on page 49. |

### Test 55: FL-OTC-Benefit-Catalog.pdf, page 37

**Kind:** Table cells, columns or rows moved

![test page 55 with red boxes](synthetic_errors/23e934b37036.jpg)

**Error 1:** two cells were swapped

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPTION | SIZE | PRICE |
| V106 ‡ | 928918 | B-12 1000MCG TABLETS | 400 CT | \$18 |
| V107 ‡ | 204743 | B-12 2000MCG TABLETS | 60 CT | \$10 |

After:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPTION | SIZE | PRICE |
| V106 ‡ | 928918 | B-12 2000MCG TABLETS | 400 CT | \$18 |
| V107 ‡ | 204743 | B-12 1000MCG TABLETS | 60 CT | \$10 |

### Test 56: LA-Integrated-Health-Services-Handbook-EN.pdf, page 33

**Kind:** Table and words

![test page 56 with red boxes](synthetic_errors/36bf956a34fe.jpg)

**Error 1:** two columns were run together

Before:

| | | | |
|---|---|---|---|
| Benefit | Services included | Limitations | Who to contact |
| Voluntary Sterilization | The federal government requires states to cover sterilization when certain conditions ar… | Covered for members age 21 and older with signed federal sterilization consent form. At … | Contact your PCP. Members are welcome to choose a family planning provider without a nee… |
| Federally Qualified Health Centers (FQHCs) | Professional care provided by health care providers. Service include medical, behavioral… | Covered, all members. | UnitedHealthcare Community Plan members are welcome to choose a local FQHC provider as t… |
| Hearing Aids | Hearing aids and related supplies such as earpieces and batteries. | Covered, members under the age of 21. | Contact Member Services at 1-866-675-1607, TTY 711. |
| Hemodialysis Services – See OP Services | Includes routine lab, dialysis, medically necessary non-routine lab work and medically n… | Covered, all members. | Contact your PCP. |

After:

| | | |
|---|---|---|
| Benefit Services included | Limitations | Who to contact |
| Voluntary Sterilization The federal government requires states to cover sterilization wh… | Covered for members age 21 and older with signed federal sterilization consent form. At … | Contact your PCP. Members are welcome to choose a family planning provider without a nee… |
| Federally Qualified Health Centers (FQHCs) Professional care provided by health care pro… | Covered, all members. | UnitedHealthcare Community Plan members are welcome to choose a local FQHC provider as t… |
| Hearing Aids Hearing aids and related supplies such as earpieces and batteries. | Covered, members under the age of 21. | Contact Member Services at 1-866-675-1607, TTY 711. |
| Hemodialysis Services – See OP Services Includes routine lab, dialysis, medically necess… | Covered, all members. | Contact your PCP. |

**Error 2:** these words were removed everywhere on the page: Service an behavioral consent include informed lab medical, necessary non-routine

**Error 3:** this word was written twice each time: and

### Test 57: LA-Integrated-Health-Services-Handbook-EN.pdf, page 32

**Kind:** Table and words

![test page 57 with red boxes](synthetic_errors/553b95eba64b.jpg)

**Error 1:** two cells were swapped

Before:

| | | | |
|---|---|---|---|
| Benefit | Services included | Limitations | Who to contact |
| Routine Vision Services | Vision exams, prescription lenses and eyeglasses. Eye exams: • One every year • Diabetic… | Covered, members under the age of 21. For members age 21 and older, see Adult Vision und… | Covered members can access the services of any vision care provider, or eyewear vendor i… |
| Family Planning | Are covered services you receive from your provider such as contraception, lab work, doc… | Covered for members of child-bearing age. | Contact your PCP. UnitedHealthcare Community Plan members are welcome to choose a family… |

After:

| | | | |
|---|---|---|---|
| Benefit | Services included | Limitations | Who to contact |
| Routine Vision Services | Vision exams, prescription lenses and eyeglasses. Eye exams: • One every year • Diabetic… | Covered, members under the age of 21. For members age 21 and older, see Adult Vision und… | Contact your PCP. UnitedHealthcare Community Plan members are welcome to choose a family… |
| Family Planning | Are covered services you receive from your provider such as contraception, lab work, doc… | Covered for members of child-bearing age. | Covered members can access the services of any vision care provider, or eyewear vendor i… |

**Error 2:** these words were removed everywhere on the page: Eye and exams: eyeglasses. lenses

**Error 3:** this word was written twice each time: UnitedHealthcare

### Test 58: HI-QUEST-Integration-Handbook-IL.pdf, page 107

**Kind:** No stored text, picture only

![test page 58 with red boxes](synthetic_errors/b0794aeb94f8.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Test 59: CO-RMHP-CHP-Getting-Started-Guide-EN.pdf, page 3

**Kind:** Table cells, columns or rows moved

![test page 59 with red boxes](synthetic_errors/c38f81097178.jpg)

**Error 1:** one column was cut into two

Before:

| | | | |
|---|---|---|---|
| Service |  | Copay level |  |
| ^^ | No copay | Low copay | High copay |
| Ambulance | You pay nothing | You pay nothing | \$15.00 per trip |
| Emergency Care | You pay nothing | \$3.00 per visit | \$30.00 per visit |
| Inpatient Services | You pay nothing | You pay nothing | \$20.00 per admission |
| Laboratory and X-rays | You pay nothing | You pay nothing | \$5.00 per visit |

After:

| | | | | |
|---|---|---|---|---|
| Service |  | Copay | level |  |
| ^^ | No copay | Low | copay | High copay |
| Ambulance | You pay nothing | You | pay nothing | \$15.00 per trip |
| Emergency Care | You pay nothing | \$3.00 | per visit | \$30.00 per visit |
| Inpatient Services | You pay nothing | You | pay nothing | \$20.00 per admission |
| Laboratory and X-rays | You pay nothing | You | pay nothing | \$5.00 per visit |

### Test 60: Sample-Medical-Policy-MD-UHCMA-Core-Essential-2026.pdf, page 169

**Kind:** Garbled letters

![test page 60 with red boxes](synthetic_errors/7b406139a976.jpg)

**Error 1:** 34 different words were turned into unreadable signs

Before:

| |
|---|
| RID25.One Pass.H.2018.SG.MD 171 Membership Tiers Costs Descriptions • Grocery delivery. … |

After:

| |
|---|
| ��������� ����������������� ��� ���������� ����� ����� ������������ • ������� ��������� … |

### Test 61: LA-Integrated-Health-Services-Handbook-ES.pdf, page 42

**Kind:** Words missing or doubled

![test page 61 with red boxes](synthetic_errors/53d6dfafc56d.jpg)

**Error 1:** these words were removed everywhere on the page: 6 a de meses

**Error 2:** this word was written twice each time: una

### Test 62: KS-MemberHandbook-SP.pdf, page 50

**Kind:** Table cells, columns or rows moved

![test page 62 with red boxes](synthetic_errors/81b26965f4bc.jpg)

**Error 1:** two rows were run together

Before:

| | | |
|---|---|---|
| Beneficio | Servicios incluidos | Limitaciones |
| Servicios proporcionados por profesionales de nivel medio | Incluye asistentes médicos (Physician Assistant, PA), personal de enfermería registrado … | con cobertura Puede ser necesaria una autorización previa estándar. |
| Estudios sobre el sueño | Un entorno hospitalario ambulatorio o una clínica de estudio del sueño. | Servicio cubierto para KAN Be Healthy Kids cuando sea médicamente necesario. Adultos may… |

After:

| | | |
|---|---|---|
| Beneficio | Servicios incluidos | Limitaciones |
| Servicios proporcionados por profesionales de nivel medio Estudios sobre el sueño | Incluye asistentes médicos (Physician Assistant, PA), personal de enfermería registrado … | con cobertura Puede ser necesaria una autorización previa estándar. Servicio cubierto pa… |

**Error 2:** the table was turned into loose lines of text

Before:

| | | |
|---|---|---|
| Beneficio | Servicios incluidos | Limitaciones |
| Detección, diagnóstico y tratamiento de enfermedades de transmisión sexual | La detección, el diagnóstico y el tratamiento de enfermedades de transmisión sexual está… | con cobertura |
| Servicios proporcionados por profesionales de nivel medio Estudios sobre el sueño | Incluye asistentes médicos (Physician Assistant, PA), personal de enfermería registrado … | con cobertura Puede ser necesaria una autorización previa estándar. Servicio cubierto pa… |
| Asesoramiento para dejar de fumar | Programas para ayudar a dejar de fumar y a mantenerse sin fumar. Los servicios incluyen … | La línea de asesoramiento está cubierta. |

After:

| |
|---|
| Beneficio Servicios incluidos Limitaciones |
| Detección, diagnóstico y tratamiento de enfermedades de transmisión sexual La detección,… |
| Servicios proporcionados por profesionales de nivel medio Estudios sobre el sueño Incluy… |
| Asesoramiento para dejar de fumar Programas para ayudar a dejar de fumar y a mantenerse … |

### Test 63: HI-QUEST-Handbook-Addendum-Transportation-EN.pdf, page 144

**Kind:** Table cells, columns or rows moved

![test page 63 with red boxes](synthetic_errors/9cb95aa61b89.jpg)

**Error 1:** two rows were run together

Before:

| | | | |
|---|---|---|---|
| Urgent Care center | City | Phone | Address |
| Aberco Medical Access (Kauka Express Urgent Care) | Hilo | 808-981-1700 | 2100 Kanoelehua Avenue, #209 Hilo, HI 96720 |
| Aloha Kona Urgent Care | Kona | 808-365-2297 | 75-5995 Kuakini Highway Suite 213 Kailua Kona, HI 96740 |

After:

| | | | |
|---|---|---|---|
| Urgent Care center | City | Phone | Address |
| Aberco Medical Access (Kauka Express Urgent Care) Aloha Kona Urgent Care | Hilo Kona | 808-981-1700 808-365-2297 | 2100 Kanoelehua Avenue, #209 Hilo, HI 96720 75-5995 Kuakini Highway Suite 213 Kailua Kon… |

**Error 2:** part of a column was moved by one row

Before:

| | | | |
|---|---|---|---|
| Urgent Care center | City | Phone | Address |
| Aberco Medical Access (Kauka Express Urgent Care) Aloha Kona Urgent Care | Hilo Kona | 808-981-1700 808-365-2297 | 2100 Kanoelehua Avenue, #209 Hilo, HI 96720 75-5995 Kuakini Highway Suite 213 Kailua Kon… |
| Hilo Urgent Care Center | Hilo | 808-969-3051 | 670 Kekuanaoa Street Hilo, HI 96720 |

After:

| | | | |
|---|---|---|---|
| Urgent Care center | City | Phone | Address |
| Aberco Medical Access (Kauka Express Urgent Care) Aloha Kona Urgent Care | Hilo Kona | 808-981-1700 808-365-2297 | 670 Kekuanaoa Street Hilo, HI 96720 |
| Hilo Urgent Care Center | Hilo | 808-969-3051 | 2100 Kanoelehua Avenue, #209 Hilo, HI 96720 75-5995 Kuakini Highway Suite 213 Kailua Kon… |

### Test 64: TN-MemberHandbook-EN.pdf, page 240

**Kind:** Words missing or doubled

![test page 64 with red boxes](synthetic_errors/260b26424566.jpg)

**Error 1:** these words were removed everywhere on the page: Groups a advocate disabilities for of person who with yourself.

**Error 2:** this word was written twice each time: and

### Test 65: RI_Privacy_Practices_ES.pdf, page 7

**Kind:** Table cells, columns or rows moved

![test page 65 with red boxes](synthetic_errors/f49c7f980d86.jpg)

**Error 1:** one column was cut into two

Before:

| | |
|---|---|
| Información de salud general | \<\< |
| Se nos permite divulgar información de salud general solamente (1) bajo determinadas cir… | CA, NE, PR, RI, VT, WA, WI |
| Las organizaciones de mantenimiento de la salud (health maintenance organization, HMO) d… | KY |
| Es posible que pueda restringir ciertas divulgaciones electrónicas de información de sal… | NC, NV |
| No se nos permite usar la información de salud para determinados propósitos. | CA, IA |
| No usaremos ni divulgaremos información relacionada con ciertos programas de asistencia … | KY, MO, NJ, SD |

After:

| | | |
|---|---|---|
| Información de | salud general | \<\< |
| Se nos permite divulgar información de salud general solamente (1) bajo determinadas | circunstancias limitadas y/o (2) a destinatarios específicos. | CA, NE, PR, RI, VT, WA, WI |
| Las organizaciones de mantenimiento de la salud (health maintenance organization, HMO) d… | oportunidad de aprobar o rechazar las divulgaciones, sujeto a ciertas excepciones. | KY |
| Es posible que pueda restringir ciertas divulgaciones | electrónicas de información de salud. | NC, NV |
| No se nos permite usar la información | de salud para determinados propósitos. | CA, IA |
| No usaremos ni divulgaremos información relacionada con ciertos programas de | asistencia pública, excepto para determinados propósitos. | KY, MO, NJ, SD |

**Error 2:** two rows were run together

Before:

| | | |
|---|---|---|
| Información de | salud general | \<\< |
| Se nos permite divulgar información de salud general solamente (1) bajo determinadas | circunstancias limitadas y/o (2) a destinatarios específicos. | CA, NE, PR, RI, VT, WA, WI |
| Las organizaciones de mantenimiento de la salud (health maintenance organization, HMO) d… | oportunidad de aprobar o rechazar las divulgaciones, sujeto a ciertas excepciones. | KY |

After:

| | | |
|---|---|---|
| Información de | salud general | \<\< |
| Se nos permite divulgar información de salud general solamente (1) bajo determinadas Las… | circunstancias limitadas y/o (2) a destinatarios específicos. oportunidad de aprobar o r… | CA, NE, PR, RI, VT, WA, WI KY |

### Test 66: HI-QUEST-Handbook-Addendum-Transportation-EN.pdf, page 88

**Kind:** Table cells, columns or rows moved

![test page 66 with red boxes](synthetic_errors/b21a0ad22512.jpg)

**Error 1:** two columns were run together

Before:

| | | |
|---|---|---|
| Covered benefits | Description | Limitations |
| Vision Services | Services include vision exams, prescription lens, eye glasses, cataract removal, prosthe… | Routine visits: Limited to one (1) every twelve (12) months for members under age twenty… |

After:

| | |
|---|---|
| Covered benefits Description | Limitations |
| Vision Services Services include vision exams, prescription lens, eye glasses, cataract … | Routine visits: Limited to one (1) every twelve (12) months for members under age twenty… |

### Test 67: LA-Integrated-Health-Services-Handbook-EN.pdf, page 34

**Kind:** Table cells, columns or rows moved

![test page 67 with red boxes](synthetic_errors/5cd0d955a1f4.jpg)

**Error 1:** two cells were swapped

Before:

| | | | |
|---|---|---|---|
| Benefit | Services included | Limitations | Who to contact |
| Hospital – Emergency Room Services | Emergency services is medical care you need right away to treat a serious, sudden injury… | Covered, all members. | Call 911 or your local emergency system. |
| Hospital – Inpatient Services | This is medical care and services you receive while you are in the hospital. | Covered, all members. | Contact your PCP. For pregnant moms before or after delivery who want more information o… |

After:

| | | | |
|---|---|---|---|
| Benefit | Services included | Limitations | Who to contact |
| Hospital – Emergency Room Services | This is medical care and services you receive while you are in the hospital. | Covered, all members. | Call 911 or your local emergency system. |
| Hospital – Inpatient Services | Emergency services is medical care you need right away to treat a serious, sudden injury… | Covered, all members. | Contact your PCP. For pregnant moms before or after delivery who want more information o… |

**Error 2:** one column was cut into two

Before:

| | | | |
|---|---|---|---|
| Benefit | Services included | Limitations | Who to contact |
| Home Health | Includes intermittent/part-time nursing, including skilled nursing; aide visits; PT/OT/S… | Covered, all members. | Contact your PCP. |
| Hospital – Emergency Room Services | This is medical care and services you receive while you are in the hospital. | Covered, all members. | Call 911 or your local emergency system. |
| Hospital – Inpatient Services | Emergency services is medical care you need right away to treat a serious, sudden injury… | Covered, all members. | Contact your PCP. For pregnant moms before or after delivery who want more information o… |
| Hospital – Outpatient Services | Diagnostic and therapeutic outpatient services, including outpatient surgery, habilitati… | Covered for outpatient rehabilitative, habilitative and diagnostic services. | Contact your PCP. |

After:

| | | | | |
|---|---|---|---|---|
| Benefit | Services included | Limitations |  | Who to contact |
| Home Health | Includes intermittent/part-time nursing, including skilled nursing; aide visits; PT/OT/S… | Covered, all | members. | Contact your PCP. |
| Hospital – Emergency Room Services | This is medical care and services you receive while you are in the hospital. | Covered, all | members. | Call 911 or your local emergency system. |
| Hospital – Inpatient Services | Emergency services is medical care you need right away to treat a serious, sudden injury… | Covered, all | members. | Contact your PCP. For pregnant moms before or after delivery who want more information o… |
| Hospital – Outpatient Services | Diagnostic and therapeutic outpatient services, including outpatient surgery, habilitati… | Covered for outpatient rehabilitative, | habilitative and diagnostic services. | Contact your PCP. |

**Error 3:** part of a column was moved by one row

Before:

| | | | | |
|---|---|---|---|---|
| Benefit | Services included | Limitations |  | Who to contact |
| Hospital – Inpatient Services | Emergency services is medical care you need right away to treat a serious, sudden injury… | Covered, all | members. | Contact your PCP. For pregnant moms before or after delivery who want more information o… |
| Hospital – Outpatient Services | Diagnostic and therapeutic outpatient services, including outpatient surgery, habilitati… | Covered for outpatient rehabilitative, | habilitative and diagnostic services. | Contact your PCP. |

After:

| | | | | |
|---|---|---|---|---|
| Benefit | Services included | Limitations |  | Who to contact |
| Hospital – Inpatient Services | Emergency services is medical care you need right away to treat a serious, sudden injury… | Covered, all | habilitative and diagnostic services. | Contact your PCP. For pregnant moms before or after delivery who want more information o… |
| Hospital – Outpatient Services | Diagnostic and therapeutic outpatient services, including outpatient surgery, habilitati… | Covered for outpatient rehabilitative, | members. | Contact your PCP. |

### Test 68: LA-Integrated-Health-Services-Handbook-ES.pdf, page 51

**Kind:** Garbled letters

![test page 68 with red boxes](synthetic_errors/890fd1c1e75f.jpg)

**Error 1:** 108 different words were turned into unreadable signs

Before:

| |
|---|
| ¿Tiene preguntas? Visite myuhc.com/CommunityPlan, o llame a Servicios para Miembros al 1… |

After:

| |
|---|
| ¿����� ���������� ������ ������������������������ � ����� � ��������� ���� �������� al �… |

### Test 69: LA_Handbook_ES.pdf, page 35

**Kind:** Words missing or doubled

![test page 69 with red boxes](synthetic_errors/9652e9dde2b6.jpg)

**Error 1:** these words were removed everywhere on the page: (MCNA). America Beneficios Care Manage North Para a acceder beneficios de dentales la miembros of pueden sección sus

**Error 2:** this word was written twice each time: para

### Test 70: 2025-HI-EK-H2406-051-000-ES.pdf, page 8

**Kind:** Table cells, columns or rows moved

![test page 70 with red boxes](synthetic_errors/3aebbc9170ce.jpg)

**Error 1:** two cells were swapped

Before:

| | |
|---|---|
| Medicamentos con receta |  |
| Deducible | \$0 |
| Cobertura Inicial | Suministro de 30 días o 100 días en farmacia minorista o en farmacia de pedidos por corr… |

After:

| | |
|---|---|
| Medicamentos con receta |  |
| Deducible | Suministro de 30 días o 100 días en farmacia minorista o en farmacia de pedidos por corr… |
| Cobertura Inicial | \$0 |

### Test 71: HI-QUEST-Handbook-Addendum-Transportation-EN.pdf, page 73

**Kind:** Garbled letters

![test page 71 with red boxes](synthetic_errors/86c4f7698a94.jpg)

**Error 1:** 43 different words were turned into unreadable signs

Before:

| |
|---|
| Questions? Visit myuhc.com/CommunityPlan, or call Member Services at 1-888-980-8728 (TTY… |

After:

| |
|---|
| ���������� Visit myuhc.com/CommunityPlan, or call Member Services at 1-888-980-8728 (TTY… |

### Test 72: FL-OTC-Benefit-Catalog-ES.pdf, page 12

**Kind:** Table cells, columns or rows moved

![test page 72 with red boxes](synthetic_errors/8f4d3ff2d7f2.jpg)

**Error 1:** two rows were run together

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| A119 | 994433 | TIRAS NASALES | 10 CT | \$5 |
| AEROSOL NASAL | \<\< |  |  |  |

After:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| A119 AEROSOL NASAL | 994433 | TIRAS NASALES | 10 CT | \$5 |

### Test 73: KS-MemberHandbook.pdf, page 49

**Kind:** Words missing or doubled

![test page 73 with red boxes](synthetic_errors/56763be45e90.jpg)

**Error 1:** these words were removed everywhere on the page: 21 Must and be in medically members necessary. over. restorative

**Error 2:** this word was written twice each time: Benefit

### Test 74: FL-OTC-Benefit-Catalog.pdf, page 16

**Kind:** Table and words

![test page 74 with red boxes](synthetic_errors/23a40ed4c274.jpg)

**Error 1:** two rows were run together

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPTION | SIZE | PRICE |
| C161 | 857378 | CEPACOL EXTRA STRENGTH SORE THROAT LOZENGES, CHERRY | 16 CT | \$6 |
| COSMETICS |  |  |  |  |

After:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPTION | SIZE | PRICE |
| C161 COSMETICS | 857378 | CEPACOL EXTRA STRENGTH SORE THROAT LOZENGES, CHERRY | 16 CT | \$6 |

**Error 2:** part of a column was moved by one row

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPTION | SIZE | PRICE |
| C125 | 939406 | VICKS NYQUIL SEVERE LIQUID | 12 OZ | \$16 |
| C126 ‡ | 382934 | ZICAM COLD REMEDY QUICK DISSOLVE TABLETS | 25 CT | \$14 |
| LIP |  |  |  |  |
| C131 | 882775 | CARMEX CLASSIC LIP BALM 3 PACK | 1.05 OZ | \$5 |
| C132 | 337401 | COLD SORE TREATMENT | 0.07 OZ | \$18 |

After:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPTION | SIZE | PRICE |
| C125 | 939406 | VICKS NYQUIL SEVERE LIQUID | 12 OZ | \$14 |
| C126 ‡ | 382934 | ZICAM COLD REMEDY QUICK DISSOLVE TABLETS | 25 CT |  |
| LIP |  |  |  | \$5 |
| C131 | 882775 | CARMEX CLASSIC LIP BALM 3 PACK | 1.05 OZ | \$18 |
| C132 | 337401 | COLD SORE TREATMENT | 0.07 OZ | \$13 |

**Error 3:** these words were removed everywhere on the page: \$14 \$6 25 258540 C143 CT DISSOLVE LIP NASAL OZ QUICK REMEDY RINSE TABLETS

**Error 4:** this word was written twice each time: CONGESTION

### Test 75: LA-Integrated-Health-Services-Handbook-EN.pdf, page 36

**Kind:** No stored text, picture only

![test page 75 with red boxes](synthetic_errors/e5d70d123854.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Test 76: FL-OTC-Benefit-Catalog-ES.pdf, page 35

**Kind:** Table cells, columns or rows moved

![test page 76 with red boxes](synthetic_errors/131f87007099.jpg)

**Error 1:** part of a column was moved by one row

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| PROTECCIÓN GENERAL DE LA PIEL | \<\< | \<\< |  |  |
| S119 | 401537 | PROTECTOR SOLAR INFANTIL EN SPRAY SPF 50 | 6 OZ | \$9 |
| S120 | 197863 | COPPERTONE PROTECTOR SOLAR LIBRE DE LÁGRIMAS PARA BEBÉ SPF 50 | 6 OZ | \$13 |

After:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| PROTECCIÓN GENERAL DE LA PIEL | \<\< | \<\< |  | \$9 |
| S119 | 401537 | PROTECTOR SOLAR INFANTIL EN SPRAY SPF 50 | 6 OZ | \$13 |
| S120 | 197863 | COPPERTONE PROTECTOR SOLAR LIBRE DE LÁGRIMAS PARA BEBÉ SPF 50 | 6 OZ |  |

### Test 77: LA-Integrated-Health-Services-Handbook-EN.pdf, page 50

**Kind:** Table cells, columns or rows moved

![test page 77 with red boxes](synthetic_errors/20c58b791a5f.jpg)

**Error 1:** part of a column was moved by one row

Before:

| | |
|---|---|
| Provider | Definition |
| Psychiatric/Mental Health Nurse | Psychiatric/mental health nurses provide a broad range of psychiatric and medical servic… |
| Licensed Mental Health Professional (LMHP) • Licensed Clinical Social Worker • Licensed … | Licensed Mental Health Professionals (LMHPs) can provide case management, inpatient disc… |
| Physician Assistant | Physician assistants, also known as PAs, practice medicine on a team under the supervisi… |
| Case Manager | Case managers serve to assist members with achieving wellness and autonomy through advoc… |

After:

| | |
|---|---|
| Provider | Definition |
| Licensed Mental Health Professional (LMHP) • Licensed Clinical Social Worker • Licensed … | Psychiatric/mental health nurses provide a broad range of psychiatric and medical servic… |
| Physician Assistant | Licensed Mental Health Professionals (LMHPs) can provide case management, inpatient disc… |
| Case Manager | Physician assistants, also known as PAs, practice medicine on a team under the supervisi… |
| Psychiatric/Mental Health Nurse | Case managers serve to assist members with achieving wellness and autonomy through advoc… |

### Test 78: KS-MemberHandbook.pdf, page 48

**Kind:** Table and words

![test page 78 with red boxes](synthetic_errors/565e8093b1a1.jpg)

**Error 1:** two rows were run together

Before:

| | | |
|---|---|---|
| Benefit | Services included | Limitations |
| Podiatry Services | Services shall include, but are not limited to, the treatment of conditions of the foot. | Covered Service with Noted Limitations. • For children (KAN Be Healthy), one (1) compreh… |
| Pregnancy-Related Services | Maternity care is medical care you get for you and your baby. This will help your baby h… | Covered The plan cannot limit a hospital stay to less than 48 hours following a normal d… |

After:

| | | |
|---|---|---|
| Benefit | Services included | Limitations |
| Podiatry Services Pregnancy-Related Services | Services shall include, but are not limited to, the treatment of conditions of the foot.… | Covered Service with Noted Limitations. • For children (KAN Be Healthy), one (1) compreh… |

**Error 2:** these words were removed everywhere on the page: 1-877-542-9238 at conditions of or our visit website

**Error 3:** this word was written twice each time: necessary.

### Test 79: TN-MemberHandbook-EN.pdf, page 246

**Kind:** Table cells, columns or rows moved

![test page 79 with red boxes](synthetic_errors/ff74ee045115.jpg)

**Error 1:** the table was turned into loose lines of text

Before:

| | | | | | |
|---|---|---|---|---|---|
| Service | How it can help you | Katie Beckett Part A | Medicaid Diversion Part B | Continued Eligibility Part C | Limits |
| Family Caregiver Education and Training | Help paying for workshops and training that will help family caregivers understand, supp… | ✓ | ✓ |  | Up to \$500 per calendar year (January 1 – December 31 each year) |
| Family-to- Family Support | Guidance and support from another parent of a child with disabilities who has experience… | ✓ | ✓ |  |  |
| Community Support Development, Organization, and Navigation | Helps your child and other with disabilities and their families: - Connect with and help… | ✓ | ✓ |  |  |
| Health Insurance Counseling/Forms Assistance | Training and support to help you understand and use your child’s insurance benefits (inc… | ✓ | ✓ |  | Up to 15 hours per calendar year (January 1 – December 31 each year) |

After:

| |
|---|
| Service How it can help you Katie Beckett Part A Medicaid Diversion Part B Continued Eli… |
| Family Caregiver Education and Training Help paying for workshops and training that will… |
| Family-to- Family Support Guidance and support from another parent of a child with disab… |
| Community Support Development, Organization, and Navigation Helps your child and other w… |
| Health Insurance Counseling/Forms Assistance Training and support to help you understand… |

9 changed cells could not be placed on the picture, so they have no box.

### Test 80: LA_Handbook_EN.pdf, page 48

**Kind:** Table cells, columns or rows moved

![test page 80 with red boxes](synthetic_errors/5c1cfa07b9a9.jpg)

**Error 1:** two cells were swapped

Before:

| | |
|---|---|
|  | Pregnancy |
| Baby Scripts | Members can earn rewards for achieving health care goals and joining BabyScripts. \$20 fo… |
| Circumcisions | Provides circumcisions for newborn males in the hospital or a physician’s office. |

After:

| | |
|---|---|
|  | Pregnancy |
| Circumcisions | Members can earn rewards for achieving health care goals and joining BabyScripts. \$20 fo… |
| Baby Scripts | Provides circumcisions for newborn males in the hospital or a physician’s office. |

### Test 81: fact-sheet-2025-medicare-advantage-and-part-d-star-ratings.pdf, page 5

**Kind:** Table cells, columns or rows moved

![test page 81 with red boxes](synthetic_errors/c650bf7372e1.jpg)

**Error 1:** two columns were run together

Before:

| | | | | | | | | | | | | |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Part D Rating | 2022 | \<\< | \<\< | 2023 | \<\< | \<\< | 2024 | \<\< | \<\< | 2025 | \<\< | \<\< |
| ^^ | # of Contracts | % | Weighted by Enrollment | # of Contracts | % | Weighted by Enrollment | # of Contracts | % | Weighted by Enrollment | # of Contracts | % | Weighted by Enrollment |
| 5 stars | 10 | 18.52 | 0.93 | 2 | 3.85 | 0.06 | 2 | 4.17 | 0.04 | 2 | 4.88 | 0.04 |
| 4.5 stars | 5 | 9.26 | 4.74 | 7 | 13.46 | 0.90 | 4 | 8.33 | 0.60 | 6 | 14.63 | 0.94 |
| 4 stars | 14 | 25.93 | 36.21 | 7 | 13.46 | 7.89 | 12 | 25.00 | 22.82 | 3 | 7.32 | 3.60 |
| 3.5 stars | 20 | 37.04 | 52.84 | 11 | 21.15 | 36.89 | 10 | 20.83 | 24.45 | 10 | 24.39 | 47.44 |

After:

| | | | | | | | | | | | |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Part D Rating | 2022 | \<\< | 2023 | \<\< | \<\< | 2024 | \<\< | \<\< | 2025 | \<\< | \<\< |
| ^^ | # of Contracts | % | Weighted by Enrollment # of Contracts | % | Weighted by Enrollment | # of Contracts | % | Weighted by Enrollment | # of Contracts | % | Weighted by Enrollment |
| 5 stars | 10 | 18.52 | 0.93 2 | 3.85 | 0.06 | 2 | 4.17 | 0.04 | 2 | 4.88 | 0.04 |
| 4.5 stars | 5 | 9.26 | 4.74 7 | 13.46 | 0.90 | 4 | 8.33 | 0.60 | 6 | 14.63 | 0.94 |
| 4 stars | 14 | 25.93 | 36.21 7 | 13.46 | 7.89 | 12 | 25.00 | 22.82 | 3 | 7.32 | 3.60 |
| 3.5 stars | 20 | 37.04 | 52.84 11 | 21.15 | 36.89 | 10 | 20.83 | 24.45 | 10 | 24.39 | 47.44 |

**Error 2:** one column was cut into two

Before:

| | | | | | | | | | | | |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Part D Rating | 2022 | \<\< | 2023 | \<\< | \<\< | 2024 | \<\< | \<\< | 2025 | \<\< | \<\< |
| ^^ | # of Contracts | % | Weighted by Enrollment # of Contracts | % | Weighted by Enrollment | # of Contracts | % | Weighted by Enrollment | # of Contracts | % | Weighted by Enrollment |
| 5 stars | 10 | 18.52 | 0.93 2 | 3.85 | 0.06 | 2 | 4.17 | 0.04 | 2 | 4.88 | 0.04 |
| 4.5 stars | 5 | 9.26 | 4.74 7 | 13.46 | 0.90 | 4 | 8.33 | 0.60 | 6 | 14.63 | 0.94 |
| 4 stars | 14 | 25.93 | 36.21 7 | 13.46 | 7.89 | 12 | 25.00 | 22.82 | 3 | 7.32 | 3.60 |
| 3.5 stars | 20 | 37.04 | 52.84 11 | 21.15 | 36.89 | 10 | 20.83 | 24.45 | 10 | 24.39 | 47.44 |

After:

| | | | | | | | | | | | | |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Part D | Rating | 2022 | \<\< | 2023 | \<\< | \<\< | 2024 | \<\< | \<\< | 2025 | \<\< | \<\< |
|  |  | # of Contracts | % | Weighted by Enrollment # of Contracts | % | Weighted by Enrollment | # of Contracts | % | Weighted by Enrollment | # of Contracts | % | Weighted by Enrollment |
| 5 | stars | 10 | 18.52 | 0.93 2 | 3.85 | 0.06 | 2 | 4.17 | 0.04 | 2 | 4.88 | 0.04 |
| 4.5 | stars | 5 | 9.26 | 4.74 7 | 13.46 | 0.90 | 4 | 8.33 | 0.60 | 6 | 14.63 | 0.94 |
| 4 | stars | 14 | 25.93 | 36.21 7 | 13.46 | 7.89 | 12 | 25.00 | 22.82 | 3 | 7.32 | 3.60 |
| 3.5 | stars | 20 | 37.04 | 52.84 11 | 21.15 | 36.89 | 10 | 20.83 | 24.45 | 10 | 24.39 | 47.44 |

### Test 82: NJ-MemberHandbook-En.pdf, page 26

**Kind:** Table cells, columns or rows moved

![test page 82 with red boxes](synthetic_errors/b61bd6057d23.jpg)

**Error 1:** one column was cut into two

Before:

| | |
|---|---|
| How long it should take to see your PCP or dentist: | \<\< |
| Prenatal Care (pregnant women) | Within: • 3 weeks of a positive pregnancy test (home or lab) • 3 days of identification … |
| Routine Physicals | Within 4 weeks for routine physicals needed for school, camp, work, etc. |
| Waiting Time in Office | Less than 45 minutes |
| Initial Pediatric Appointments | Within 3 months of enrollment; UnitedHealthcare will call you to arrange an appointment |
| Dental Appointments | • A baseline dental exam is recommended within 2 weeks of enrollment • Emergency dental … |

After:

| | | |
|---|---|---|
| How long it should take to see your PCP or dentist: |  |  |
| Prenatal Care (pregnant women) | Within: • 3 weeks of a positive pregnancy test (home or lab) • 3 days of identification … | of request in 1st and 2nd trimester • 3 days of 1st request in 3rd trimester |
| Routine Physicals | Within 4 weeks for routine physicals needed | for school, camp, work, etc. |
| Waiting Time in Office | Less than | 45 minutes |
| Initial Pediatric Appointments | Within 3 months of enrollment; UnitedHealthcare will call | you to arrange an appointment |
| Dental Appointments | • A baseline dental exam is recommended within 2 weeks of enrollment • Emergency dental … | make sure to get follow-up treatment by a dental provider. • Urgent care appointments wi… |

**Error 2:** two cells were swapped

Before:

| | | |
|---|---|---|
| How long it should take to see your PCP or dentist: |  |  |
| Prenatal Care (pregnant women) | Within: • 3 weeks of a positive pregnancy test (home or lab) • 3 days of identification … | of request in 1st and 2nd trimester • 3 days of 1st request in 3rd trimester |
| Routine Physicals | Within 4 weeks for routine physicals needed | for school, camp, work, etc. |

After:

| | | |
|---|---|---|
| How long it should take to see your PCP or dentist: |  |  |
| Routine Physicals | Within: • 3 weeks of a positive pregnancy test (home or lab) • 3 days of identification … | of request in 1st and 2nd trimester • 3 days of 1st request in 3rd trimester |
| Prenatal Care (pregnant women) | Within 4 weeks for routine physicals needed | for school, camp, work, etc. |

### Test 83: NY-2026-Native-American-EP-1-2-SBC.pdf, page 3

**Kind:** Table cells, columns or rows moved

![test page 83 with red boxes](synthetic_errors/b637df6913e5.jpg)

**Error 1:** two columns were run together

Before:

| | | | | |
|---|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
| ^^ | ^^ | Indian Health Care Provider (IHCP) (You will pay the least) | Non-IHCP Provider (You will pay the most) | ^^ |
| If you have a hospital stay | Facility fee (e.g., hospital room) | No charge | No charge | If an out-of-network provider charges more than the allowed amount, you may have to pay … |
| ^^ | Physician/surgeon fees | No charge | No charge | ^^ |
| If you need mental health, behavioral health, or substance abuse services | Outpatient services | No charge | No charge | If an out-of-network provider charges more than the allowed amount, you may have to pay … |
| ^^ | Inpatient services | No charge | No charge | ^^ |

After:

| | | | |
|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | Limitations, Exceptions, & Other Important Information |
| ^^ | ^^ | Indian Health Care Provider (IHCP) (You will pay the least) Non-IHCP Provider (You will … | ^^ |
| If you have a hospital stay | Facility fee (e.g., hospital room) | No charge No charge | If an out-of-network provider charges more than the allowed amount, you may have to pay … |
| ^^ | Physician/surgeon fees | No charge No charge | ^^ |
| If you need mental health, behavioral health, or substance abuse services | Outpatient services | No charge No charge | If an out-of-network provider charges more than the allowed amount, you may have to pay … |
| ^^ | Inpatient services | No charge No charge | ^^ |

### Test 84: NJ-MemberHandbook-En.pdf, page 80

**Kind:** Table cells, columns or rows moved

![test page 84 with red boxes](synthetic_errors/9f8feecb5689.jpg)

**Error 1:** two rows were run together

Before:

| | | | |
|---|---|---|---|
| Service/Benefit | Members in DDD, MLTSS, or FIDE SNP | NJ FamilyCare Plan A/ABP | NJ FamilyCare Plan B |
| Mental Health |  |  |  |
| Adult Mental Health Rehabilitation (Supervised Group Homes and Apartments) | Covered. | Covered by FFS. | Not covered for NJ FamilyCare B, C, and D members. |

After:

| | | | |
|---|---|---|---|
| Service/Benefit | Members in DDD, MLTSS, or FIDE SNP | NJ FamilyCare Plan A/ABP | NJ FamilyCare Plan B |
| Mental Health Adult Mental Health Rehabilitation (Supervised Group Homes and Apartments) | Covered. | Covered by FFS. | Not covered for NJ FamilyCare B, C, and D members. |

**Error 2:** two rows were run together

Before:

| | | | |
|---|---|---|---|
| Service/Benefit | Members in DDD, MLTSS, or FIDE SNP | NJ FamilyCare Plan A/ABP | NJ FamilyCare Plan B |
| Independent Practitioner Network or IPN (Psychiatrist, Psychologist, or APN) | Covered. | Covered by FFS. | Covered by FFS. |
| Developmental Relationship Based Intervention (DRBI) including but not limited to DIR, D… | Covered. | Covered. | Covered. |

After:

| | | | |
|---|---|---|---|
| Service/Benefit | Members in DDD, MLTSS, or FIDE SNP | NJ FamilyCare Plan A/ABP | NJ FamilyCare Plan B |
| Independent Practitioner Network or IPN (Psychiatrist, Psychologist, or APN) Development… | Covered. Covered. | Covered by FFS. Covered. | Covered by FFS. Covered. |

### Test 85: MemberBenefitTable.pdf, page 2

**Kind:** Table and words

![test page 85 with red boxes](synthetic_errors/b2720902d006.jpg)

**Error 1:** these words were removed everywhere on the page: about questions work. ✓

**Error 2:** this word was written twice each time: Situational

### Test 86: TN-MemberHandbook-EN.pdf, page 243

**Kind:** No stored text, picture only

![test page 86 with red boxes](synthetic_errors/00a6d4a4003f.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Test 87: LA-Integrated-Health-Services-Handbook-ES.pdf, page 36

**Kind:** Table cells, columns or rows moved

![test page 87 with red boxes](synthetic_errors/44ac22a93232.jpg)

**Error 1:** two rows were run together

Before:

| | | | |
|---|---|---|---|
| Beneficio | Servicios incluidos | Limitaciones | A quién contactar |
| Servicios de análisis de laboratorio y radiología | Esto incluye la mayoría de los servicios de pruebas de laboratorio y radiología. Algunas… | Cubiertos para todos los miembros. | Contacte a su PCP |
| Servicios de atención personal a largo plazo | Los servicios incluyen asistencia con las actividades de la vida diaria como aseo person… | Cubiertos para los miembros de Medicaid menores de 21 años que no reciban servicios de a… | Contacte a su PCP |

After:

| | | | |
|---|---|---|---|
| Beneficio | Servicios incluidos | Limitaciones | A quién contactar |
| Servicios de análisis de laboratorio y radiología Servicios de atención personal a largo… | Esto incluye la mayoría de los servicios de pruebas de laboratorio y radiología. Algunas… | Cubiertos para todos los miembros. Cubiertos para los miembros de Medicaid menores de 21… | Contacte a su PCP Contacte a su PCP |

### Test 88: MS-CAN-Member-Handbook.pdf, page 36

**Kind:** Table cells, columns or rows moved

![test page 88 with red boxes](synthetic_errors/6ba611859f39.jpg)

**Error 1:** two rows were run together

Before:

| | | |
|---|---|---|
| MississippiCAN medical benefits |  |  |
| Air Ambulance | Yes | Fixed wing and non emergent require authorization |
| Ambulatory Surgical Center | Yes |  |

After:

| | | |
|---|---|---|
| MississippiCAN medical benefits |  |  |
| Air Ambulance Ambulatory Surgical Center | Yes Yes | Fixed wing and non emergent require authorization |

**Error 2:** two columns were run together

Before:

| | | |
|---|---|---|
| MississippiCAN medical benefits |  |  |
| Benefit | Covered | Limitations |
| Air Ambulance Ambulatory Surgical Center | Yes Yes | Fixed wing and non emergent require authorization |
| Chiropractic Services | Yes | \$700 maximum per year (July 1–June 30) |
| Christian Science Sanatoria Services | Yes |  |
| Cosmetic and Reconstructive Surgery | Yes |  |

After:

| | |
|---|---|
| MississippiCAN medical benefits |  |
| Benefit | Covered Limitations |
| Air Ambulance Ambulatory Surgical Center | Yes Yes Fixed wing and non emergent require authorization |
| Chiropractic Services | Yes \$700 maximum per year (July 1–June 30) |
| Christian Science Sanatoria Services | Yes |
| Cosmetic and Reconstructive Surgery | Yes |

**Error 3:** two rows were run together

Before:

| | |
|---|---|
| MississippiCAN medical benefits |  |
| Chiropractic Services | Yes \$700 maximum per year (July 1–June 30) |
| Christian Science Sanatoria Services | Yes |

After:

| | |
|---|---|
| MississippiCAN medical benefits |  |
| Chiropractic Services Christian Science Sanatoria Services | Yes \$700 maximum per year (July 1–June 30) Yes |

### Test 89: HI-QUEST-Integration-Handbook-IL.pdf, page 84

**Kind:** Table cells, columns or rows moved

![test page 89 with red boxes](synthetic_errors/b5768537c446.jpg)

**Error 1:** the table was turned into loose lines of text

Before:

| | | |
|---|---|---|
| Dagiti masakupan a benepisio | Deskripsion | Limitasion |
| Serbisio para iti Saka | Dagiti serbisio ramanenna, ngem saan a limitado iti, panangagas kadagiti kondision ti sa… |  |
| Serbisio Mainaig iti Panagsikog | Ti pannakataripato bayat ti panagsikog ket medikal a pannakataripato a para kenka ken ti… | Saan a limitaran ti plano ti panagtalinaed iti ospital iti nababbaba ngem 48 oras kalpas… |

After:

| |
|---|
| Dagiti masakupan a benepisio Deskripsion Limitasion |
| Serbisio para iti Saka Dagiti serbisio ramanenna, ngem saan a limitado iti, panangagas k… |
| Serbisio Mainaig iti Panagsikog Ti pannakataripato bayat ti panagsikog ket medikal a pan… |

### Test 90: LA_Handbook_EN.pdf, page 35

**Kind:** Garbled letters

![test page 90 with red boxes](synthetic_errors/6ddf76208491.jpg)

**Error 1:** 111 different words were turned into unreadable signs

Before:

| |
|---|
| Questions? Visit myuhc.com/CommunityPlan, or call Member Services at 1-866-675-1607, TTY… |

After:

| |
|---|
| ���������� ����� ������������������������ �� ���� ������ �������� �� ��������������� ���… |

### Test 91: HI-QUEST-Integration-Handbook-EN.pdf, page 145

**Kind:** Table cells, columns or rows moved

![test page 91 with red boxes](synthetic_errors/71684554dc89.jpg)

**Error 1:** two rows were run together

Before:

| | | | |
|---|---|---|---|
| Urgent Care center | City | Phone | Address |
| Urgent Care of Kona | Kona | 808-327-4357 | 77-311 Sunset Drive Kailua Kona, HI 96740 |
| Waimea Urgent Care | Kamuela | 808-885-0660 | 65-1230 Mamalahoa Highway Suite A10 Kamuela, HI 96743 |

After:

| | | | |
|---|---|---|---|
| Urgent Care center | City | Phone | Address |
| Urgent Care of Kona Waimea Urgent Care | Kona Kamuela | 808-327-4357 808-885-0660 | 77-311 Sunset Drive Kailua Kona, HI 96740 65-1230 Mamalahoa Highway Suite A10 Kamuela, H… |

**Error 2:** one column was cut into two

Before:

| | | | |
|---|---|---|---|
| Urgent Care center | City | Phone | Address |
| The Island of Hawai‘i (continued) | \<\< |  |  |
| Hilo Urgent Care Center | Kea‘au | 808-966-7942 | 16-590 Old Volcano Road Keaau, HI 96749 |
| Keauhou Urgent Care Center | Kona | 808-322-2544 | 78-6831 Alii Drive, Suite 418 Kailua Kona, HI 96740 |
| Puna Community Medical Center | Pahoa | 808-930-6001 | 15-2662 Pahoa Village Road Suite 303-306 Pahoa, HI 96778 |
| Urgent Care of Kona Waimea Urgent Care | Kona Kamuela | 808-327-4357 808-885-0660 | 77-311 Sunset Drive Kailua Kona, HI 96740 65-1230 Mamalahoa Highway Suite A10 Kamuela, H… |

After:

| | | | | |
|---|---|---|---|---|
| Urgent Care center | City | Phone |  | Address |
| The Island of Hawai‘i (continued) | \<\< |  |  |  |
| Hilo Urgent Care Center | Kea‘au | 808-966-7942 |  | 16-590 Old Volcano Road Keaau, HI 96749 |
| Keauhou Urgent Care Center | Kona | 808-322-2544 |  | 78-6831 Alii Drive, Suite 418 Kailua Kona, HI 96740 |
| Puna Community Medical Center | Pahoa | 808-930-6001 |  | 15-2662 Pahoa Village Road Suite 303-306 Pahoa, HI 96778 |
| Urgent Care of Kona Waimea Urgent Care | Kona Kamuela | 808-327-4357 | 808-885-0660 | 77-311 Sunset Drive Kailua Kona, HI 96740 65-1230 Mamalahoa Highway Suite A10 Kamuela, H… |

### Test 92: HI-QUEST-Integration-Handbook-EN.pdf, page 99

**Kind:** Table cells, columns or rows moved

![test page 92 with red boxes](synthetic_errors/e022606f5b9f.jpg)

**Error 1:** one column was cut into two

Before:

| | |
|---|---|
| Service | Description and limitations |
| Personal Assistance Services – Level I | These services provide help around the house so that you can live independently. The ser… |
| Personal Assistance Services – Level II | These services are when you need help to perform activities of daily living and activiti… |

After:

| | | |
|---|---|---|
| Service |  | Description and limitations |
| Personal Assistance Services | – Level I | These services provide help around the house so that you can live independently. The ser… |
| Personal Assistance Services | – Level II | These services are when you need help to perform activities of daily living and activiti… |

### Test 93: HI-QUEST-Integration-Handbook-IL.pdf, page 61

**Kind:** No stored text, picture only

![test page 93 with red boxes](synthetic_errors/2d01e190e92c.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Test 94: HI-QUEST-Integration-Handbook-IL.pdf, page 104

**Kind:** Table cells, columns or rows moved

![test page 94 with red boxes](synthetic_errors/53540b240113.jpg)

**Error 1:** one column was cut into two

Before:

| | |
|---|---|
| Serbisio | Deskripsion ken limitasion |
| Panangaywan ti Paraaw-awir | Daytoy ket matutokan a panangaywan para iti ubbing a nakapsut gapu ti sakitda. Dagiti se… |
| Serbisio a Community Care Foster Family Home (CCFFH) | Dagitoy a serbisio ramanenna ti personal a taripato, nursing, panagtagibalay, kadawyan a… |
| Serbisio a Community Care Management Agency (CCMA) | Dagitoy ket serbisio ti nayurnos a pannakataripato a mabalin a maalam no agnanaedka iti … |

After:

| | | |
|---|---|---|
| Serbisio |  | Deskripsion ken limitasion |
| Panangaywan ti | Paraaw-awir | Daytoy ket matutokan a panangaywan para iti ubbing a nakapsut gapu ti sakitda. Dagiti se… |
| Serbisio a Community Care Foster | Family Home (CCFFH) | Dagitoy a serbisio ramanenna ti personal a taripato, nursing, panagtagibalay, kadawyan a… |
| Serbisio a Community Care | Management Agency (CCMA) | Dagitoy ket serbisio ti nayurnos a pannakataripato a mabalin a maalam no agnanaedka iti … |

**Error 2:** one column was cut into two

Before:

| | | |
|---|---|---|
| Serbisio |  | Deskripsion ken limitasion |
| Panangaywan ti | Paraaw-awir | Daytoy ket matutokan a panangaywan para iti ubbing a nakapsut gapu ti sakitda. Dagiti se… |
| Serbisio a Community Care Foster | Family Home (CCFFH) | Dagitoy a serbisio ramanenna ti personal a taripato, nursing, panagtagibalay, kadawyan a… |
| Serbisio a Community Care | Management Agency (CCMA) | Dagitoy ket serbisio ti nayurnos a pannakataripato a mabalin a maalam no agnanaedka iti … |

After:

| | | | |
|---|---|---|---|
| Serbisio |  |  | Deskripsion ken limitasion |
| Panangaywan ti |  | Paraaw-awir | Daytoy ket matutokan a panangaywan para iti ubbing a nakapsut gapu ti sakitda. Dagiti se… |
| Serbisio a Community Care Foster | Family | Home (CCFFH) | Dagitoy a serbisio ramanenna ti personal a taripato, nursing, panagtagibalay, kadawyan a… |
| Serbisio a Community Care | Management | Agency (CCMA) | Dagitoy ket serbisio ti nayurnos a pannakataripato a mabalin a maalam no agnanaedka iti … |

### Test 95: LA-Integrated-Health-Services-Handbook-ES.pdf, page 35

**Kind:** Garbled letters

![test page 95 with red boxes](synthetic_errors/3711e2d38607.jpg)

**Error 1:** 92 different words were turned into unreadable signs

Before:

| |
|---|
| ¿Tiene preguntas? Visite myuhc.com/CommunityPlan, o llame a Servicios para Miembros al 1… |

After:

| |
|---|
| ¿����� ���������� ������ ������������������������ � ����� � ��������� ���� �������� �� �… |

### Test 96: ICER_2025_Launch-Price-and-Access-Final-Report_For-Publication.pdf, page 26

**Kind:** Table cells, columns or rows moved

![test page 96 with red boxes](synthetic_errors/7edadcb811f9.jpg)

**Error 1:** two columns were run together

Before:

| | | |
|---|---|---|
|  | List Price Change | Net Price Change |
| 2022 to 2024, n=149 | +25% per year (95% CI: -6% to 67%; p=0.12) | +33% per year (95% CI: -0.5% to 79%; p=0.05) |

After:

| | |
|---|---|
|  | List Price Change Net Price Change |
| 2022 to 2024, n=149 | +25% per year (95% CI: -6% to 67%; p=0.12) +33% per year (95% CI: -0.5% to 79%; p=0.05) |

### Test 97: HI-QUEST-Integration-Handbook-EN.pdf, page 149

**Kind:** Table cells, columns or rows moved

![test page 97 with red boxes](synthetic_errors/f5dc765b5202.jpg)

**Error 1:** one column was cut into two

Before:

| | | | |
|---|---|---|---|
| Urgent Care center | City | Phone | Address |
| The Island of O‘ahu (continued) | \<\< |  |  |
| The Queen’s Island Urgent Care | Ewa/Kapolei | 808-735-0007 | 91-6390 Kapolei Parkway Ewa Beach, HI 96706 |
| The Queen’s Island Urgent Care | Kahala | 808-735-0007 | 1215 Hunakia Street Honolulu, HI 96816 |
| The Queen’s Island Urgent Care | Kakaako | 808-735-0007 | 400 Keawe Street, Suite 100 Honolulu, HI 96813 |
| The Queen’s Island Urgent Care | Kapahulu | 808-735-0007 | 449 Kapahulu Avenue Suite 104 Honolulu, HI 96815 |

After:

| | | | | |
|---|---|---|---|---|
| Urgent Care | center | City | Phone | Address |
| The Island of | O‘ahu (continued) | \<\< |  |  |
| The Queen’s Island | Urgent Care | Ewa/Kapolei | 808-735-0007 | 91-6390 Kapolei Parkway Ewa Beach, HI 96706 |
| The Queen’s Island | Urgent Care | Kahala | 808-735-0007 | 1215 Hunakia Street Honolulu, HI 96816 |
| The Queen’s Island | Urgent Care | Kakaako | 808-735-0007 | 400 Keawe Street, Suite 100 Honolulu, HI 96813 |
| The Queen’s Island | Urgent Care | Kapahulu | 808-735-0007 | 449 Kapahulu Avenue Suite 104 Honolulu, HI 96815 |

### Test 98: TN-MemberHandbook-EN.pdf, page 241

**Kind:** Table cells, columns or rows moved

![test page 98 with red boxes](synthetic_errors/476b82af757c.jpg)

**Error 1:** one column was cut into two

Before:

| | | | |
|---|---|---|---|
| Services | How can it help you | Groups Covered | Limits |
| Specialized Consultation and Training | Help from a professional to assess, plan and teach others to support you, including paid… | Groups 5, 6, and 8 | • Up to \$5,000 per calendar year (January 1 – December 31 each year) • Up to \$10,000 if … |

After:

| | | | | |
|---|---|---|---|---|
| Services | How can it | help you | Groups Covered | Limits |
| Specialized Consultation and Training | Help from a professional to assess, plan and teach others to support you, including paid… | services • Speech therapy • Occupational • therapy • Physical therapy • Nutrition • Orie… | Groups 5, 6, and 8 | • Up to \$5,000 per calendar year (January 1 – December 31 each year) • Up to \$10,000 if … |

### Test 99: MS-CAN-Member-Handbook.pdf, page 37

**Kind:** Table and words

![test page 99 with red boxes](synthetic_errors/6cacf93160a4.jpg)

**Error 1:** two rows were run together

Before:

| | | |
|---|---|---|
| MississippiCAN medical benefits |  |  |
| Doctor Visits and Care | Yes |  |
| Durable Medical Equipment | Yes | Authorization needed for items over \$500 |

After:

| | | |
|---|---|---|
| MississippiCAN medical benefits |  |  |
| Doctor Visits and Care Durable Medical Equipment | Yes Yes | Authorization needed for items over \$500 |

**Error 2:** two rows were run together

Before:

| | | |
|---|---|---|
| MississippiCAN medical benefits |  |  |
| Diabetes Training | Yes |  |
| Dialysis Outpatient Center | Yes |  |

After:

| | | |
|---|---|---|
| MississippiCAN medical benefits |  |  |
| Diabetes Training Dialysis Outpatient Center | Yes Yes |  |

**Error 3:** these words were removed everywhere on the page: 21 Authorization Care Doctor EPSDT Equipment Expanded Services Visits Yes and for items needed over

**Error 4:** this word was written twice each time: \$2,500

### Test 100: LA_Handbook_ES.pdf, page 46

**Kind:** Garbled letters

![test page 100 with red boxes](synthetic_errors/0dbf575d8c93.jpg)

**Error 1:** 47 different words were turned into unreadable signs

Before:

| |
|---|
| preguntas? Visite myuhc.com/CommunityPlan, o llame a Servicios para Miembros al 1-866-67… |

After:

| |
|---|
| ���������� ������ ������������������������ � ����� � ��������� ���� �������� al 1-866-67… |

### Test 101: KS-MemberHandbook.pdf, page 42

**Kind:** Garbled letters

![test page 101 with red boxes](synthetic_errors/e0c0097eabda.jpg)

**Error 1:** 47 different words were turned into unreadable signs

Before:

| |
|---|
| 42 Questions? Visit myuhc.com/CommunityPlan, or call Member Services toll-free at 1-877-… |

After:

| |
|---|
| �� ���������� Visit myuhc.com/CommunityPlan, or ���� ������ Services toll-free at 1-877-… |

### Test 102: ICER_2025_Launch-Price-and-Access-Final-Report_For-Publication.pdf, page 65

**Kind:** Garbled letters

![test page 102 with red boxes](synthetic_errors/5b7836a08336.jpg)

**Error 1:** 68 different words were turned into unreadable signs

Before:

| |
|---|
| Clinical and Economic Review, 2025 Page 51 Launch Price and Access Report Return to Table |

After:

| |
|---|
| �������� ��� Economic Review, 2025 Page 51 Launch Price ��� Access Report ������ to ����� |

### Test 103: MemberBenefitTable.pdf, page 14

**Kind:** Table cells, columns or rows moved

![test page 103 with red boxes](synthetic_errors/68863f987188.jpg)

**Error 1:** two columns were run together

Before:

| | | | | | | | |
|---|---|---|---|---|---|---|---|
| Services | How it can help you | Group 4 | Group 5 | Group 6 | Group 7 | Group 8 | Limits |
| Family Caregiver Education and Training | Help paying for workshops and training that will help family caregivers understand, supp… | ✓ |  |  | ✓ |  | Up to \$500 per calendar year (January 1 – December 31 each year) |
| Family to Family Support | Guidance and support from another parent of a person with disabilities who has experienc… | ✓ |  |  | ✓ |  |  |
| Health Insurance Counseling/Forms Assistance | Training and support to help you understand and use your insurance benefits (including T… | ✓ |  |  | ✓ |  | Up to 15 hours per calendar year (January 1 – December 31 each year) |

After:

| | | | | | | |
|---|---|---|---|---|---|---|
| Services | How it can help you | Group 4 | Group 5 | Group 6 | Group 7 | Group 8 Limits |
| Family Caregiver Education and Training | Help paying for workshops and training that will help family caregivers understand, supp… | ✓ |  |  | ✓ | Up to \$500 per calendar year (January 1 – December 31 each year) |
| Family to Family Support | Guidance and support from another parent of a person with disabilities who has experienc… | ✓ |  |  | ✓ |  |
| Health Insurance Counseling/Forms Assistance | Training and support to help you understand and use your insurance benefits (including T… | ✓ |  |  | ✓ | Up to 15 hours per calendar year (January 1 – December 31 each year) |

**Error 2:** part of a column was moved by one row

Before:

| | | | | | | |
|---|---|---|---|---|---|---|
| Services | How it can help you | Group 4 | Group 5 | Group 6 | Group 7 | Group 8 Limits |
| Family Caregiver Education and Training | Help paying for workshops and training that will help family caregivers understand, supp… | ✓ |  |  | ✓ | Up to \$500 per calendar year (January 1 – December 31 each year) |
| Family to Family Support | Guidance and support from another parent of a person with disabilities who has experienc… | ✓ |  |  | ✓ |  |
| Health Insurance Counseling/Forms Assistance | Training and support to help you understand and use your insurance benefits (including T… | ✓ |  |  | ✓ | Up to 15 hours per calendar year (January 1 – December 31 each year) |

After:

| | | | | | | |
|---|---|---|---|---|---|---|
| Services | How it can help you | Group 4 | Group 5 | Group 6 | Group 7 | Group 8 Limits |
| Family Caregiver Education and Training | Guidance and support from another parent of a person with disabilities who has experienc… | ✓ |  |  | ✓ | Up to \$500 per calendar year (January 1 – December 31 each year) |
| Family to Family Support | Training and support to help you understand and use your insurance benefits (including T… | ✓ |  |  | ✓ |  |
| Health Insurance Counseling/Forms Assistance | Help paying for workshops and training that will help family caregivers understand, supp… | ✓ |  |  | ✓ | Up to 15 hours per calendar year (January 1 – December 31 each year) |

### Test 104: MemberBenefitTable.pdf, page 7

**Kind:** Table cells, columns or rows moved

![test page 104 with red boxes](synthetic_errors/e5e55646a265.jpg)

**Error 1:** one column was cut into two

Before:

| | | | | | | | |
|---|---|---|---|---|---|---|---|
| Service | How it can help you | Group 4 | Group 5 | Group 6 | Group 7 | Group 8 | Limits |
| Personal Assistance | Someone to help with personal care needs or daily living activities in your home, at wor… |  | ✓ | ✓ |  |  | Up to 215 hours per month |

After:

| | | | | | | | | |
|---|---|---|---|---|---|---|---|---|
| Service | How it can help you | Group | 4 | Group 5 | Group 6 | Group 7 | Group 8 | Limits |
| Personal Assistance | Someone to help with personal care needs or daily living activities in your home, at wor… |  |  | ✓ | ✓ |  |  | Up to 215 hours per month |

**Error 2:** two columns were run together

Before:

| | | | | | | | | |
|---|---|---|---|---|---|---|---|---|
| Service | How it can help you | Group | 4 | Group 5 | Group 6 | Group 7 | Group 8 | Limits |
| Personal Assistance | Someone to help with personal care needs or daily living activities in your home, at wor… |  |  | ✓ | ✓ |  |  | Up to 215 hours per month |

After:

| | | | | | | | |
|---|---|---|---|---|---|---|---|
| Service | How it can help you | Group | 4 | Group 5 Group 6 | Group 7 | Group 8 | Limits |
| Personal Assistance | Someone to help with personal care needs or daily living activities in your home, at wor… |  |  | ✓ ✓ |  |  | Up to 215 hours per month |

2 changed cells could not be placed on the picture, so they have no box.

### Test 105: HI-QUEST-Integration-Handbook-EN.pdf, page 148

**Kind:** No stored text, picture only

![test page 105 with red boxes](synthetic_errors/08b2c3fb119a.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Test 106: MemberBenefitTable.pdf, page 3

**Kind:** Table cells, columns or rows moved

![test page 106 with red boxes](synthetic_errors/27d426ac027d.jpg)

**Error 1:** one column was cut into two

Before:

| | | | | | | | |
|---|---|---|---|---|---|---|---|
| Service | How it can help you | Group 4 | Group 5 | Group 6 | Group 7 | Group 8 | Limits |
| Job Development or Self-Employment Plan | Someone to help you write a plan to get a job (or start your own business) | ✓ | ✓ | ✓ | ✓ | ✓ | • No more than once every 3 years and only if you’re not employed or getting other emplo… |
| Job Development or Self-Employment Start-Up | Someone to help you carry out your plan to get a job (or start your own business) | ✓ | ✓ | ✓ | ✓ | ✓ | No more than once a year (at least 365 days between services) and only if you’re not emp… |
| Job Coaching | A job coach to support you when you start your job until you can do the job by yourself … | ✓ | ✓ | ✓ | ✓ | ✓ | Max 40 hours per week; up to 50 hours per week if employed at least 30 hours in individu… |
| Job Coaching for Self-Employment | A job coach to support you when you start your business until you run the business by yo… | ✓ | ✓ | ✓ | ✓ | ✓ | Max 40 hours per week; up to 50 hours per week if employed at least 30 hours in individu… |
| Co-Worker Supports | Paying a co-worker to help you on your job instead of a job coach | ✓ | ✓ | ✓ | ✓ | ✓ | Max 40 hours per week; 50 hours per week if employed at least 30 hours in individual int… |

After:

| | | | | | | | | |
|---|---|---|---|---|---|---|---|---|
| Service | How it can help you | Group 4 | Group 5 | Group 6 | Group | 7 | Group 8 | Limits |
| Job Development or Self-Employment Plan | Someone to help you write a plan to get a job (or start your own business) | ✓ | ✓ | ✓ |  | ✓ | ✓ | • No more than once every 3 years and only if you’re not employed or getting other emplo… |
| Job Development or Self-Employment Start-Up | Someone to help you carry out your plan to get a job (or start your own business) | ✓ | ✓ | ✓ |  | ✓ | ✓ | No more than once a year (at least 365 days between services) and only if you’re not emp… |
| Job Coaching | A job coach to support you when you start your job until you can do the job by yourself … | ✓ | ✓ | ✓ |  | ✓ | ✓ | Max 40 hours per week; up to 50 hours per week if employed at least 30 hours in individu… |
| Job Coaching for Self-Employment | A job coach to support you when you start your business until you run the business by yo… | ✓ | ✓ | ✓ |  | ✓ | ✓ | Max 40 hours per week; up to 50 hours per week if employed at least 30 hours in individu… |
| Co-Worker Supports | Paying a co-worker to help you on your job instead of a job coach | ✓ | ✓ | ✓ |  | ✓ | ✓ | Max 40 hours per week; 50 hours per week if employed at least 30 hours in individual int… |

6 changed cells could not be placed on the picture, so they have no box.

### Test 107: MS-CAN-Member-Handbook.pdf, page 38

**Kind:** Words missing or doubled

![test page 107 with red boxes](synthetic_errors/2718c815f1a7.jpg)

**Error 1:** these words were removed everywhere on the page: 21 Adults Aids Benefit Covered Family Health Hearing Home Limitations Planning Services Yes and benefits implants limited

### Test 108: FL-OTC-Benefit-Catalog-ES.pdf, page 38

**Kind:** Table cells, columns or rows moved

![test page 108 with red boxes](synthetic_errors/99f746cab992.jpg)

**Error 1:** two cells were swapped

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| V115 ‡ | 300260 | SUPER COMPLEJO B CON VITAMINA C EN COMPRIMIDOS | 300 CT | \$31 |
| VITAMINA C |  |  |  |  |

After:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| V115 ‡ | 300260 | SUPER COMPLEJO B CON VITAMINA C EN COMPRIMIDOS | 300 CT |  |
| VITAMINA C |  |  |  | \$31 |

**Error 2:** two rows were run together

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| V115 ‡ | 300260 | SUPER COMPLEJO B CON VITAMINA C EN COMPRIMIDOS | 300 CT |  |
| VITAMINA C |  |  |  | \$31 |

After:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| V115 ‡ VITAMINA C | 300260 | SUPER COMPLEJO B CON VITAMINA C EN COMPRIMIDOS | 300 CT | \$31 |

### Test 109: HI-QUEST-Integration-Handbook-IL.pdf, page 155

**Kind:** Table cells, columns or rows moved

![test page 109 with red boxes](synthetic_errors/461f59fcf980.jpg)

**Error 1:** two cells were swapped

Before:

| | | | |
|---|---|---|---|
| Pasilidad ti emerhensia | Siudad | Telepono | Address |
| Wilcox Memorial Hospital | Lihu‘e | 808-245-1100 | 3-3420 Kuhio Highway Lihu‘e, HI 96766 |
| Isla ti Lana‘i |  |  |  |

After:

| | | | |
|---|---|---|---|
| Pasilidad ti emerhensia | Siudad | Telepono | Address |
| Isla ti Lana‘i | Lihu‘e | 808-245-1100 | 3-3420 Kuhio Highway Lihu‘e, HI 96766 |
| Wilcox Memorial Hospital |  |  |  |

**Error 2:** two columns were run together

Before:

| | | | |
|---|---|---|---|
| Pasilidad ti emerhensia | Siudad | Telepono | Address |
| Isla ti Hawai‘i (tuloyna) |  |  |  |
| Kohala Hospital | Kapaau | 808-889-6211 | 54-383 Hospital Road Kapaau, HI 96755 |
| Kona Community Hospital | Kealakekua | 808-322-9311 | 79-1019 Haukapila Street Kealakekua, HI 96750 |
| North Hawai‘i Community Hospital | Kamuela | 808-885-4444 | 67-1125 Mamalahoa Highway 67 Kamuela, HI 96743 |
| Isla ti Kaua‘i |  |  |  |

After:

| | | |
|---|---|---|
| Pasilidad ti emerhensia Siudad | Telepono | Address |
| Isla ti Hawai‘i (tuloyna) |  |  |
| Kohala Hospital Kapaau | 808-889-6211 | 54-383 Hospital Road Kapaau, HI 96755 |
| Kona Community Hospital Kealakekua | 808-322-9311 | 79-1019 Haukapila Street Kealakekua, HI 96750 |
| North Hawai‘i Community Hospital Kamuela | 808-885-4444 | 67-1125 Mamalahoa Highway 67 Kamuela, HI 96743 |
| Isla ti Kaua‘i |  |  |

**Error 3:** two rows were run together

Before:

| | | |
|---|---|---|
| Pasilidad ti emerhensia Siudad | Telepono | Address |
| Isla ti Kaua‘i |  |  |
| Samuel Mahelona Memorial Hospital Kapa‘a | 808-822-4961 | 4800 Kawaihau Road Kapa‘a, HI 96746 |

After:

| | | |
|---|---|---|
| Pasilidad ti emerhensia Siudad | Telepono | Address |
| Isla ti Kaua‘i Samuel Mahelona Memorial Hospital Kapa‘a | 808-822-4961 | 4800 Kawaihau Road Kapa‘a, HI 96746 |

### Test 110: Aligning-the-Worksite-to-Focus-on-Health-Flier.pdf, page 1

**Kind:** Table cells, columns or rows moved

![test page 110 with red boxes](synthetic_errors/50ffba0a3f98.jpg)

**Error 1:** one column was cut into two

Before:

| | | | |
|---|---|---|---|
| Move | Eat | Feel | Care |
| Walk-and-Talk meetings | Healthier cooking demonstrations | Mindfulness sessions | Telehealth office (for Virtual Visits) |
| Onsite walking trails mapped | Healthier vending/cafeteria options | Quiet/relaxation rooms | Onsite biometric screenings and flu shots |
| Onsite fitness equipment and/or virtual classes | Fruit sampling day | 5-Minute stretching breaks | Wellness champion network |
| Treadmill conference rooms | Onsite gardens | Paid time off for volunteer work | Tobacco-free worksite |
| Stand up desks | Free onsite salad bar | Behavioral health counseling | Financial wellbeing programs |

After:

| | | | | |
|---|---|---|---|---|
|  | Move | Eat | Feel | Care |
| Walk-and-Talk | meetings | Healthier cooking demonstrations | Mindfulness sessions | Telehealth office (for Virtual Visits) |
| Onsite walking | trails mapped | Healthier vending/cafeteria options | Quiet/relaxation rooms | Onsite biometric screenings and flu shots |
| Onsite fitness equipment | and/or virtual classes | Fruit sampling day | 5-Minute stretching breaks | Wellness champion network |
| Treadmill | conference rooms | Onsite gardens | Paid time off for volunteer work | Tobacco-free worksite |
| Stand | up desks | Free onsite salad bar | Behavioral health counseling | Financial wellbeing programs |

**Error 2:** two columns were run together

Before:

| | | | | |
|---|---|---|---|---|
|  | Move | Eat | Feel | Care |
| Walk-and-Talk | meetings | Healthier cooking demonstrations | Mindfulness sessions | Telehealth office (for Virtual Visits) |
| Onsite walking | trails mapped | Healthier vending/cafeteria options | Quiet/relaxation rooms | Onsite biometric screenings and flu shots |
| Onsite fitness equipment | and/or virtual classes | Fruit sampling day | 5-Minute stretching breaks | Wellness champion network |
| Treadmill | conference rooms | Onsite gardens | Paid time off for volunteer work | Tobacco-free worksite |
| Stand | up desks | Free onsite salad bar | Behavioral health counseling | Financial wellbeing programs |

After:

| | | | |
|---|---|---|---|
| Move | Eat | Feel | Care |
| Walk-and-Talk meetings | Healthier cooking demonstrations | Mindfulness sessions | Telehealth office (for Virtual Visits) |
| Onsite walking trails mapped | Healthier vending/cafeteria options | Quiet/relaxation rooms | Onsite biometric screenings and flu shots |
| Onsite fitness equipment and/or virtual classes | Fruit sampling day | 5-Minute stretching breaks | Wellness champion network |
| Treadmill conference rooms | Onsite gardens | Paid time off for volunteer work | Tobacco-free worksite |
| Stand up desks | Free onsite salad bar | Behavioral health counseling | Financial wellbeing programs |

### Test 111: NJ-MemberHandbook-En.pdf, page 25

**Kind:** Table cells, columns or rows moved

![test page 111 with red boxes](synthetic_errors/f9f908e30ce0.jpg)

**Error 1:** part of a column was moved by one row

Before:

| | |
|---|---|
| How long it should take to see your PCP or dentist: | \<\< |
| Specialist Referrals | Within 4 weeks or less |
| Urgent Specialty Care | Within 24 hours of referral |
| Baseline Physicals (for adults) | Within 180 calendar days of initial enrollment |
| Baseline Physicals (for children under 21 and adult DDD clients) | Within 90 days of initial enrollment, or for children as required by EPSDT (well-child) … |
| Lab and Radiology Results | Within 24 hours in urgent or emergent cases. Within 10 business days for non-urgent or n… |

After:

| | |
|---|---|
| How long it should take to see your PCP or dentist: | \<\< |
| Specialist Referrals | Within 24 hours of referral |
| Urgent Specialty Care | Within 180 calendar days of initial enrollment |
| Baseline Physicals (for adults) | Within 90 days of initial enrollment, or for children as required by EPSDT (well-child) … |
| Baseline Physicals (for children under 21 and adult DDD clients) | Within 24 hours in urgent or emergent cases. Within 10 business days for non-urgent or n… |
| Lab and Radiology Results | Three weeks for routine appointments; 48 hours for urgent care. |

**Error 2:** the table was turned into loose lines of text

Before:

| | |
|---|---|
| How long it should take to see your PCP or dentist: | \<\< |
| Emergency Care | Immediately |
| Urgent Care (conditions that are not life-threatening) | Within 24 hours |
| Symptomatic Acute Care (you don’t feel well, but aren’t in danger) | Within 72 hours |
| Routine Care (preventive care like an annual exam or a checkup on medications) | Within 28 days |
| Specialist Referrals | Within 24 hours of referral |

After:

| |
|---|
| How long it should take to see your PCP or dentist: |
| Emergency Care Immediately |
| Urgent Care (conditions that are not life-threatening) Within 24 hours |
| Symptomatic Acute Care (you don’t feel well, but aren’t in danger) Within 72 hours |
| Routine Care (preventive care like an annual exam or a checkup on medications) Within 28… |
| Specialist Referrals Within 24 hours of referral |

### Test 112: FL-OTC-Benefit-Catalog-ES.pdf, page 10

**Kind:** Table cells, columns or rows moved

![test page 112 with red boxes](synthetic_errors/68f450e5c34b.jpg)

**Error 1:** one column was cut into two

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| ACNÉ |  |  |  |  |
| A1 | 446761 | LIMPIADOR PARA EL CONTROL DEL ACNÉ | 8 OZ | \$16 |
| A2 | 428504 | GEL PARA EL TRATAMIENTO DEL ACNÉ | 1 OZ | \$6 |
| A3 ℂ | 707494 | CERAVE LIMPIADOR PARA EL CONTROL DEL ACNÉ | 16 OZ | \$23 |
| A4 | 283276 | CERAVE SERUM FACIAL REJUVENECEDOR CON RETINOL | 1 OZ | \$25 |

After:

| | | | | | |
|---|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN |  | TAMAÑO | PRECIO |
| ACNÉ |  |  |  |  |  |
| A1 | 446761 | LIMPIADOR PARA EL CONTROL DEL ACNÉ | 8 | OZ | \$16 |
| A2 | 428504 | GEL PARA EL TRATAMIENTO DEL ACNÉ | 1 | OZ | \$6 |
| A3 ℂ | 707494 | CERAVE LIMPIADOR PARA EL CONTROL DEL ACNÉ | 16 | OZ | \$23 |
| A4 | 283276 | CERAVE SERUM FACIAL REJUVENECEDOR CON RETINOL | 1 | OZ | \$25 |

**Error 2:** the table was turned into loose lines of text

Before:

| | | | | | |
|---|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN |  | TAMAÑO | PRECIO |
| ACNÉ |  |  |  |  |  |
| A1 | 446761 | LIMPIADOR PARA EL CONTROL DEL ACNÉ | 8 | OZ | \$16 |
| A2 | 428504 | GEL PARA EL TRATAMIENTO DEL ACNÉ | 1 | OZ | \$6 |
| A3 ℂ | 707494 | CERAVE LIMPIADOR PARA EL CONTROL DEL ACNÉ | 16 | OZ | \$23 |
| A4 | 283276 | CERAVE SERUM FACIAL REJUVENECEDOR CON RETINOL | 1 | OZ | \$25 |

After:

| |
|---|
| UPC SKU DESCRIPCIÓN TAMAÑO PRECIO |
| ACNÉ |
| A1 446761 LIMPIADOR PARA EL CONTROL DEL ACNÉ 8 OZ \$16 |
| A2 428504 GEL PARA EL TRATAMIENTO DEL ACNÉ 1 OZ \$6 |
| A3 ℂ 707494 CERAVE LIMPIADOR PARA EL CONTROL DEL ACNÉ 16 OZ \$23 |
| A4 283276 CERAVE SERUM FACIAL REJUVENECEDOR CON RETINOL 1 OZ \$25 |

### Test 113: TN-MemberHandbook-EN.pdf, page 35

**Kind:** Garbled letters

![test page 113 with red boxes](synthetic_errors/52fe679eee61.jpg)

**Error 1:** 36 different words were turned into unreadable signs

Before:

| |
|---|
| MEMBER HANDBOOK 2026 35 does not meet institutional level of care but is at risk |

After:

| |
|---|
| ������ HANDBOOK 2026 �� does not meet ������������� ����� of care but is at risk |

### Test 114: TN-MemberHandbook-EN.pdf, page 237

**Kind:** Garbled letters

![test page 114 with red boxes](synthetic_errors/fc795fa366f0.jpg)

**Error 1:** 74 different words were turned into unreadable signs

Before:

| |
|---|
| TENNCARE MEMBER HANDBOOK 2026 237 Family Caregiving Supports Family Caregiving Supports … |

After:

| |
|---|
| �������� ������ HANDBOOK 2026 ��� ������ Caregiving �������� ������ Caregiving �������� … |

### Test 115: MemberBenefitTable.pdf, page 8

**Kind:** Table cells, columns or rows moved

![test page 115 with red boxes](synthetic_errors/2e6a262a1289.jpg)

**Error 1:** one column was cut into two

Before:

| | | | | | | | |
|---|---|---|---|---|---|---|---|
| Service | How it can help you | Group 4 | Group 5 | Group 6 | Group 7 | Group 8 | Limits |
| Assistive Technology, Adaptive Equipment and Supplies | Certain items that help you do things more independently in your home or community. This… | ✓ | ✓ | ✓ | ✓ | ✓ | Up to \$5,000 per calendar year combined with Enabling Technology (January 1 – December 3… |
| Enabling Technology | Sensors, smart devices, environmental controls, remote supports, and other technologies … | ✓ | ✓ | ✓ | ✓ | ✓ | Up to \$5,000 per calendar year combined with Assistive Technology, Adaptive Equipment an… |
| Minor Home Modifications | Certain changes to your home that will help you get around easier and safer in your home… | ✓ | ✓ | ✓ | ✓ | ✓ | Up to \$6,000 per project; \$10,000 per calendar year; and \$20,000 per lifetime |

After:

| | | | | | | | | |
|---|---|---|---|---|---|---|---|---|
| Service |  | How it can help you | Group 4 | Group 5 | Group 6 | Group 7 | Group 8 | Limits |
| Assistive Technology, Adaptive | Equipment and Supplies | Certain items that help you do things more independently in your home or community. This… | ✓ | ✓ | ✓ | ✓ | ✓ | Up to \$5,000 per calendar year combined with Enabling Technology (January 1 – December 3… |
| Enabling | Technology | Sensors, smart devices, environmental controls, remote supports, and other technologies … | ✓ | ✓ | ✓ | ✓ | ✓ | Up to \$5,000 per calendar year combined with Assistive Technology, Adaptive Equipment an… |
| Minor Home | Modifications | Certain changes to your home that will help you get around easier and safer in your home… | ✓ | ✓ | ✓ | ✓ | ✓ | Up to \$6,000 per project; \$10,000 per calendar year; and \$20,000 per lifetime |

**Error 2:** one column was cut into two

Before:

| | | | | | | | | |
|---|---|---|---|---|---|---|---|---|
| Service |  | How it can help you | Group 4 | Group 5 | Group 6 | Group 7 | Group 8 | Limits |
| Assistive Technology, Adaptive | Equipment and Supplies | Certain items that help you do things more independently in your home or community. This… | ✓ | ✓ | ✓ | ✓ | ✓ | Up to \$5,000 per calendar year combined with Enabling Technology (January 1 – December 3… |
| Enabling | Technology | Sensors, smart devices, environmental controls, remote supports, and other technologies … | ✓ | ✓ | ✓ | ✓ | ✓ | Up to \$5,000 per calendar year combined with Assistive Technology, Adaptive Equipment an… |
| Minor Home | Modifications | Certain changes to your home that will help you get around easier and safer in your home… | ✓ | ✓ | ✓ | ✓ | ✓ | Up to \$6,000 per project; \$10,000 per calendar year; and \$20,000 per lifetime |

After:

| | | | | | | | | | |
|---|---|---|---|---|---|---|---|---|---|
| Service |  | How it can help you | Group 4 | Group | 5 | Group 6 | Group 7 | Group 8 | Limits |
| Assistive Technology, Adaptive | Equipment and Supplies | Certain items that help you do things more independently in your home or community. This… | ✓ |  | ✓ | ✓ | ✓ | ✓ | Up to \$5,000 per calendar year combined with Enabling Technology (January 1 – December 3… |
| Enabling | Technology | Sensors, smart devices, environmental controls, remote supports, and other technologies … | ✓ |  | ✓ | ✓ | ✓ | ✓ | Up to \$5,000 per calendar year combined with Assistive Technology, Adaptive Equipment an… |
| Minor Home | Modifications | Certain changes to your home that will help you get around easier and safer in your home… | ✓ |  | ✓ | ✓ | ✓ | ✓ | Up to \$6,000 per project; \$10,000 per calendar year; and \$20,000 per lifetime |

3 changed cells could not be placed on the picture, so they have no box.

### Test 116: FL-OTC-Benefit-Catalog.pdf, page 30

**Kind:** Table cells, columns or rows moved

![test page 116 with red boxes](synthetic_errors/e9f6bbfde2be.jpg)

**Error 1:** two cells were swapped

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPTION | SIZE | PRICE |
| O33 | 767370 | GUM PROXABRUSH WIDE | 15 CT | \$8 |
| O34 | 377971 | INTERDENTAL PICKS ADVANCED SUPER SOFT | 60 CT | \$6 |

After:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPTION | SIZE | PRICE |
| O33 | 377971 | GUM PROXABRUSH WIDE | 15 CT | \$8 |
| O34 | 767370 | INTERDENTAL PICKS ADVANCED SUPER SOFT | 60 CT | \$6 |

### Test 117: ICER_2025_Launch-Price-and-Access-Final-Report_For-Publication.pdf, page 47

**Kind:** Table and words

![test page 117 with red boxes](synthetic_errors/38d6f6da7d22.jpg)

**Error 1:** part of a column was moved by one row

Before:

| | | | | |
|---|---|---|---|---|
| Drug Name | Condition | Approval Date | Total Commercial Written Prescriptions | Total Commercial New-to-Brand Dispensed |
| Rezdiffra | MASH | 3/14/2024 | 6,679 | 1,158 |
| Iqirvo | Primary biliary cholangitis | 6/10/2024 | 730 | 164 |
| Sofdra | Primary axillary hyperhidrosis | 6/18/2024 | 1,682 | 676 |
| Ohtuvayre | COPD | 6/26/2024 | 715 | 124 |
| Voranigo | Brain cancer | 8/6/2024 | 1,285 | 189 |

After:

| | | | | |
|---|---|---|---|---|
| Drug Name | Condition | Approval Date | Total Commercial Written Prescriptions | Total Commercial New-to-Brand Dispensed |
| Rezdiffra | MASH | 3/14/2024 | 6,679 | 164 |
| Iqirvo | Primary biliary cholangitis | 6/10/2024 | 730 | 676 |
| Sofdra | Primary axillary hyperhidrosis | 6/18/2024 | 1,682 | 124 |
| Ohtuvayre | COPD | 6/26/2024 | 715 | 189 |
| Voranigo | Brain cancer | 8/6/2024 | 1,285 | 37 |

**Error 2:** the table was turned into loose lines of text

Before:

| | | | | |
|---|---|---|---|---|
| Drug Name | Condition | Approval Date | Total Commercial Written Prescriptions | Total Commercial New-to-Brand Dispensed |
| Rezdiffra | MASH | 3/14/2024 | 6,679 | 164 |
| Iqirvo | Primary biliary cholangitis | 6/10/2024 | 730 | 676 |
| Sofdra | Primary axillary hyperhidrosis | 6/18/2024 | 1,682 | 124 |
| Ohtuvayre | COPD | 6/26/2024 | 715 | 189 |
| Voranigo | Brain cancer | 8/6/2024 | 1,285 | 37 |

After:

| |
|---|
| Drug Name Condition Approval Date Total Commercial Written Prescriptions Total Commercia… |
| Rezdiffra MASH 3/14/2024 6,679 164 |
| Iqirvo Primary biliary cholangitis 6/10/2024 730 676 |
| Sofdra Primary axillary hyperhidrosis 6/18/2024 1,682 124 |
| Ohtuvayre COPD 6/26/2024 715 189 |
| Voranigo Brain cancer 8/6/2024 1,285 37 |

**Error 3:** these words were removed everywhere on the page: (Q1 2025 Analytics Authorization Claims Commercial Condition Data) Database Drug IQVIA Name New- Pharmacy Prescriptions Total Written for in the to-Brand

**Error 4:** this word was written twice each time: Niemann-Pick

1 changed cell could not be placed on the picture, so it has no box.

### Test 118: TN-MemberHandbook-EN.pdf, page 244

**Kind:** Table and words

![test page 118 with red boxes](synthetic_errors/3f31d2a05ed7.jpg)

**Error 1:** two columns were run together

Before:

| | | | | | |
|---|---|---|---|---|---|
| Service | How it can help you | Katie Beckett Part A | Medicaid Diversion Part B | Continued Eligibility Part C | Limits |
|  | provider agency to give your child’s respite in your home. |  |  |  | 31 each year). You have to pick one. You can only get hourly respite in Consumer Directi… |
| Supportive Home Care | Someone to help with your child’s personal care needs or daily living activities in your… | ✓ | ✓ |  |  |
| Assistive Technology, Adaptive Equipment and Supplies | Certain items that help your child do things more independently in your home or communit… | ✓ | ✓ |  | Up to \$5,000 per calendar year (January 1 – December 31 each year) |
| Minor Home Modifications | Certain changes to your home that will help your child get around easier and safer in yo… | ✓ | ✓ |  | Up to \$6,000 per project; \$10,000 per calendar year; and \$20,000 per lifetime |
| Vehicle Modifications | Certain changes to your vehicle that will help you transport your child easier | ✓ | ✓ |  | Up to \$10,000 per calendar |

After:

| | | | | |
|---|---|---|---|---|
| Service | How it can help you | Katie Beckett Part A | Medicaid Diversion Part B Continued Eligibility Part C | Limits |
|  | provider agency to give your child’s respite in your home. |  |  | 31 each year). You have to pick one. You can only get hourly respite in Consumer Directi… |
| Supportive Home Care | Someone to help with your child’s personal care needs or daily living activities in your… | ✓ | ✓ |  |
| Assistive Technology, Adaptive Equipment and Supplies | Certain items that help your child do things more independently in your home or communit… | ✓ | ✓ | Up to \$5,000 per calendar year (January 1 – December 31 each year) |
| Minor Home Modifications | Certain changes to your home that will help your child get around easier and safer in yo… | ✓ | ✓ | Up to \$6,000 per project; \$10,000 per calendar year; and \$20,000 per lifetime |
| Vehicle Modifications | Certain changes to your vehicle that will help you transport your child easier | ✓ | ✓ | Up to \$10,000 per calendar |

**Error 2:** two rows were run together

Before:

| | | | | |
|---|---|---|---|---|
| Service | How it can help you | Katie Beckett Part A | Medicaid Diversion Part B Continued Eligibility Part C | Limits |
| Minor Home Modifications | Certain changes to your home that will help your child get around easier and safer in yo… | ✓ | ✓ | Up to \$6,000 per project; \$10,000 per calendar year; and \$20,000 per lifetime |
| Vehicle Modifications | Certain changes to your vehicle that will help you transport your child easier | ✓ | ✓ | Up to \$10,000 per calendar |

After:

| | | | | |
|---|---|---|---|---|
| Service | How it can help you | Katie Beckett Part A | Medicaid Diversion Part B Continued Eligibility Part C | Limits |
| Minor Home Modifications Vehicle Modifications | Certain changes to your home that will help your child get around easier and safer in yo… | ✓ ✓ | ✓ ✓ | Up to \$6,000 per project; \$10,000 per calendar year; and \$20,000 per lifetime Up to \$10,… |

**Error 3:** part of a column was moved by one row

Before:

| | | | | |
|---|---|---|---|---|
| Service | How it can help you | Katie Beckett Part A | Medicaid Diversion Part B Continued Eligibility Part C | Limits |
|  | provider agency to give your child’s respite in your home. |  |  | 31 each year). You have to pick one. You can only get hourly respite in Consumer Directi… |
| Supportive Home Care | Someone to help with your child’s personal care needs or daily living activities in your… | ✓ | ✓ |  |
| Assistive Technology, Adaptive Equipment and Supplies | Certain items that help your child do things more independently in your home or communit… | ✓ | ✓ | Up to \$5,000 per calendar year (January 1 – December 31 each year) |
| Minor Home Modifications Vehicle Modifications | Certain changes to your home that will help your child get around easier and safer in yo… | ✓ ✓ | ✓ ✓ | Up to \$6,000 per project; \$10,000 per calendar year; and \$20,000 per lifetime Up to \$10,… |

After:

| | | | | |
|---|---|---|---|---|
| Service | How it can help you | Katie Beckett Part A | Medicaid Diversion Part B Continued Eligibility Part C | Limits |
| Supportive Home Care | provider agency to give your child’s respite in your home. |  |  | 31 each year). You have to pick one. You can only get hourly respite in Consumer Directi… |
| Assistive Technology, Adaptive Equipment and Supplies | Someone to help with your child’s personal care needs or daily living activities in your… | ✓ | ✓ |  |
| Minor Home Modifications Vehicle Modifications | Certain items that help your child do things more independently in your home or communit… | ✓ | ✓ | Up to \$5,000 per calendar year (January 1 – December 31 each year) |
|  | Certain changes to your home that will help your child get around easier and safer in yo… | ✓ ✓ | ✓ ✓ | Up to \$6,000 per project; \$10,000 per calendar year; and \$20,000 per lifetime Up to \$10,… |

**Error 4:** these words were removed everywhere on the page: C Continued Eligibility Limits Part agency provider to

**Error 5:** this word was written twice each time: TENNCARE

8 changed cells could not be placed on the picture, so they have no box.

### Test 119: NY_EP_Subscriber_Contract_3_ES_2026.pdf, page 129

**Kind:** Table cells, columns or rows moved

![test page 119 with red boxes](synthetic_errors/18fbb3acb6b0.jpg)

**Error 1:** two cells were swapped

Before:

| | |
|---|---|
| Costo compartido | Plan Essential 3 |
| Pruebas de detección de cáncer de mama | \$25 por año calendario 1 examen de detección del cáncer de mama para mujeres de entre 50… |
| Vacuna contra la gripe | \$15 por año calendario |

After:

| | |
|---|---|
| Costo compartido | Plan Essential 3 |
| Vacuna contra la gripe | \$25 por año calendario 1 examen de detección del cáncer de mama para mujeres de entre 50… |
| Pruebas de detección de cáncer de mama | \$15 por año calendario |

### Test 120: FL-OTC-Benefit-Catalog-ES.pdf, page 18

**Kind:** Words missing or doubled

![test page 120 with red boxes](synthetic_errors/1e99da22327a.jpg)

**Error 1:** these words were removed everywhere on the page: \$19 160 50 ALIVIO CT D89 DE EXTRA FIBRA FUERZA GAS MÁXIMA PARA POTENCIA SABOR

**Error 2:** this word was written twice each time: \$5

### Test 121: Sample-Medical-Policy-MD-UHCMA-Core-Essential-2026.pdf, page 173

**Kind:** Words missing or doubled

![test page 121 with red boxes](synthetic_errors/b42238cf6827.jpg)

**Error 1:** these words were removed everywhere on the page: Activity a activity. because factor give health it related to track want you

**Error 2:** this word was written twice each time: rewards

### Test 122: NY_EP_Subscriber_Contract_1_ES_2026.pdf, page 133

**Kind:** Table cells, columns or rows moved

![test page 122 with red boxes](synthetic_errors/88978dc4ea17.jpg)

**Error 1:** two rows were run together

Before:

| | |
|---|---|
| Costo compartido | Essential Plan 1 |
| Control de la presión arterial alta | \$20 por año calendario Presión arterial por debajo de 140/90 en el consultorio del médico |
| Prueba de detección del cáncer de cuello uterino (de 21 a 64 años) | \$25 por año calendario |

After:

| | |
|---|---|
| Costo compartido | Essential Plan 1 |
| Control de la presión arterial alta Prueba de detección del cáncer de cuello uterino (de… | \$20 por año calendario Presión arterial por debajo de 140/90 en el consultorio del médic… |

### Test 123: MemberBenefitTable.pdf, page 17

**Kind:** Table cells, columns or rows moved

![test page 123 with red boxes](synthetic_errors/3727760b8c44.jpg)

**Error 1:** two cells were swapped

Before:

| | | | | | | | |
|---|---|---|---|---|---|---|---|
| Service | How it can help you | Group 4 | Group 5 | Group 6 | Group 7 | Group 8 | Limits |
| Intensive Behavioral Family Centered Treatment, Stabilization and Supports (IBFCTSS) | Combines mental health treatment and other home-based supports in a family-centered way.… |  |  |  | ✓ |  |  |
| Intensive Behavioral Community Transition and Stabilization Services (IBCTSS) | Combines short-term 24/7 residential services with mental health treatment and supports … |  |  |  |  | ✓ |  |

After:

| | | | | | | | |
|---|---|---|---|---|---|---|---|
| Service | How it can help you | Group 4 | Group 5 | Group 6 | Group 7 | Group 8 | Limits |
| Intensive Behavioral Family Centered Treatment, Stabilization and Supports (IBFCTSS) | Combines mental health treatment and other home-based supports in a family-centered way.… |  |  |  |  |  |  |
| Intensive Behavioral Community Transition and Stabilization Services (IBCTSS) | Combines short-term 24/7 residential services with mental health treatment and supports … |  |  |  | ✓ | ✓ |  |

1 changed cell could not be placed on the picture, so it has no box.

### Test 124: FL-OTC-Benefit-Catalog-ES.pdf, page 33

**Kind:** Table cells, columns or rows moved

![test page 124 with red boxes](synthetic_errors/83b899691721.jpg)

**Error 1:** the table was turned into loose lines of text

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| ANALGÉSICOS DE ESPALDA/ PIERNAS | \<\< | \<\< |  |  |
| P34 | 389200 | NERVIVE TABLETAS PARA ALIVIAR LOS NERVIOS | 30 CT | \$28 |
| GEL ANALGÉSICO | \<\< |  |  |  |
| P39 | 441099 | GEL ANALGÉSICO | 3.5 OZ | \$15 |
| DOLOR DE CABEZA/ MIGRAÑA | \<\< | \<\< |  |  |

After:

| |
|---|
| UPC SKU DESCRIPCIÓN TAMAÑO PRECIO |
| ANALGÉSICOS DE ESPALDA/ PIERNAS |
| P34 389200 NERVIVE TABLETAS PARA ALIVIAR LOS NERVIOS 30 CT \$28 |
| GEL ANALGÉSICO |
| P39 441099 GEL ANALGÉSICO 3.5 OZ \$15 |
| DOLOR DE CABEZA/ MIGRAÑA |

### Test 125: KS_Disease_Specific_Guidelines_grid_2014.pdf, page 12

**Kind:** Table cells, columns or rows moved

![test page 125 with red boxes](synthetic_errors/f45448e907f2.jpg)

**Error 1:** two cells were swapped

Before:

| | | | | | |
|---|---|---|---|---|---|
| Topic | Name of Guideline | Organization/Web Address | Summary of Changes from Previous Version | Medical Technology Assessment Committee Approval Status | National Medical Care Management Committee Approval Status |
| Neonatal Resource Services Clinical Guidelines | • Apnea and Bradycardia • Discharge Planning • Feeding the Neonate • Inhaled Nitric Oxid… |  | Approval requested by OptumHealth | Approved May 2014 | Approved May 2014 |
| Obesity | American Academy of Pediatrics (AAP) Obesity Portal | American Academy of Pediatrics Institute for Healthy Childhood Weight http://ihcw.aap.or… | 04/10/14: No content change from previous version. Approval requested by Community and S… | Approved May 2014 | Approved May 2014 |

After:

| | | | | | |
|---|---|---|---|---|---|
| Topic | Name of Guideline | Organization/Web Address | Summary of Changes from Previous Version | Medical Technology Assessment Committee Approval Status | National Medical Care Management Committee Approval Status |
| Neonatal Resource Services Clinical Guidelines | • Apnea and Bradycardia • Discharge Planning • Feeding the Neonate • Inhaled Nitric Oxid… |  | 04/10/14: No content change from previous version. Approval requested by Community and S… | Approved May 2014 | Approved May 2014 |
| Obesity | American Academy of Pediatrics (AAP) Obesity Portal | American Academy of Pediatrics Institute for Healthy Childhood Weight http://ihcw.aap.or… | Approval requested by OptumHealth | Approved May 2014 | Approved May 2014 |

### Test 126: Sample-Medical-Policy-MD-MAMSI-Choice-Plus-2026.pdf, page 98

**Kind:** Words missing or doubled

![test page 126 with red boxes](synthetic_errors/1e54c53fda68.jpg)

**Error 1:** these words were removed everywhere on the page: Covered Necessary Person adhere appropriate for of the to use

### Test 127: FL-OTC-Benefit-Catalog-ES.pdf, page 26

**Kind:** Words missing or doubled

![test page 127 with red boxes](synthetic_errors/bb0772e10d95.jpg)

**Error 1:** these words were removed everywhere on the page: \$7 \$9 1 25 2X3 314468 6 ANTIADHERENTE CALLOSIDADES CT DISCOS F214 GASA QUITA Y

**Error 2:** this word was written twice each time: \$35

### Test 128: FL-OTC-Benefit-Catalog-ES.pdf, page 32

**Kind:** Table cells, columns or rows moved

![test page 128 with red boxes](synthetic_errors/6f0429aaa66d.jpg)

**Error 1:** two rows were run together

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| P22 | 460696 | CORTADOR DE TABLETAS | 1 CT | \$7 |
| P23 | 715130 | PLANIFICADOR SEMANAL DE PASTILLAS AM/PM | 1 CT | \$10 |

After:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| P22 P23 | 460696 715130 | CORTADOR DE TABLETAS PLANIFICADOR SEMANAL DE PASTILLAS AM/PM | 1 CT 1 CT | \$7 \$10 |

**Error 2:** one column was cut into two

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| O98 | 100032 | CREST CAVITY PROTECTION PASTA DENTAL ANTICARIES CON FLUOR | 5.7 OZ | \$3 |
| O99 ℂ | 705527 | PASTA DENTAL CREST COMPLETA CON ALCANCE | 5.4 OZ | \$5 |
| O100 | 234585 | PASTA DENTAL CREST COMPLETA CON ALCANCE PAQUETE DOBLE | 5.4 OZ | \$8 |
| O101 | 112046 | PASTA DENTAL CREST GUM DETOX | 4.8 OZ | \$11 |
| O102 | 185337 | CREST PRO HEALTH ADVANCED PASTA DE DIENTES SENSIBLE | 5.1 OZ | \$6 |

After:

| | | | | | |
|---|---|---|---|---|---|
| UPC |  | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| O98 |  | 100032 | CREST CAVITY PROTECTION PASTA DENTAL ANTICARIES CON FLUOR | 5.7 OZ | \$3 |
| O99 | ℂ | 705527 | PASTA DENTAL CREST COMPLETA CON ALCANCE | 5.4 OZ | \$5 |
| O100 |  | 234585 | PASTA DENTAL CREST COMPLETA CON ALCANCE PAQUETE DOBLE | 5.4 OZ | \$8 |
| O101 |  | 112046 | PASTA DENTAL CREST GUM DETOX | 4.8 OZ | \$11 |
| O102 |  | 185337 | CREST PRO HEALTH ADVANCED PASTA DE DIENTES SENSIBLE | 5.1 OZ | \$6 |

### Test 129: UHC-MA-Chronic-medications-list-Jan2026.pdf, page 1

**Kind:** No stored text, picture only

![test page 129 with red boxes](synthetic_errors/cfb6cb52ff67.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Test 130: FL-OTC-Benefit-Catalog.pdf, page 36

**Kind:** Garbled letters

![test page 130 with red boxes](synthetic_errors/4095ea3d5f54.jpg)

**Error 1:** 128 different words were turned into unreadable signs

Before:

| |
|---|
| UPC SKU DESCRIPTION SIZE PRICE V43 ‡ 255042 ONE DAILY WOMEN’S FORMULA VITAMIN 100 CT |

After:

| |
|---|
| ��� ��� DESCRIPTION SIZE PRICE ��� ‡ ������ ��� ����� �����’� ������� ������� ��� �� |

### Test 131: full-report-caregiving-in-the-united-states.doi.10.26419-2Fppi.00103.001.pdf, page 31

**Kind:** Words missing or doubled

![test page 131 with red boxes](synthetic_errors/3832b1e77969.jpg)

**Error 1:** these words were removed everywhere on the page: 17% 36%D Caring Is Lives Parent-in-law Parent/ for home in own recipient’s their…

**Error 2:** this word was written twice each time: figure

### Test 132: FL-OTC-Benefit-Catalog-ES.pdf, page 34

**Kind:** Table cells, columns or rows moved

![test page 132 with red boxes](synthetic_errors/3fc92e358502.jpg)

**Error 1:** two columns were run together

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| AYUDA PARA DORMIR | \<\< |  |  |  |
| P94 | 245414 | ACETAMINOFENO PM 500MG EN COMPRIMIDOS | 24 CT | \$5 |
| P96 | 475817 | IBUPROFENO PM 200MG EN COMPRIMIDOS | 20 CT | \$5 |
| P97 | 263674 | MELATONINA 10MG EN CÁPSULAS | 120 CT | \$18 |
| P98 | 268542 | MELATONINA 10MG GOMITAS SABOR FRESA | 60 CT | \$14 |

After:

| | | | |
|---|---|---|---|
| UPC | SKU DESCRIPCIÓN | TAMAÑO | PRECIO |
| AYUDA PARA DORMIR |  |  |  |
| P94 | 245414 ACETAMINOFENO PM 500MG EN COMPRIMIDOS | 24 CT | \$5 |
| P96 | 475817 IBUPROFENO PM 200MG EN COMPRIMIDOS | 20 CT | \$5 |
| P97 | 263674 MELATONINA 10MG EN CÁPSULAS | 120 CT | \$18 |
| P98 | 268542 MELATONINA 10MG GOMITAS SABOR FRESA | 60 CT | \$14 |

**Error 2:** part of a column was moved by one row

Before:

| | | | |
|---|---|---|---|
| UPC | SKU DESCRIPCIÓN | TAMAÑO | PRECIO |
| P111 | 222633 SOMNÍFERO 50MG EN CÁPSULAS BLANDAS | 200 CT | \$30 |
| P112 | 882205 VICKS ZZZQUIL SOMNÍFERO CÁPSULAS LÍQUIDAS | 24 CT | \$12 |
| P113 | 882207 VICKS ZZZQUIL SOMNÍFERO LÍQUIDO BAYA CALIENTE | 12 OZ | \$12 |
| P114 | 233770 VICKS ZZZQUIL PURE ZZZS GOMITAS DE VAINILLA Y BAYAS SILVESTRES | 48 CT | \$20 |
| LIMPIEZA PERSONAL |  |  |  |

After:

| | | | |
|---|---|---|---|
| UPC | SKU DESCRIPCIÓN | TAMAÑO | PRECIO |
| P111 | 882205 VICKS ZZZQUIL SOMNÍFERO CÁPSULAS LÍQUIDAS | 200 CT | \$30 |
| P112 | 882207 VICKS ZZZQUIL SOMNÍFERO LÍQUIDO BAYA CALIENTE | 24 CT | \$12 |
| P113 | 233770 VICKS ZZZQUIL PURE ZZZS GOMITAS DE VAINILLA Y BAYAS SILVESTRES | 12 OZ | \$12 |
| P114 |  | 48 CT | \$20 |
| LIMPIEZA PERSONAL |  |  |  |

### Test 133: FL-OTC-Benefit-Catalog-ES.pdf, page 23

**Kind:** Table cells, columns or rows moved

![test page 133 with red boxes](synthetic_errors/8e3afa916aff.jpg)

**Error 1:** two columns were run together

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| E131 | 207172 | REFRESH OPTIVE MEGA-3 GOTAS OFTÁLMICAS LUBRICANTES SIN CONSERVANTES | 30 CT | \$22 |
| E132 | 881367 | GOTAS LUBRICANTES PARA OJOS REFRESH TEARS PACK DE 2 | 0.5 OZ | \$21 |
| E133 | 643143 | VISINE GOTAS PARA OJOS ROJOS Y MÚLTIPLES SÍNTOMAS | 0.5 OZ | \$10 |
| CUIDADO GENERAL DE LOS OJOS | \<\< | \<\< |  |  |
| E138 | 482149 | TOALLITAS LIMPIADORAS DE PÁRPADOS | 30 CT | \$20 |

After:

| | | | |
|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN TAMAÑO | PRECIO |
| E131 | 207172 | REFRESH OPTIVE MEGA-3 GOTAS OFTÁLMICAS LUBRICANTES SIN CONSERVANTES 30 CT | \$22 |
| E132 | 881367 | GOTAS LUBRICANTES PARA OJOS REFRESH TEARS PACK DE 2 0.5 OZ | \$21 |
| E133 | 643143 | VISINE GOTAS PARA OJOS ROJOS Y MÚLTIPLES SÍNTOMAS 0.5 OZ | \$10 |
| CUIDADO GENERAL DE LOS OJOS | \<\< |  |  |
| E138 | 482149 | TOALLITAS LIMPIADORAS DE PÁRPADOS 30 CT | \$20 |

### Test 134: 2024-sustainability-report.pdf, page 84

**Kind:** Table cells, columns or rows moved

![test page 134 with red boxes](synthetic_errors/6f40a7d260f7.jpg)

**Error 1:** two rows were run together

Before:

| | | |
|---|---|---|
| Healthy Environment Commitments | 2023 | 2024 |
| Have 77% of suppliers (by Category 1 and 4 emissions) set science-based targets by 2030.\* | 66% | 65% |
| Reduce the investment portfolio's temperature score for Scope 1 and 2 emissions to 2.05°… | 2.51 | 2.43 |

After:

| | | |
|---|---|---|
| Healthy Environment Commitments | 2023 | 2024 |
| Have 77% of suppliers (by Category 1 and 4 emissions) set science-based targets by 2030.… | 66% 2.51 | 65% 2.43 |

### Test 135: Sample-Medical-Policy-MD-UHCMA-Core-Essential-2026.pdf, page 138

**Kind:** Table cells, columns or rows moved

![test page 135 with red boxes](synthetic_errors/9a1c331242d2.jpg)

**Error 1:** one column was cut into two

Before:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |
| resin window. D2934 – Prefabricated esthetic coated stainless steel crown, primary tooth… |  |
| The following service is not subject to a frequency limit. D2940 - Placement of interim … | 50% |
| The following services are limited to one time per tooth every 60 months. D2950 - Core b… | 50% |
| The following services are not subject to a frequency limit. D2951 - Pin retention - per… | 50% |

After:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |  |  |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Benefits The Amount You Pay Which | May Include a Co-insurance or Co-Payment. |
| resin window. D2934 – Prefabricated esthetic coated stainless steel crown, primary tooth… |  |  |
| The following service is not subject to a frequency limit. D2940 - Placement of interim … |  | 50% |
| The following services are limited to one time per tooth every 60 months. D2950 - Core b… |  | 50% |
| The following services are not subject to a frequency limit. D2951 - Pin retention - per… |  | 50% |

**Error 2:** the table was turned into loose lines of text

Before:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |  |  |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Benefits The Amount You Pay Which | May Include a Co-insurance or Co-Payment. |
| resin window. D2934 – Prefabricated esthetic coated stainless steel crown, primary tooth… |  |  |
| The following service is not subject to a frequency limit. D2940 - Placement of interim … |  | 50% |
| The following services are limited to one time per tooth every 60 months. D2950 - Core b… |  | 50% |
| The following services are not subject to a frequency limit. D2951 - Pin retention - per… |  | 50% |

After:

| |
|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? Benefits Th… |
| resin window. D2934 – Prefabricated esthetic coated stainless steel crown, primary tooth… |
| The following service is not subject to a frequency limit. D2940 - Placement of interim … |
| The following services are limited to one time per tooth every 60 months. D2950 - Core b… |
| The following services are not subject to a frequency limit. D2951 - Pin retention - per… |

### Test 136: 2025-HI-EK-H2406-051-000-EN.pdf, page 18

**Kind:** Table and words

![test page 136 with red boxes](synthetic_errors/ac7e2c0f52cd.jpg)

**Error 1:** two cells were swapped

Before:

| | | |
|---|---|---|
| Medicaid Benefits |  |  |
| Diagnostic Tests Lab and Radiology Services and X-Rays | Covered | Covered |
| Hearing Services | Covered | Covered with limitations |

After:

| | | |
|---|---|---|
| Medicaid Benefits |  |  |
| Diagnostic Tests Lab and Radiology Services and X-Rays | Covered | Covered with limitations |
| Hearing Services | Covered | Covered |

**Error 2:** two cells were swapped

Before:

| | | |
|---|---|---|
| Medicaid Benefits |  |  |
| Dental Services | Covered FFS by State | Covered |
| Vision Services | Covered | Covered with limitations |

After:

| | | |
|---|---|---|
| Medicaid Benefits |  |  |
| Vision Services | Covered FFS by State | Covered |
| Dental Services | Covered | Covered with limitations |

**Error 3:** these words were removed everywhere on the page: Care Covered Emergency Preventive

**Error 4:** this word was written twice each time: and

### Test 137: NJ-camden-smiles.pdf, page 1

**Kind:** Table cells, columns or rows moved

![test page 137 with red boxes](synthetic_errors/bde4a55b4d6b.jpg)

**Error 1:** two cells were swapped

Before:

| | | | | |
|---|---|---|---|---|
| Periodicity of Dental Services for Children | \<\< | \<\< | \<\< | \<\< |
| Fluoride Varnish | x | x | x |  |
| Cleaning with Fluoride |  | x | x | x |

After:

| | | | | |
|---|---|---|---|---|
| Periodicity of Dental Services for Children | \<\< | \<\< | \<\< | \<\< |
| Fluoride Varnish |  | x | x |  |
| Cleaning with Fluoride | x | x | x | x |

### Test 138: FL-OTC-Benefit-Catalog-ES.pdf, page 37

**Kind:** Table cells, columns or rows moved

![test page 138 with red boxes](synthetic_errors/22c1ce8f7a9d.jpg)

**Error 1:** part of a column was moved by one row

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| V63 ‡ | 710797 | COQ-10 200MG EN CÁPSULAS BLANDAS | 108 CT | \$54 |
| V64 ‡ | 459957 | COQ-10 400MG EN CÁPSULAS BLANDAS | 39 CT | \$49 |
| V66 | 357343 | ACEITE DE PESCADO 1000MG EN CÁPSULAS BLANDAS | 120 CT | \$13 |
| V67 ‡ | 849036 | ACEITE DE PESCADO 1000MG EN CÁPSULAS BLANDAS | 200 CT | \$16 |
| V68 ‡ | 366732 | ACEITE DE PESCADO 1200MG EN CÁPSULAS BLANDAS | 200 CT | \$20 |

After:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| V63 ‡ | 710797 | COQ-10 400MG EN CÁPSULAS BLANDAS | 108 CT | \$54 |
| V64 ‡ | 459957 | ACEITE DE PESCADO 1000MG EN CÁPSULAS BLANDAS | 39 CT | \$49 |
| V66 | 357343 | ACEITE DE PESCADO 1000MG EN CÁPSULAS BLANDAS | 120 CT | \$13 |
| V67 ‡ | 849036 | ACEITE DE PESCADO 1200MG EN CÁPSULAS BLANDAS | 200 CT | \$16 |
| V68 ‡ | 366732 | GLUCOSAMINA CONDROITINA + D3 EN COMPRIMIDOS | 200 CT | \$20 |

**Error 2:** part of a column was moved by one row

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| V53 ‡ | 592601 | CÁPSULAS BLANDAS 5 FUNCIONES PARA LA SALUD CEREBRAL | 30 CT | \$28 |
| V54 ‡ | 632558 | CÁPSULAS BLANDAS 6 FUNCIONES PARA LA SALUD CEREBRAL | 30 CT | \$40 |
| V60 | 714451 | SALUD COGNITIVA CÁPSULAS EXTRAFUERTES | 30 CT | \$35 |
| V61 ‡ | 271097 | COLÁGENO + VITAMINA C EN TABLETAS | 120 CT | \$13 |
| V62 ‡ | 184708 | COQ-10 100MG EN CÁPSULAS BLANDAS | 45 CT | \$27 |

After:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| V54 ‡ | 592601 | CÁPSULAS BLANDAS 5 FUNCIONES PARA LA SALUD CEREBRAL | 30 CT | \$28 |
| V60 | 632558 | CÁPSULAS BLANDAS 6 FUNCIONES PARA LA SALUD CEREBRAL | 30 CT | \$40 |
| V61 ‡ | 714451 | SALUD COGNITIVA CÁPSULAS EXTRAFUERTES | 30 CT | \$35 |
| V62 ‡ | 271097 | COLÁGENO + VITAMINA C EN TABLETAS | 120 CT | \$13 |
| V63 ‡ | 184708 | COQ-10 100MG EN CÁPSULAS BLANDAS | 45 CT | \$27 |

### Test 139: ICER_2025_Launch-Price-and-Access-Final-Report_For-Publication.pdf, page 31

**Kind:** Table cells, columns or rows moved

![test page 139 with red boxes](synthetic_errors/cc26cad8a9bf.jpg)

**Error 1:** two columns were run together

Before:

| | | | | | | |
|---|---|---|---|---|---|---|
| Drug Name | Condition\* | Annual List Price | Annual Net Price (Best Estimate) | ICER HBPB‡ | Net Price within ICER HBPB | Discount Needed to meet HBPB§ |
| Approved in 2022 | \<\< | \<\< | \<\< | \<\< | \<\< | \<\< |
| Cibinqo | Atopic Dermatitis | \$59,787 | \$33,720 | \$30,600 \~ \$41,800 | Yes | -- |
| Carvykti† | Multiple Myeloma | \$465,000 | \$465,000 | \$230,000 \~ \$312,000 | No | 32.9% \~ 50.5% |
| Camzyos | Hypertrophic Cardiomyopathy | \$89,500 | \$64,127 | \$12,000 \~ \$15,000 | No | 76.6% \~ 81.3% |
| Mounjaro | Type 2 Diabetes | \$12,666 | \$4,582 | \$5,500 \~ \$5,700 | Yes | -- |

After:

| | | | | | |
|---|---|---|---|---|---|
| Drug Name | Condition\* | Annual List Price | Annual Net Price (Best Estimate) | ICER HBPB‡ | Net Price within ICER HBPB Discount Needed to meet HBPB§ |
| Approved in 2022 | \<\< | \<\< | \<\< | \<\< |  |
| Cibinqo | Atopic Dermatitis | \$59,787 | \$33,720 | \$30,600 \~ \$41,800 | Yes -- |
| Carvykti† | Multiple Myeloma | \$465,000 | \$465,000 | \$230,000 \~ \$312,000 | No 32.9% \~ 50.5% |
| Camzyos | Hypertrophic Cardiomyopathy | \$89,500 | \$64,127 | \$12,000 \~ \$15,000 | No 76.6% \~ 81.3% |
| Mounjaro | Type 2 Diabetes | \$12,666 | \$4,582 | \$5,500 \~ \$5,700 | Yes -- |

**Error 2:** one column was cut into two

Before:

| | | | | | |
|---|---|---|---|---|---|
| Drug Name | Condition\* | Annual List Price | Annual Net Price (Best Estimate) | ICER HBPB‡ | Net Price within ICER HBPB Discount Needed to meet HBPB§ |
| Approved in 2022 | \<\< | \<\< | \<\< | \<\< |  |
| Cibinqo | Atopic Dermatitis | \$59,787 | \$33,720 | \$30,600 \~ \$41,800 | Yes -- |
| Carvykti† | Multiple Myeloma | \$465,000 | \$465,000 | \$230,000 \~ \$312,000 | No 32.9% \~ 50.5% |
| Camzyos | Hypertrophic Cardiomyopathy | \$89,500 | \$64,127 | \$12,000 \~ \$15,000 | No 76.6% \~ 81.3% |
| Mounjaro | Type 2 Diabetes | \$12,666 | \$4,582 | \$5,500 \~ \$5,700 | Yes -- |

After:

| | | | | | | |
|---|---|---|---|---|---|---|
| Drug Name | Condition\* | Annual List Price | Annual Net Price (Best Estimate) | ICER | HBPB‡ | Net Price within ICER HBPB Discount Needed to meet HBPB§ |
| Approved in 2022 | \<\< | \<\< | \<\< |  |  |  |
| Cibinqo | Atopic Dermatitis | \$59,787 | \$33,720 | \$30,600 \~ | \$41,800 | Yes -- |
| Carvykti† | Multiple Myeloma | \$465,000 | \$465,000 | \$230,000 \~ | \$312,000 | No 32.9% \~ 50.5% |
| Camzyos | Hypertrophic Cardiomyopathy | \$89,500 | \$64,127 | \$12,000 \~ | \$15,000 | No 76.6% \~ 81.3% |
| Mounjaro | Type 2 Diabetes | \$12,666 | \$4,582 | \$5,500 \~ | \$5,700 | Yes -- |

5 changed cells could not be placed on the picture, so they have no box.

### Test 140: 2025-cehcs-report-f26f454303.pdf, page 22

**Kind:** Table cells, columns or rows moved

![test page 140 with red boxes](synthetic_errors/3d9f4c800dd1.jpg)

**Error 1:** part of a column was moved by one row

Before:

| | | | |
|---|---|---|---|
| Traditional Plan | Very Important | High-Deductible Health Plan | Very Important |
| Low out-of-pocket costs when you see the doctor | 75% | Lower cost of premium | 72% |
| Prescription drug coverage | 74% | Prescription drug coverage | 70% |
| Lower cost of premium | 72% | Low out-of-pocket costs when you see the doctor | 68% |
| Simple to understand | 69% | Simple to understand | 63% |
| Specific coverage included in the plan | 62% | Specific coverage included in the plan | 59% |

After:

| | | | |
|---|---|---|---|
| Traditional Plan | Very Important | High-Deductible Health Plan | Very Important |
| Prescription drug coverage | 75% | Lower cost of premium | 72% |
| Lower cost of premium | 74% | Prescription drug coverage | 70% |
| Simple to understand | 72% | Low out-of-pocket costs when you see the doctor | 68% |
| Specific coverage included in the plan | 69% | Simple to understand | 63% |
| Low out-of-pocket costs when you see the doctor | 62% | Specific coverage included in the plan | 59% |

### Test 141: NY-2026-EP-4-SBC.pdf, page 3

**Kind:** Table and words

![test page 141 with red boxes](synthetic_errors/3d12ff9119ce.jpg)

**Error 1:** two rows were run together

Before:

| | | | | |
|---|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
| ^^ | Childbirth/delivery facility services | No charge | Not covered |  |
| If you need help recovering or have other special health needs | Home health care | No charge | Not covered | 40 visit limit |

After:

| | | | | |
|---|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
| If you need help recovering or have other special health needs | Childbirth/delivery facility services Home health care | No charge No charge | Not covered Not covered | 40 visit limit |

**Error 2:** two rows were run together

Before:

| | | | | |
|---|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
| ^^ | Habilitation services | No charge | Not covered |  |
| ^^ | Skilled nursing care | No charge | Not covered | 200 day limit |

After:

| | | | | |
|---|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
|  | Habilitation services Skilled nursing care | No charge No charge | Not covered Not covered | 200 day limit |

**Error 3:** these words were removed everywhere on the page: Childbirth/delivery If No Not charge covered facility help need services you

### Test 142: FL-OTC-Benefit-Catalog-ES.pdf, page 16

**Kind:** No stored text, picture only

![test page 142 with red boxes](synthetic_errors/42a88f1e55b2.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Test 143: OhioRISE-Member-Handbook-Insert-EN.pdf, page 11

**Kind:** Words missing or doubled

![test page 143 with red boxes](synthetic_errors/366f74164beb.jpg)

**Error 1:** these words were removed everywhere on the page: 1-800-324-8680 Consumer Hotline Medicaid See at behavioral health the you: your •

**Error 2:** this word was written twice each time: managed

### Test 144: Long_Term_HSA_Considerations_UHC_07212026.pdf, page 1

**Kind:** Garbled letters

![test page 144 with red boxes](synthetic_errors/bea974cd8b5c.jpg)

**Error 1:** 78 different words were turned into unreadable signs

Before:

| |
|---|
| You may think your health savings account (HSA) is solely for current-year qualified med… |

After:

| |
|---|
| ��� ��� ����� ���� ������ ������� ������� ����� �� ������ ��� ������������ ��������� ���… |

### Test 145: FL-OTC-Benefit-Catalog-ES.pdf, page 36

**Kind:** Table cells, columns or rows moved

![test page 145 with red boxes](synthetic_errors/431ebba89cf7.jpg)

**Error 1:** the table was turned into loose lines of text

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| S121 | 485331 | LOCIÓN SOLAR LIGERA EUCERIN ANTI-EDAD PARA EL ROSTRO SPF 50 | 2.5 OZ | \$19 |
| S122 | 333687 | NEUTROGENA PROTECCIÓN SOLAR TACTO SECO ULTRAFINO SPF 55 | 3 OZ | \$14 |
| S123 | 822572 | PROTECTOR SOLAR SPORT SPF 100 SPRAY CONTINUO | 5.5 OZ | \$10 |
| S124 | 478059 | PROTECTOR SOLAR SPORT SPF 50 SPRAY CONTINUO | 6 OZ | \$9 |
| S125 | 794661 | PROTECTOR SOLAR SPORT SPF 70 SPRAY CONTINUO | 6 OZ | \$10 |

After:

| |
|---|
| UPC SKU DESCRIPCIÓN TAMAÑO PRECIO |
| S121 485331 LOCIÓN SOLAR LIGERA EUCERIN ANTI-EDAD PARA EL ROSTRO SPF 50 2.5 OZ \$19 |
| S122 333687 NEUTROGENA PROTECCIÓN SOLAR TACTO SECO ULTRAFINO SPF 55 3 OZ \$14 |
| S123 822572 PROTECTOR SOLAR SPORT SPF 100 SPRAY CONTINUO 5.5 OZ \$10 |
| S124 478059 PROTECTOR SOLAR SPORT SPF 50 SPRAY CONTINUO 6 OZ \$9 |
| S125 794661 PROTECTOR SOLAR SPORT SPF 70 SPRAY CONTINUO 6 OZ \$10 |

### Test 146: Sample-Medical-Policy-MD-UHCMA-Core-Essential-2026.pdf, page 155

**Kind:** Table and words

![test page 146 with red boxes](synthetic_errors/9f0982394046.jpg)

**Error 1:** two rows were run together

Before:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |
| the transitional dentition. D8080 - Comprehensive orthodontic treatment of the adolescen… |  |

After:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? the transit… | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |

**Error 2:** these words were removed everywhere on the page: Amount Benefits Pay The You

**Error 3:** this word was written twice each time: Procedure

### Test 147: FL-OTC-Benefit-Catalog-ES.pdf, page 31

**Kind:** Table and words

![test page 147 with red boxes](synthetic_errors/5bb0ebaef4fb.jpg)

**Error 1:** the table was turned into loose lines of text

Before:

| | | | | |
|---|---|---|---|---|
| UPC | SKU | DESCRIPCIÓN | TAMAÑO | PRECIO |
| CEPILLOS DE DIENTES MANUALES | \<\< | \<\< |  |  |
| O40 | 682983 | CLEAN PRO CEPILLOS DE DIENTES SUAVES | 6 CT | \$6 |
| O41 | 956360 | CEPILLOS DENTALES CLEAR PRO MEDIANOS | 3 CT | \$3 |
| O42 | 856915 | COLGATE CEPILLOS DE DIENTES | 4 CT | \$5 |
| O43 | 972670 | ORAL-B CEPILLOS DE DIENTES SUAVES SENSIBLES | 2 CT | \$8 |

After:

| |
|---|
| UPC SKU DESCRIPCIÓN TAMAÑO PRECIO |
| CEPILLOS DE DIENTES MANUALES |
| O40 682983 CLEAN PRO CEPILLOS DE DIENTES SUAVES 6 CT \$6 |
| O41 956360 CEPILLOS DENTALES CLEAR PRO MEDIANOS 3 CT \$3 |
| O42 856915 COLGATE CEPILLOS DE DIENTES 4 CT \$5 |
| O43 972670 ORAL-B CEPILLOS DE DIENTES SUAVES SENSIBLES 2 CT \$8 |

**Error 2:** these words were removed everywhere on the page: \$40 \$41 2 378314 616829 813436 CABEZA CEPILLO CT DENTAL O84 O86 O89 ℀

**Error 3:** this word was written twice each time: SENSIBLES

### Test 148: ICER_2025_Launch-Price-and-Access-Final-Report_For-Publication.pdf, page 18

**Kind:** Table cells, columns or rows moved

![test page 148 with red boxes](synthetic_errors/73efcad7982f.jpg)

**Error 1:** one column was cut into two

Before:

| | | | |
|---|---|---|---|
|  | 2024 Novel Drugs Approval\* | Additional Drug of Special Interest† | Total Number of Drugs |
| Drugs in Scope | 54 | 1 | 55 |

After:

| | | | | |
|---|---|---|---|---|
|  | 2024 Novel Drugs Approval\* | Additional Drug of Special Interest† | Total | Number of Drugs |
| Drugs in Scope | 54 | 1 |  | 55 |

**Error 2:** one column was cut into two

Before:

| | | | | |
|---|---|---|---|---|
|  | 2024 Novel Drugs Approval\* | Additional Drug of Special Interest† | Total | Number of Drugs |
| Drugs in Scope | 54 | 1 |  | 55 |

After:

| | | | | | |
|---|---|---|---|---|---|
|  | 2024 Novel Drugs Approval\* | Additional Drug of | Special Interest† | Total | Number of Drugs |
| Drugs in Scope | 54 | 1 |  |  | 55 |

### Test 149: FL-OTC-Benefit-Catalog.pdf, page 14

**Kind:** No stored text, picture only

![test page 149 with red boxes](synthetic_errors/884875499fba.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Test 150: ICER_2025_Launch-Price-and-Access-Final-Report_For-Publication.pdf, page 86

**Kind:** Table cells, columns or rows moved

![test page 150 with red boxes](synthetic_errors/00a4140e34b1.jpg)

**Error 1:** part of a column was moved by one row

Before:

| | | | | | |
|---|---|---|---|---|---|
| Predictor/Covariate | List Price Estimate | p-Value | Net Price Estimate | p-Value | VIF† |
| Oncology | 1.21 | 0.24 | 1.25 | 0.24 | 16.51 |
| Dermatology | -0.24 | 0.84 | -0.42 | 0.72 | 9.12 |
| Endocrine or Metabolic | 1.44 | 0.24 | 1.33 | 0.29 | 12.82 |
| Hematology | 2.09 | 0.15 | 1.85 | 0.21 | 13.76 |
| Drug Type: Biologic vs. Non-Biologic | -0.15 | 0.92 | -0.50 | 0.75 | 127.12 |

After:

| | | | | | |
|---|---|---|---|---|---|
| Predictor/Covariate | List Price Estimate | p-Value | Net Price Estimate | p-Value | VIF† |
| Oncology | 1.21 | 0.24 | 1.25 | 0.24 | 9.12 |
| Dermatology | -0.24 | 0.84 | -0.42 | 0.72 | 12.82 |
| Endocrine or Metabolic | 1.44 | 0.24 | 1.33 | 0.29 | 13.76 |
| Hematology | 2.09 | 0.15 | 1.85 | 0.21 | 127.12 |
| Drug Type: Biologic vs. Non-Biologic | -0.15 | 0.92 | -0.50 | 0.75 | ^^ |

**Error 2:** two columns were run together

Before:

| | | | | | |
|---|---|---|---|---|---|
| Predictor/Covariate | List Price Estimate | p-Value | Net Price Estimate | p-Value | VIF† |
| Intercept (Baseline price) | 8.82 | \<0.001 | 8.57 | \<0.001 | - |
| Year | 0.54 | 0.31 | 0.59 | 0.28 | 12.55 |
| Oncology | 1.21 | 0.24 | 1.25 | 0.24 | 9.12 |
| Dermatology | -0.24 | 0.84 | -0.42 | 0.72 | 12.82 |
| Endocrine or Metabolic | 1.44 | 0.24 | 1.33 | 0.29 | 13.76 |

After:

| | | | | |
|---|---|---|---|---|
| Predictor/Covariate List Price Estimate | p-Value | Net Price Estimate | p-Value | VIF† |
| Intercept (Baseline price) 8.82 | \<0.001 | 8.57 | \<0.001 | - |
| Year 0.54 | 0.31 | 0.59 | 0.28 | 12.55 |
| Oncology 1.21 | 0.24 | 1.25 | 0.24 | 9.12 |
| Dermatology -0.24 | 0.84 | -0.42 | 0.72 | 12.82 |
| Endocrine or Metabolic 1.44 | 0.24 | 1.33 | 0.29 | 13.76 |

**Error 3:** one column was cut into two

Before:

| | | | | |
|---|---|---|---|---|
| Predictor/Covariate List Price Estimate | p-Value | Net Price Estimate | p-Value | VIF† |
| Intercept (Baseline price) 8.82 | \<0.001 | 8.57 | \<0.001 | - |
| Year 0.54 | 0.31 | 0.59 | 0.28 | 12.55 |
| Oncology 1.21 | 0.24 | 1.25 | 0.24 | 9.12 |
| Dermatology -0.24 | 0.84 | -0.42 | 0.72 | 12.82 |
| Endocrine or Metabolic 1.44 | 0.24 | 1.33 | 0.29 | 13.76 |

After:

| | | | | | |
|---|---|---|---|---|---|
| Predictor/Covariate List Price Estimate | p-Value | Net Price Estimate | p-Value |  | VIF† |
| Intercept (Baseline price) 8.82 | \<0.001 | 8.57 | \<0.001 |  | - |
| Year 0.54 | 0.31 | 0.59 | 0.28 |  | 12.55 |
| Oncology 1.21 | 0.24 | 1.25 | 0.24 |  | 9.12 |
| Dermatology -0.24 | 0.84 | -0.42 | 0.72 |  | 12.82 |
| Endocrine or Metabolic 1.44 | 0.24 | 1.33 | 0.29 |  | 13.76 |

2 changed cells could not be placed on the picture, so they have no box.

### Test 151: 201709_cfpb_financial-well-being-in-America.pdf, page 87

**Kind:** Garbled letters

![test page 151 with red boxes](synthetic_errors/12d110f6591d.jpg)

**Error 1:** 58 different words were turned into unreadable signs

Before:

| |
|---|
| AMERICA Characteristic Group Label Response Category Weighted % of Cases Weighted Mean a… |

After:

| |
|---|
| ������� Characteristic Group Label Response �������� �������� % �� ����� �������� Mean a… |

### Test 152: NY-2026-EP-1-SBC.pdf, page 2

**Kind:** Table cells, columns or rows moved

![test page 152 with red boxes](synthetic_errors/5a4b75ace14b.jpg)

**Error 1:** part of a column was moved by one row

Before:

| | | | | |
|---|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
| If you visit a health care provider’s office or clinic | Primary care visit to treat an injury or illness | \$15 copay/visit | Not covered |  |
| ^^ | Specialist visit | \$25 copay/visit | Not covered |  |
| ^^ | Preventive care/screening/immunization | No charge | Not covered | You may have to pay for services that aren’t preventive. Ask your provider if the servic… |
| If you have a test | Diagnostic test (x-ray, blood work) | \$25 copay/visit | Not covered |  |
| ^^ | Imaging (CT/PET scans, MRIs) | \$25 copay/visit | Not covered |  |

After:

| | | | | |
|---|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
| ^^ | Primary care visit to treat an injury or illness | \$15 copay/visit | Not covered |  |
| ^^ | Specialist visit | \$25 copay/visit | Not covered |  |
| If you have a test | Preventive care/screening/immunization | No charge | Not covered | You may have to pay for services that aren’t preventive. Ask your provider if the servic… |
| ^^ | Diagnostic test (x-ray, blood work) | \$25 copay/visit | Not covered |  |
| If you need drugs to treat your illness or condition More information about prescription… | Imaging (CT/PET scans, MRIs) | \$25 copay/visit | Not covered |  |

**Error 2:** one column was cut into two

Before:

| | | | | |
|---|---|---|---|---|
| Common Medical Event | Services You May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
| ^^ | ^^ | Participating Provider (You will pay the least) | Non-Participating Provider (You will pay the most) | ^^ |
| ^^ | Primary care visit to treat an injury or illness | \$15 copay/visit | Not covered |  |
| ^^ | Specialist visit | \$25 copay/visit | Not covered |  |
| If you have a test | Preventive care/screening/immunization | No charge | Not covered | You may have to pay for services that aren’t preventive. Ask your provider if the servic… |
| ^^ | Diagnostic test (x-ray, blood work) | \$25 copay/visit | Not covered |  |

After:

| | | | | | |
|---|---|---|---|---|---|
| Common Medical Event | Services You | May Need | What You Will Pay | \<\< | Limitations, Exceptions, & Other Important Information |
| ^^ |  |  | Participating Provider (You will pay the least) | Non-Participating Provider (You will pay the most) | ^^ |
| ^^ | Primary care visit to treat an | injury or illness | \$15 copay/visit | Not covered |  |
| ^^ | Specialist | visit | \$25 copay/visit | Not covered |  |
| If you have a test | Preventive | care/screening/immunization | No charge | Not covered | You may have to pay for services that aren’t preventive. Ask your provider if the servic… |
| ^^ | Diagnostic test (x-ray, | blood work) | \$25 copay/visit | Not covered |  |

### Test 153: 2025-HI-EK-H2406-051-000-ES.pdf, page 5

**Kind:** Table cells, columns or rows moved

![test page 153 with red boxes](synthetic_errors/0b3c6a3cedf2.jpg)

**Error 1:** two columns were run together

Before:

| | | |
|---|---|---|
| Beneficios médicos |  |  |
|  | Dentro de la red | Fuera de la red |
| Máximo anual de gastos de su bolsillo (Lo máximo que usted podría pagar en un año por el… | \$0 Dentro de la red | \$0 de manera combinada, dentro y fuera de la red |
| Visita al consultorio médico |  |  |
| Proveedor de cuidado primario (PCP) | \$0 de copago | \$0 de copago |
| Especialista | \$0 de copago (no se necesita una referencia) | \$0 de copago (no se necesita una referencia) |

After:

| | |
|---|---|
| Beneficios médicos |  |
|  | Dentro de la red Fuera de la red |
| Máximo anual de gastos de su bolsillo (Lo máximo que usted podría pagar en un año por el… | \$0 Dentro de la red \$0 de manera combinada, dentro y fuera de la red |
| Visita al consultorio médico |  |
| Proveedor de cuidado primario (PCP) | \$0 de copago \$0 de copago |
| Especialista | \$0 de copago (no se necesita una referencia) \$0 de copago (no se necesita una referencia) |

**Error 2:** part of a column was moved by one row

Before:

| | |
|---|---|
| Beneficios médicos |  |
| Servicios preventivos | \$0 de copago \$0 de copago |
| Cuidado hospitalario para pacientes hospitalizados | \$0 de copago por cada estadía por un número ilimitado de días \$0 de copago por cada esta… |

After:

| | |
|---|---|
| Beneficios médicos |  |
| Servicios preventivos | \$0 de copago por cada estadía por un número ilimitado de días \$0 de copago por cada esta… |
| Cuidado hospitalario para pacientes hospitalizados | \$0 de copago \$0 de copago |

### Test 154: MemberBenefitTable.pdf, page 1

**Kind:** No stored text, picture only

![test page 154 with red boxes](synthetic_errors/3b04ab8494ce.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Test 155: Sample-Medical-Policy-MD-UHCMA-Core-Essential-2026.pdf, page 153

**Kind:** Table cells, columns or rows moved

![test page 155 with red boxes](synthetic_errors/8cb9c46c57c8.jpg)

**Error 1:** one column was cut into two

Before:

| | |
|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… | \<\< |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |
| D6087 - Implant supported crown - noble alloys. D6088 - Implant supported crown - titani… |  |

After:

| | | |
|---|---|---|
| Amounts which you are required to pay as shown below in the Schedule of Benefits are bas… |  |  |
| What Are the Procedure Codes, Benefit Description and Frequency Limitations? | Benefits The Amount You Pay Which | May Include a Co-insurance or Co-Payment. |
| D6087 - Implant supported crown - noble alloys. D6088 - Implant supported crown - titani… |  |  |

### Test 156: MemberBenefitTable.pdf, page 10

**Kind:** Words missing or doubled

![test page 156 with red boxes](synthetic_errors/4fd594de01b0.jpg)

**Error 1:** these words were removed everywhere on the page: Someone help to with you

### Test 157: MS-CAN-Member-Handbook.pdf, page 23

**Kind:** No stored text, picture only

![test page 157 with red boxes](synthetic_errors/87aad413817d.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture

### Test 158: NY_EP_Subscriber_Contract_3_ES_2026.pdf, page 114

**Kind:** No stored text, picture only

![test page 158 with red boxes](synthetic_errors/2a7cc10cf238.jpg)

**Error 1:** all stored words and the whole draft were removed, so the model has only the picture
