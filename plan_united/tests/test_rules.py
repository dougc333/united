"""Rules that need no PDF and no AI.  Run: python tests/test_rules.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import checks
import codes
import fix_loop
import policy_rules
import table_notes
import sections
from blocks import in_reading_order, join, read_across
from page_html import page_html
from read_pymupdf import list_levels


def b(i, type, text="", **more):
    return {"id": f"b{i}", "type": type, "text": text, "box": [0, i * 20, 100, i * 20 + 10], "size": 10, **more}


def test_join():
    assert join("see http://www.example.org/general/about/maacsubco", "mmittees/0036.htm now") == "see http://www.example.org/general/about/maacsubcommittees/0036.htm now"
    assert join("visit http://www.example.org/general/about", "or call us") == "visit http://www.example.org/general/about or call us"
    assert join("self-", "help") == "self-help"


def test_merged_cells():
    page = page_html([b(1, "table", rows=[["", "Medical", "Mental health"], ["Fee", "Same for both", "<<"], ["^^", "10", "20"]])], "t", 1)
    assert "colspan=2" in page and "rowspan=2" in page and "&lt;&lt;" not in page
    c = sections.chunks({1: page}, "d")[0]
    assert c["text"].split("\n") == ["Fee; Medical / Mental health: Same for both", "Fee; Medical: 10; Mental health: 20"]


def test_state_machine():
    one = [b(1, "heading", "Exclusions", size=16), b(2, "paragraph", "We will not pay for:"), b(3, "item", "Surgery, except:", marker="1.", level=1),
           b(4, "item", "emergency", marker="a.", level=2), b(5, "paragraph", "This sentence runs over the"), b(6, "footer", "Page 1")]
    two = [b(1, "paragraph", "end of the page."), b(2, "heading", "Limits", size=12), b(3, "paragraph", "One visit."), b(4, "heading", "Claims", size=16), b(5, "paragraph", "Send the form.")]
    got = sections.chunks({1: page_html(one, "t", 1), 2: page_html(two, "t", 2)}, "d")
    assert [c["path"] for c in got] == [["Exclusions"], ["Exclusions", "Limits"], ["Claims"]]
    assert "runs over the end of the page." in got[0]["text"] and got[0]["pages"] == [1, 2] and "Page 1" not in got[0]["text"]
    long = [b(1, "paragraph", "We will not pay for:")] + [b(i, "item", f"thing {i} " + "x" * 300, marker="-", level=1) for i in range(2, 12)]
    got = sections.chunks({1: page_html(long, "t", 1)}, "d")
    assert len(got) > 1 and all(c["lead"] == "We will not pay for:" for c in got[1:])


def test_one_drug_a_line():
    cell = "abc oral (generic for ABC) - Tier 1; QL DEF - Tier 2; PA; ^; QL ghi - Tier 1; Members >= 8 years of age will require PA; QL; AL jkl - Tier 1"
    new, changed = table_notes.drug_lines([b(1, "table", rows=[["Preferred Agents", "Non-Preferred Agents"], [cell, ""]])])
    assert changed == ["b1"] and [l.split(" ")[0] for l in new[0]["rows"][1][0].split("\n")] == ["abc", "DEF", "ghi", "jkl"]


def test_policy_rules():
    table = b(1, "table", rows=[["Common Medical Event", "Services You May Need", "What You Will Pay", "<<", "Limitations"], ["^^", "^^", "Network Provider", "Out-of-Network Provider", "^^"],
                                ["If you visit a doctor", "Specialist visit", "$40 copay", "Not covered", "Prior authorization needed"], ["^^", "Lab test", "$0", "50% coinsurance", "None"]])
    m = policy_rules.Machine("x-SBC.pdf", {1: [{**table, "indent": [0, 0, 0, 0]}]}, []).run()
    found = {(r["service"], r["tier"]): r["wording"] for r in m.rules if r["kind"] in ("cost", "not covered")}
    assert not m.unread and found["Specialist visit", "Network Provider"] == "$40 copay" and found["Specialist visit", "Out-of-Network Provider"] == "Not covered"
    assert found["Lab test", "Out-of-Network Provider"] == "50% coinsurance" and all(r["benefit"] == "If you visit a doctor" for r in m.rules)


def test_numbers_come_from_the_pdf():
    printed = "Health Plan (80840) Group Number: KYXXX Medicaid ID: A999999991 copay $15 Rx PCN: KYPROD1"
    new, done, left = codes.snap([b(1, "table", rows=[["Health Plan (08640)", "Medicaid ID: A99999991"], ["Rx PCN: KYPROC1", "copay $10"]])], printed)
    assert new[0]["rows"] == [["Health Plan (80840)", "Medicaid ID: A999999991"], ["Rx PCN: KYPROD1", "copay $10"]] and len(done) == 3 and left == ["$10"]


def test_lists_side_by_side():
    item = lambda i, x, y, t: {**b(i, "item", t), "box": [x, y, x + 80, y + 10], "indent": x, "marker": "\u2022"}  # noqa: E731
    page = [{**b(9, "heading", "Services"), "box": [50, 80, 300, 92]}] + [item(k * 4 + r, 50 + 120 * k, 100 + 12 * r, f"{k}{r}") for r in range(4) for k in range(3)]
    done = in_reading_order(page)
    list_levels(done)
    assert [x["text"] for x in done[1:]] == [f"{k}{r}" for k in range(3) for r in range(4)] and {x["level"] for x in done[1:]} == {1}
    assert not read_across(done) and read_across(page)


def test_edits_cannot_invent():
    blocks = [b(1, "paragraph", "You pay $10 for a visit")]
    printed = "You pay $10 for a visit"
    same, refused = fix_loop.apply_edits(blocks, [{"op": "text", "id": "b1", "text": "You pay $15 for a visit"}], printed, True)
    assert same == blocks and refused
    new, refused = fix_loop.apply_edits(blocks, [{"op": "type", "id": "b1", "type": "heading", "level": 2}], printed, True)
    assert new[0]["type"] == "heading" and not refused


for name, f in list(globals().items()):
    if name.startswith("test_"):
        f()
        print("ok", name)
