#!/usr/bin/env python3
"""Hand-tuned HTML for the table-heavy pages (5,6,7,10,11,12,13,14,29,39)."""
import os
HERE = os.path.dirname(os.path.abspath(__file__))

CSS = """
*{box-sizing:border-box}
body{margin:0;background:#e8e8ee;font-family:Georgia,'Times New Roman',serif;color:#3b3654}
.page{box-shadow:0 2px 18px rgba(0,0,0,.18);background:#fff;width:820px;max-width:calc(100vw - 24px);
  min-height:1140px;margin:0 auto 28px;padding:42px 48px}
.page-top{display:flex;justify-content:space-between;font-family:'Helvetica Neue',Arial,sans-serif;
  font-size:11px;letter-spacing:1px;color:#7b6f9b;text-transform:uppercase;border-bottom:3px solid #2f2a5a;padding-bottom:10px}
h1.title{font-family:Georgia,serif;font-size:36px;line-height:1.1;color:#2f2a5a;margin:26px 0 8px;font-weight:700}
h2.sub{font-family:'Helvetica Neue',Arial,sans-serif;font-size:18px;font-weight:700;color:#2f2a5a;margin:20px 0 6px;line-height:1.3}
p.body{font-family:'Helvetica Neue',Arial,sans-serif;font-size:14px;line-height:1.6;color:#4a4663;margin:10px 0;max-width:66ch}
p.foot{font-family:'Helvetica Neue',Arial,sans-serif;font-size:11.5px;line-height:1.55;color:#6a6580;margin:12px 0}
.band{background:#c8e8e0;color:#22244a;font-family:'Helvetica Neue',Arial,sans-serif;font-weight:700;
  font-size:14.5px;padding:9px 14px;margin:20px 0 0;letter-spacing:.2px;border-top:1px solid #b0d8cc;border-bottom:1px solid #b0d8cc}
table.grid{width:100%;border-collapse:collapse;font-family:'Helvetica Neue',Arial,sans-serif;font-size:13px;margin:0 0 4px;table-layout:auto}
table.grid td{padding:9px 11px;border-bottom:1px solid #d7d4e4;vertical-align:top;color:#3a3652;line-height:1.45}
table.grid tr:last-child td{border-bottom:1px solid #b9b4cc}
table.grid tr:nth-child(even) td{background:#fbfafc}
td.lbl{font-weight:700;color:#2f2a5a;background:#f6f4fb}
td.full td, td.full{background:#fbfafc;font-weight:400}
.section{font-family:'Helvetica Neue',Arial,sans-serif;font-weight:700;color:#2f2a5a;font-size:13.5px;
  padding:9px 11px;border-bottom:1px solid #d7d4e4;line-height:1.4}
.sig-line{border-bottom:1.5px solid #6a6580;height:34px}
.sig-note{font-size:11px;color:#8a85a0;margin-top:5px;font-family:'Helvetica Neue',Arial,sans-serif}
.checklist{list-style:none;padding:0;margin:10px 0;font-family:'Helvetica Neue',Arial,sans-serif;font-size:14px;line-height:1.9;color:#32243a}
.checklist li::before{content:'☐ ';font-size:1.15em;color:#2f2a5a}
.pagenum{text-align:center;font-family:'Helvetica Neue',Arial,sans-serif;font-size:11px;color:#9a95ae;padding-top:16px;letter-spacing:1px}
.form-note{font-family:'Helvetica Neue',Arial,sans-serif;font-size:13px;color:#2f2a5a;font-weight:700;margin:18px 0 4px}
"""

def page(n, total, content):
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Page {n} of {total} — UHC Dual Complete HI-S001</title>
<style>{CSS}</style>
</head>
<body>
<div class="page">
  <div class="page-top"><span>UHC Dual Complete HI-S001 (PPO D-SNP)</span><span>Page {n} of {total}</span></div>
  {content}
  <div class="pagenum">— {n} —</div>
