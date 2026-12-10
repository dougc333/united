"""Open the first PDFs of todo_pages.json one at a time with pypdfium2 and extract their first table page, on Colab."""
import io, json
import pypdfium2 as pdfium
todo = json.load(open("/content/todo_pages.json"))
ok = bad = 0
first = None
for j in todo[:80]:
    try:
        d = pdfium.PdfDocument("/content/work/" + j["source"])
        n = pdfium.PdfDocument.new()
        n.import_pages(d, [j["pages"][0] - 1])
        b = io.BytesIO()
        n.save(b)
        ok += 1
    except Exception as e:
        bad += 1
        first = first or (j["source"], str(e)[:150])
print("single-thread: ok", ok, "bad", bad, first)
