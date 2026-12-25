"""Pack page pictures into a few JSON files for a published page, and the script that loads them when they come into view."""
import base64, json
from PIL import Image


def pack(files, out, n):
    """files: jpg paths in page order -> {stem: (part, width, height)}; writes out/pics-00.json ..."""
    where = {}; size = -(-len(files) // n)
    for old in out.glob("pics-*.json"): old.unlink()
    for k in range(0, len(files), size):
        part = files[k:k + size]; (out / f"pics-{k // size:02d}.json").write_text("[\n" + ",\n".join(json.dumps({"file": f.stem, "jpg": base64.b64encode(f.read_bytes()).decode()}) for f in part) + "\n]\n")
        for f in part: where[f.stem] = (f"{k // size:02d}", *Image.open(f).size)
    return where


# show(img): img has data-file and data-part
SCRIPT = """const parts={},show=async i=>{const p=i.dataset.part;try{const a=await(parts[p]??=fetch(`pics-${p}.json`).then(r=>{if(!r.ok)throw Error(r.status);return r.json()}));i.src='data:image/jpeg;base64,'+a.find(x=>x.file===i.dataset.file).jpg}catch(e){delete parts[p];i.alt='The picture could not be loaded. Reload the page to try again.'}};"""