</div>
</body></html>"""

def band(t): return f'<div class="band">{t}</div>'
def th(c): return f'<th class="lbl">{c}</th>'
def td(c): return f'<td>{c}</td>'
def td_lbl(c): return f'<td class="lbl">{c}</td>'
def tr(*cells):
    return "<tr>" + "".join(cells) + "</tr>"
def secrow(label):
    return f'<tr><td class="section" colspan="4">{label}</td></tr>'
def body_row(lbl, net, oet=""):
    return tr(td_lbl(lbl), td(net), td(oet))
def table_open(cls="grid"): return f'<table class="{cls}">'
def table_close(): return "</table>"

# ---------- content builders ----------
def s5():
    rows = [
        "<tr>"+td_lbl("")+td("In-network")+td("Out-of-network")+"</tr>",
        tr(td_lbl("Annual out-of-pocket maximum (The most you may pay in a year for covered medical care)"), td("$0 In-network"), td("$0 combined in and out-of-network")),
        secrow("Doctor's office visit"),
        body_row("Primary care provider (PCP)", "$0 copay", "$0 copay"),
        body_row("Specialist", "$0 copay (no referral needed)", "$0 copay (no referral needed)"),
        body_row("Virtual visits", "$0 copay to talk with a network telehealth provider online through live audio and video", ""),
        body_row("Preventive services", "$0 copay", "$0 copay"),
        body_row("Inpatient hospital care", "$0 copay per stay for unlimited days", "$0 copay per stay for unlimited days"),
        body_row("Skilled nursing facility (SNF)", "$0 copay per day: days 1-100", "$0 copay per day: days 1-100"),
        body_row("Outpatient hospital, including surgery", "$0 copay", "$0 copay"),
    ]
    tbl = table_open() + "\n".join(rows) + table_close()
    cost = table_open() + "\n".join([
        "<tr>"+td("<strong>If you have full Medicaid benefits, you will pay $0 for your Medicare-covered services. If your eligibility for Medicaid or “Extra Help” changes, your cost sharing and premium may change.</strong>")+"</tr>",
        tr(td_lbl("Monthly plan premium"), td("$0")),
    ]) + table_close()
    title = """<h1 class="title">Benefit Highlights</h1>
