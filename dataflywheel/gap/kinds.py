"""What is behind the serious remarks: only the choice of the heading row, only a color, bar or mark not put into words, or a reading error. No model.   python gap/kinds.py NAME"""
import json, re, sys
from pathlib import Path
H = re.compile(r"marked as (?:the |its |a |only )*(?:table.s |column |table )*(?:heading|header|data|column)|(?:as|is) the heading row|title row|marked as headings", re.I); C = re.compile(r"colou?r|arrow|highlight|shad(?:e|ing)|legend|bar (?:values|segments)|checkered", re.I)
def kind(i): return "heading row only" if i["question"] == "table_grid" and H.search(i["why"]) else "color, bar or mark not in words" if C.search(i["why"]) else "footer or date missing" if i["question"] == "complete" and re.search(r"last-updated date|document code", i["why"]) else "reading"
if __name__ == "__main__":
    out = {}
    for f in sorted((Path(__file__).parent / "judged" / sys.argv[1]).glob("*.json")):
        d = json.loads(f.read_text()); k = {kind(i) for i in d["issues"] if i["serious"] and i["check"] != "false" and i["question"] != "levels"} | ({"no answer"} if "no answer" in d["serious"] else set())
        if k: out[d["key"]] = k
    tell = {}
    for p, k in out.items(): tell.setdefault("no answer" if "no answer" in k else "reading" if "reading" in k else " + ".join(sorted(k)), []).append(p)
    for k, v in sorted(tell.items(), key=lambda x: -len(x[1])): print(len(v), k)
    for p, k in out.items():
        if "reading" in k: d = json.loads((Path(__file__).parent / "judged" / sys.argv[1] / (p.replace("/", "__") + ".json")).read_text()); print("  R", p[-40:], [f"{i['question']}: {i['why'][:130]}" for i in d["issues"] if i["serious"] and i["check"] != "false" and i["question"] != "levels" and kind(i) == "reading"][:1])
    print("\nheading-row pages:")
    for p in tell.get("heading row only", []): d = json.loads((Path(__file__).parent / "judged" / sys.argv[1] / (p.replace("/", "__") + ".json")).read_text()); print("  H", p[-40:], [i["why"][:110] for i in d["issues"] if i["serious"]][:2])
