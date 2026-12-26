"""Free tests of the spec check: small made-up tables, no PDF and no model. Run: python tests/test_check_spec.py (or pytest)."""
import sys
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from table_harness.pipelines import check_spec  # noqa: E402
from table_harness.pipelines.drawn_cells import drawn, edges_of  # noqa: E402

SPECS = check_spec.load(Path(__file__).resolve().parents[1] / "specs" / "tables")
GRID = ["CDT", "SHORT DESCRIPTION", "AGE LIMITS", "FREQUENCY LIMITS", "BENEFIT INFORMATION", "CLINICAL CRITERIA"]
PA = next(s for s in SPECS if s["table"] == "pa_criteria")["sequence"]
code = lambda c: [c, "text", "", "", "", ""]  # noqa: E731


def rules(*tables):
    return [f["rule"] for f in check_spec.check_document([(i + 1, "b1", t) for i, t in enumerate(tables)], SPECS)[0]]


def test_unknown_table_is_left_alone():
    found, seen = check_spec.check_document([(1, "b1", [["Name", "Phone"], ["", ""]])], SPECS)
    assert found == seen == []


def test_dental_grid():
    assert rules([GRID, code("D0120"), code("D0140")], [GRID, ["", "", "", "", "goes on", ""], code("D0150")]) == []
    assert rules([GRID, code("D0120"), ["", "", "", "", "cut", ""]]) == ["row cut in two"]
    assert rules([GRID, code("D0140"), code("D0120")]) == ["order"]
    assert rules([GRID, code("D0120"), code("D0120")]) == ["same key twice"]
    assert rules([GRID, code("DO120")]) == ["value does not fit the column"]


def test_waiver():
    assert rules([GRID, code("D7300"), code("D7295")]) == []


def test_pa_criteria():
    whole = [["PA Criteria", "Criteria Details"]] + [[x, "text"] for x in PA]
    assert rules(whole, whole) == []
    assert rules(whole[:5], [[x, "text"] for x in PA[4:]]) == []
    assert rules(whole[:-1], whole) == ["label missing or out of order"]


def test_benefits():
    head = [["Medical benefits", "", ""], ["", "In-network", "Out-of-network"], ["Lab services", "$0 copay", "20% coinsurance"]]
    assert rules(head) == []
    assert rules([*head, ["Emergency care", "$0 copay", "<<"]]) == []
    assert rules([*head, ["Emergency care", "$0 copay", ""]]) == ["one amount missing"]
    assert rules([*head, ["Outpatient mental health Group therapy", "$0 copay", "$0 copay"]]) == ["two labels in one cell"]
    assert rules([*head, ["Doctor’s office visit: Specialist", "$0 copay", "$0 copay"]]) == []          # a sub-row named with its main row
    assert rules([*head, ["Ambulatory Outpatient surgical center hospital (ASC)²", "$0 copay", "$0 copay"]]) == ["two labels in one cell"]


def test_cells():
    faq = [["Frequently asked questions", "Answers"], ["Q1", "A1"]]
    assert rules([*faq, ["Q2", "A2"]]) == []
    assert rules([*faq, ["Q2", ""]]) == ["empty cell"]
    assert rules([faq[0], ["", "the end of an answer from the page before"], ["Q2", "A2"]]) == []
    need = [["Health need or problem", "Services you may need", "Your costs for in-network providers", "Limitations"], ["You want a doctor", "Visits", "$0", ""]]
    assert rules([*need, ["", "", "", "May need prior authorization."]]) == ["row cut in two"]
    plan = [["Cost-Sharing", "Essential Plan 3"], ["Preventive Care", "<<"]]
    assert rules([*plan, ["Vasectomy", "$0"]]) == []
    assert rules([*plan, ["Adult Immunizations Bone Density Testing", "Covered in full Covered in full"]]) == ["several rows in one"]
    policy = [["Covered Health Care Service", "What Is the Co-payment?", "Does the Amount You Pay Apply?", "Does the Annual Deductible Apply?"], ["Lab", "40%", "Yes", "Yes"]]
    assert rules([*policy, ["Hearing Aids", "", "<<", "<<"], ["", "10%", "Yes", "No"]]) == []
    assert rules([*policy, ["", "10%", "Yes", ""]]) == ["part of a row is missing"]


def test_every_kind_is_recognised_and_can_fail():
    """A spec without findings must be able to have one."""
    kinds = {
        "policy_vision": (["Vision Care Service", "What Is the Frequency of Service?", "Benefit - The Amount You Pay"], ["", "Once", "50%"]),
        "policy_dental": (["What Are the Benefit Description and Frequency Limitations?", "Benefits The Amount You Pay"], ["Crown", ""]),
        "medicaid_comparison": (["Benefits", "Medicaid", "UHC Dual Complete"], ["Ambulance", "Covered", ""]),
        "handbook_services": (["Service", "Description", "Coverage/Limitations", "Prior authorization"], ["Care", "text", "text", ""]),
        "drug_alternatives": (["Therapeutic use", "Medication name", "Alternative treatment option(s)"], ["Asthma", "", "QVAR"]),
        "sbc_questions": (["Important Questions", "Answers", "Why This Matters:"], ["Is there a limit?", "", "text"]),
        "sbc_medical_events": (["Common Medical Event", "Services You May Need", "What You Will Pay", "<<", "Limitations"], ["a", "b", "", "No charge", ""]),
    }
    for kind, (head, bad) in kinds.items():
        found, seen = check_spec.check_document([(1, "b1", [head, ["x"] * len(head), bad])], SPECS)
        assert [s for _, _, s in seen] == [kind] and [f["rule"] for f in found] == ["empty cell"], kind


def test_drawn_cells():
    pdf = pymupdf.open()
    page = pdf.new_page()
    for y, xs in ((100, (50, 200, 350, 500)), (130, (50, 200, 350, 500)), (160, (50, 200, 500))):
        for a, b in zip(xs, xs[1:]):
            page.draw_line((a, y), (b, y))
    for y, label in ((120, "Lab services"), (150, "Emergency care")):
        page.insert_text((55, y), label)
        page.insert_text((205, y), "$0 copay")
    say = lambda label, below: drawn(page, edges_of(page), label, "$0 copay", True, below)  # noqa: E731
    assert say("Emergency care", True) == "one cell"
    assert say("Emergency care", False) != "one cell"  # the edge may belong to the row below
    assert say("Lab services", False) == "own cell"


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("passed", name)