<h2 class="sub">UHC Dual Complete HI-S001 (PPO D-SNP)</h2>
<p class="body">This is a short description of your 2025 plan benefits. The values shown in-network are for those with Medicare Parts A and B cost sharing that may be covered by the state. Cost share may vary depending on your individual Medicaid eligibility. For complete information, please refer to your Summary of Benefits or Evidence of Coverage. Limitations, exclusions, and restrictions may apply.</p>"""
    return title + band("Plan costs") + cost + band("Medical benefits") + tbl

def s6():
    rows = [
        "<tr>"+td_lbl("")+td("In-network")+td("Out-of-network")+"</tr>",
        secrow("Outpatient mental health"),
        body_row("Group therapy", "$0 copay", "$0 copay"),
        body_row("Individual therapy", "$0 copay", "$0 copay"),
        body_row("Virtual visits", "$0 copay to talk with a network telehealth provider online through live audio and video", ""),
        body_row("Diabetes monitoring supplies", "$0 copay for covered brands", "$0 copay"),
        body_row("Diagnostic radiology services (such as MRIs, CT scans)", "$0 copay", "$0 copay"),
        body_row("Diagnostic tests and procedures (non-radiological)", "$0 copay", "$0 copay"),
        body_row("Lab services", "$0 copay", "$0 copay"),
        body_row("Outpatient x-rays", "$0 copay", "$0 copay"),
        body_row("Ambulance", "$0 copay for ground or air", "$0 copay for ground or air"),
        body_row("Emergency care", "$0 copay (worldwide)", "$0 copay (worldwide)"),
        body_row("Urgently needed services", "$0 copay (worldwide)", ""),
    ]
    tbl = table_open() + "\n".join(rows) + table_close()
    beyond = [
        "<tr>"+td_lbl("")+td("In-network")+td("Out-of-network")+"</tr>",
        body_row("Routine physical", "$0 copay, 1 per year*", "30% coinsurance, 1 per year*"),
        body_row("Dental - preventive", "$0 copay for exams, cleanings, X-rays and fluoride*", "$0 copay for exams, cleanings, X-rays and fluoride*"),
        body_row("Dental - comprehensive", "$0 copay for comprehensive dental services*", "$0 copay for comprehensive dental services*"),
        body_row("Dental - benefit limit", "$2,500 combined limit on all covered dental services*", ""),
        body_row("Fitness program", "$0 copay, which includes a free gym membership, online fitness classes, and memory activities.", ""),
    ]
    tbl2 = table_open() + "\n".join(beyond) + table_close()
    return band("Medical benefits") + tbl + '<p class="foot">Medicaid coverage of out-of-network medical benefits may vary depending on your Medicaid eligibility category. For complete information please refer to your Evidence of Coverage.</p>' + band("Benefits and services beyond Original Medicare") + tbl2

def s7():
    beyond = [
        "<tr>"+td_lbl("")+td("In-network")+td("Out-of-network")+"</tr>",
        body_row("Routine transportation", "$0 copay for 24 one-way trips to or from grocery stores and pharmacies*", "75% coinsurance*"),
        body_row("Foot care - routine", "$0 copay, 4 visits per year*", "30% coinsurance, 4 visits per year*"),
        body_row("Routine chiropractic services", "$0 copay, 20 visits per year*", "30% coinsurance, 20 visits per year*"),
        body_row("Routine acupuncture services", "$0 copay, 20 visits per year*", "30% coinsurance, 20 visits per year*"),
        body_row("Food, over-the-counter (OTC) and utility bill credit", "$103 credit every month to buy covered OTC products. Qualifying members can also use this credit to buy covered healthy food or pay certain utility bills.", ""),
        body_row("Rewards", "Earn up to $165 in rewards when you get started in January³$5 Meet your 2025 UCard, $15 Annual Physical or Wellness Visit, $10 each month Get Moving, $10 Connect with others, $10 Health Assessment, $5 Flu Shot", ""),
    ]
    tbl = table_open() + "\n".join(beyond) + table_close()
    rx = [
        tr(td_lbl("Deductible"), td("$0")),
        "<tr>"+td_lbl("Initial Coverage")+td("30-day or 100-day supply from retail or mail order network pharmacy")+"</tr>",
        tr(td_lbl("All covered drugs¹"), td("$0 copay<br>(Some covered drugs are limited to a 30-day supply)")),
    ]
    tbl2 = table_open() + "\n".join(rx) + table_close()
    return band("Benefits and services beyond Original Medicare") + tbl + '<p class="foot">*Benefits are combined in and out of network</p>'
    + "<h2 class=\"sub\">Good news for 2025</h2>"
    + "<p class=\"body\">The Coverage Gap, or “donut hole”, has been eliminated and your out-of-pocket maximum cost is lower than ever. That means you’re more protected from high drug costs in 2025.</p>"
    + band("Prescription drugs") + tbl2
    + "<p class=\"foot\">¹You will pay a maximum of $0 for each 1-month supply of Part D covered insulin drugs.</p>"

def s10():
    rows = [
        "<tr>"+td_lbl("")+td("In-network")+td("Out-of-network")+"</tr>",
        tr(td_lbl("Monthly plan premium"), td("$0<br><span class='foot' style='font-size:11px'>You may need to continue to pay your Medicare Part B premium</span>"), td("")),
        tr(td_lbl("Annual medical deductible"), td("Your medical deductible is $0 or $257 combined in and out-of-network for covered medical services you receive from providers. Until you have paid the deductible amount, you must pay the full cost of your covered medical services."), td("")),
        tr(td_lbl("Maximum out-of-pocket amount (does not include prescription drugs)"), td("$0"), td("$0 or $14,000")),
        tr(td_lbl(""), td("This is the most you will pay out-of-pocket each year for Medicare-covered services and supplies received from network providers."), td("This is the most you will pay out-of-pocket each year for Medicare-covered services and supplies received from any provider.")),
        tr(td_lbl("Medicare cost-sharing"), td("If you have full Medicaid benefits, you will pay $0 for your Medicare-covered services as noted by the cost-sharing in this chart."), td("If you have full Medicaid benefits and your provider accepts Medicaid, you will pay $0 for your Medicare-covered services. Otherwise, you will pay the cost-sharing amount as noted in this chart.")),
    ]
    title = """<h1 class="title">Summary of Benefits</h1>
<h2 class="sub">January 1, 2025 - December 31, 2025</h2>
<p class="body">This is a summary of what we cover and what you pay. For a complete list of covered services, limitations and exclusions, review the Evidence of Coverage (EOC) at MyUHC.com/<strong>CommunityPlan</strong> or call Customer Service for help. After you enroll in the plan, you will get more information on how to view your plan details online.</p>
<h2 class="sub">UHC Dual Complete HI-S001 (PPO D-SNP)</h2>"""
    return title + band("Medical premium, deductible and limits") + table_open() + "\n".join(rows) + table_close()

def s11():
    rows = [
        "<tr>"+td_lbl("")+td("In-network")+td("Out-of-network")+"</tr>",
        tr(td_lbl("Inpatient hospital care²"), td("$0 copay per stay"), td("$0 copay or 30% coinsurance per stay")),
        '<tr><td class="section" colspan="3" style="font-weight:400;background:#fff">Our plan covers an unlimited number of days for an inpatient hospital stay.</td></tr>',
        secrow("Outpatient hospital"),
        body_row("Ambulatory surgical center (ASC)³", "$0 copay", "$0 copay or 30% coinsurance"),
        body_row("Outpatient hospital, including surgery²", "$0 copay", "$0 copay or 30% coinsurance"),
        body_row("Outpatient hospital observation services³", "$0 copay", "$0 copay or 30% coinsurance"),
        secrow("Doctor visits"),
        body_row("Primary care provider", "$0 copay", "$0 copay or 30% coinsurance"),
        body_row("Specialists²", "$0 copay", "$0 copay or 30% coinsurance"),
        body_row("Virtual medical visits", "$0 copay to talk with a network telehealth provider online through live audio and video", ""),
        secrow("Preventive services"),
        body_row("Routine physical", "$0 copay, 1 per year*", "30% coinsurance, 1 per year*"),
        body_row("Medicare-covered", "$0 copay", "$0 copay - 30% coinsurance (depending on the service)"),
        tr(td_lbl(""), td("• Abdominal aortic aneurysm screening<br>• Alcohol misuse counseling<br>• Annual wellness visit<br>• Bone mass measurement<br>• Breast cancer screening (mammogram)<br>• Cardiovascular disease (behavioral therapy)<br>• Cardiovascular screening"), td("• Cervical and vaginal cancer screening<br>• Colorectal cancer screenings (colonoscopy, fecal occult blood test, flexible sigmoidoscopy)<br>• Depression screening<br>• Diabetes screenings and monitoring<br>• Hepatitis C screening<br>• HIV screening")),
    ]
    return band("Medical benefits") + table_open() + "\n".join(rows) + table_close()

def s12():
    rows = [
        "<tr>"+td_lbl("")+td("In-network")+td("Out-of-network")+"</tr>",
        tr(td_lbl(""), td("• Lung cancer with low dose computed tomography (LDCT) screening<br>• Medical nutrition therapy services<br>• Medicare Diabetes Prevention Program (MDPPP)<br>• Obesity screenings and counseling<br>• Prostate cancer screenings (PSA)"), td("• Sexually transmitted infections screenings and counseling<br>• Tobacco use cessation counseling (counseling for people with no sign of tobacco-related disease)<br>• Vaccines, including those for the flu, Hepatitis B, pneumonia, or COVID-19<br>• Welcome to Medicare® preventive visit (one-time)")),
        '<tr><td class="section" colspan="3" style="font-weight:400;background:#fff">Any additional preventive services approved by Medicare during the contract year will be covered. This plan covers preventive care screenings and annual physical exams at 100% when you use in-network providers.</td></tr>',
        secrow("Emergency care"),
        tr(td_lbl(""), td("$0 copay (worldwide) per visit. If you are admitted to the hospital within 24 hours, you pay the inpatient hospital copay instead of the Emergency Care copay. See the “Inpatient Hospital Care” section of this booklet for other costs."), td("")),
        body_row("Urgently needed services", "$0 copay (worldwide) per visit", ""),
        secrow("Diagnostic tests, lab and radiology services, and X-rays"),
        body_row("Diagnostic radiology services (e.g. MRI, CT scan)²", "$0 copay", "$0 copay or 30% coinsurance"),
        body_row("Lab services³", "$0 copay", "$0 copay"),
        body_row("Diagnostic tests and procedures³", "$0 copay", "$0 copay or 30% coinsurance"),
        body_row("Therapeutic radiology²", "$0 copay", "$0 copay or 30% coinsurance"),
        body_row("Outpatient X-rays³", "$0 copay", "$0 copay or 30% coinsurance"),
        secrow("Hearing services"),
        body_row("Exam to diagnose and treat hearing and balance issues³", "$0 copay", "$0 copay or 30% coinsurance"),
    ]
    return band("Medical benefits") + table_open() + "\n".join(rows) + table_close()

def s13():
    rows = [
        "<tr>"+td_lbl("")+td("In-network")+td("Out-of-network")+"</tr>",
        tr(td_lbl("🦷 Routine dental benefits"), td("Preventive and comprehensive³"), td("$2,500 allowance for all covered dental services*"), td("$0 copay for covered preventive and comprehensive services like cleanings, fillings and crowns<br>• No annual deductible<br>• Access to one of the largest national dental networks<br>• Freedom to see any dentist")),
        secrow("Vision services"),
        body_row("Exam to diagnose and treat diseases and conditions of the eye³", "$0 copay", "$0 copay or 30% coinsurance"),
        body_row("Eyewear after cataract surgery", "$0 copay", "$0 copay"),
        secrow("Mental health"),
        tr(td_lbl("Inpatient visit⁴"), td("$0 copay per stay"), td("$0 copay or 30% coinsurance per stay")),
        '<tr><td class="section" colspan="3" style="font-weight:400;background:#fff">Our plan covers 90 days for an inpatient hospital stay</td></tr>',
        body_row("Outpatient group therapy visit²", "$0 copay", "$0 copay or 30% coinsurance"),
        body_row("Outpatient individual therapy visit²", "$0 copay", "$0 copay or 30% coinsurance"),
        body_row("Virtual mental health visits", "$0 copay to talk with a network telehealth provider online through live audio and video", ""),
        secrow("Skilled nursing facility (SNF)²"),
        tr(td_lbl(""), td("Our plan covers up to 100 days in a SNF.<br>$0 copay per day: days 1-100"), td("$0 copay or 30% coinsurance per stay, up to 100 days")),
        secrow("Outpatient rehabilitation services"),
        body_row("Physical therapy and speech and language therapy visit²", "$0 copay", "$0 copay or 30% coinsurance"),
        body_row("Occupational Therapy Visit²", "$0 copay", "$0 copay or 30% coinsurance"),
    ]
    return band("Medical benefits") + table_open() + "\n".join(rows) + table_close()

def s14():
    rows = [
        "<tr>"+td_lbl("")+td("In-network")+td("Out-of-network")+"</tr>",
        body_row("Virtual medical visits", "$0 copay to talk with a network telehealth provider online through live audio and video", ""),
        secrow("Ambulance²"),
        tr(td_lbl(""), td("$0 copay for ground<br>$0 copay for air<br><span class='foot' style='font-size:11px'>Your provider must obtain prior authorization for non-emergency transportation.</span>"), td("$0 copay or 20% coinsurance for ground<br>$0 copay or 20% coinsurance for air")),
        secrow("Routine transportation"),
        body_row("", "$0 copay for 24 one-way trips to or from grocery stores and pharmacies*", "75% coinsurance*"),
        secrow("Medicare Part B prescription drugs²"),
        body_row("Chemotherapy drugs²", "$0 copay", "$0 copay or 20% coinsurance"),
        body_row("Part B covered insulin²", "$0 copay", "$0 copay or 20% coinsurance"),
        body_row("Other Part B drugs²", "$0 copay", "$0 copay or 20% coinsurance"),
        '<tr><td class="section" colspan="3" style="font-weight:400;background:#fff">Part B drugs may be subject to Step Therapy. See your Evidence of Coverage for details.</td></tr>',
    ]
    rx = [
        tr(td_lbl("Deductible"), td("$0")),
        tr(td_lbl("Initial Coverage"), td("30-day^ or 100-day supply from a retail or mail order network pharmacy")),
        tr(td_lbl("All covered drugs³"), td("$0 copay"), td("(Some covered drugs are limited to a 30-day supply)")),
    ]
    rx_tbl = table_open() + "\n".join(rx) + table_close()
    return band("Medical benefits") + table_open() + "\n".join(rows) + table_close()
    + "<h2 class=\"sub\">Good news for 2025</h2>"
    + "<p class=\"body\">The Coverage Gap, or “donut hole”, has been eliminated and your out-of-pocket maximum cost is lower than ever. That means you’re more protected from high drug costs in 2025.</p>"
    + band("Prescription drugs") + rx_tbl
    + "<p class=\"foot\">*Members living in long-term care facilities pay the same for a 31-day supply as a 30-day supply at a retail pharmacy.<br>³You will pay a maximum of $0 for each 1-month supply of Part D covered insulin drugs.</p>"

def s29():
    checklist = """<ul class="checklist">
<li>Medicare Advantage (Part C) plans and cost plans &nbsp;&nbsp;☐ Dental, vision, hearing products</li>
<li>Standalone Medicare prescription drug (Part D) plans &nbsp;&nbsp;☐ Hospital indemnity products</li>
<li>Medicare Supplement (Medigap) products</li>
</ul>"""
    sig_band = '<div class="band">Beneficiary or authorized representative signature and signature date:</div>'
    table = table_open() + "\n".join([
        tr(td_lbl("Signature of beneficiary/authorized representative"), td("Today’s date")),
        tr(td("<div class='sig-line'></div>"), td("MM - DD - YYYY")),
    ]) + table_close()
    rep_table = table_open() + "\n".join([
        tr(td_lbl("Name (First and Last)"), td("Relationship to beneficiary")),
        tr(td("<div class='sig-line'></div>"), td("<div class='sig-line'></div>")),
    ]) + table_close()
    rep_band = '<div class="band">To be completed by licensed sales representative (please print clearly and legibly)</div>'
    rep_form = table_open() + "\n".join([
        tr(td_lbl("Sales Agent phone"), td("Sales Agent ID")),
        tr(td("<div class='sig-line'></div>"), td("<div class='sig-line'></div>")),
        tr(td_lbl("Beneficiary name (First and Last)"), td("Date of appointment")),
        tr(td("<div class='sig-line'></div>"), td("MM - DD - YYYY")),
        tr(td_lbl("Beneficiary address"), td("")),
        tr(td("<div class='sig-line'></div>"), td("")),
        tr(td_lbl("Initial method of contact"), td("Plan(s) the Sales Agent will represent during the meeting")),
        tr(td("<div class='sig-line'></div>"), td("<div class='sig-line'></div>")),
        tr(td_lbl("Sales Agent signature"), td("")),
        tr(td("<div class='sig-line'></div>"), td("")),
    ]) + table_close()
    return """<h1 class="title" style="font-size:26px">Scope of Appointment Confirmation Form</h1>
<p class="body">Before meeting with a Medicare beneficiary (or their authorized representative), Medicare requires that Sales Agents use this form to ensure your appointment focuses only on the type of plan and products you are interested in. A separate form should be used for each Medicare beneficiary.</p>
<p class="body"><strong>Please check what you want to discuss with the Sales Agent</strong> (See the back of this page for definitions):</p>""" + checklist + """<p class="body">By signing this form, you agree to meet with a Sales Agent to discuss the products checked above. The Sales Agent is either employed or contracted by a Medicare plan and may be paid based on your enrollment in a plan. They do not work directly for the federal government.</p>
<p class="body">Signing this form does not affect your current or future enrollment in a Medicare plan, enroll you in a Medicare plan or obligate you to enroll in a Medicare plan. All information provided on this form is confidential.</p>""" + sig_band + table + """<p class="body">If you are the authorized representative, please sign above and print clearly and legibly below:</p>""" + rep_table + "<div style='margin-top:16px'>" + rep_band + rep_form + "</div>"

def s39():
    form_rows = [
        tr(td_lbl("Applicant 1:"), td("Applicant 2 (if applicable):")),
        tr(td_lbl("Name"), td("Name")),
        tr(td_lbl("Application date&nbsp;&nbsp;-&nbsp;&nbsp;-"), td("Application date&nbsp;&nbsp;-&nbsp;&nbsp;-")),
        tr(td_lbl("Proposed effective date&nbsp;&nbsp;-&nbsp;&nbsp;-"), td("Proposed effective date&nbsp;&nbsp;-&nbsp;&nbsp;-")),
        tr(td_lbl("Plan name"), td("Plan name")),
        tr(td_lbl("Plan type"), td("Plan type")),
        tr(td_lbl("Health plan/PBP number"), td("Health plan/PBP number")),
        tr(td_lbl("Enrollment tracking number (if applicable)"), td("Enrollment tracking number (if applicable)")),
        tr(td_lbl("Call your Licensed Sales Representative if you have any questions:"), td("RxBIN:&nbsp;&nbsp;610097")),
        tr(td_lbl("Representative name and ID number"), td("Rx PCN:&nbsp;&nbsp;9999")),
        tr(td_lbl("Representative phone number"), td("RxGRP:&nbsp;&nbsp;MPDCSHI")),
    ]
    form = table_open() + "\n".join(form_rows) + table_close()
    return """<h1 class="title">2025 Enrollment receipt</h1>
<h2 class="sub" style="font-weight:700">To be completed if enrolling with a Licensed Sales Representative.</h2>
<p class="body">Please use this as your temporary proof of coverage until Medicare has confirmed your enrollment and you receive your UnitedHealthcare UCard². This receipt is not a guarantee of enrollment. This copy is for your records only. Please do not resubmit enrollment.</p>""" + form + """<p class="body">We’re here to help. If you have additional questions, please call Customer Service toll-free at <strong>1-844-560-4944, TTY 711</strong>, 8 a.m.-8 p.m. local time, 7 days a week. <strong>Important reminder</strong> - You don’t need a Medigap or Medicare Supplement insurance plan with a Medicare Advantage plan. If you currently have a Medigap plan, contact the insurer to cancel your plan once your Medicare Advantage plan begins.</p>"""

PAGES = {5:s5, 6:s6, 7:s7, 10:s10, 11:s11, 12:s12, 13:s13, 14:s14, 29:s29, 39:s39}
TOTAL = 52

for n, fn in PAGES.items():
    content = fn()
    with open(os.path.join(HERE, f"page-{n:02d}.html"), "w") as f:
        f.write(page(n, TOTAL, content))
    print("tuned page", n)
