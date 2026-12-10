#!/bin/bash
# Run on the CURRENT Colab VM (in the terminal): saves the Docling model cache and a wheelhouse to the bucket so a fresh VM
# (e.g. a G4) can start with no Hugging Face download and no PyPI traffic.  Needs `auth.authenticate_user()` done once.
B=gs://united-tablepages-1796831910
cd /content
if gcloud storage ls $B/cache/models_cache.tgz >/dev/null 2>&1; then echo "== model cache already in the bucket: skipped"; else
echo "== model cache sizes"; du -sh ~/.cache/huggingface ~/.cache/docling 2>/dev/null
DIRS=$(cd ~ && ls -d .cache/huggingface .cache/docling 2>/dev/null | tr '\n' ' ')
echo "== tar $DIRS"
tar -C ~ -cf - $DIRS | gzip -1 > /content/models_cache.tgz
ls -l /content/models_cache.tgz
gcloud storage cp /content/models_cache.tgz $B/cache/models_cache.tgz 2>&1 | tail -1
fi
echo "== wheelhouse (torch/nvidia/triton left out: the G4 image brings its own torch for its GPU)"
REQ=(docling-serve "docling-slim[standard,service-client,models-remote,format-opendocument] @ git+https://github.com/dougc333/docling@main")
pip install -q --dry-run --ignore-installed --report /tmp/report.json "${REQ[@]}" > /tmp/dry.log 2>&1 || { tail -5 /tmp/dry.log; echo PREP_FAILED_DRYRUN; exit 1; }
python - <<'PY'
import json
r = json.load(open("/tmp/report.json"))
skip_exact = {"torch", "torchvision", "torchaudio", "triton"}
lines, skipped = [], []
for it in r["install"]:
    n = it["metadata"]["name"].lower().replace("_", "-")
    if n in skip_exact or n.startswith("nvidia-"):
        skipped.append(n); continue
    di = it["download_info"]
    if "vcs_info" in di:
        lines.append(f'{n} @ git+{di["url"]}@{di["vcs_info"]["commit_id"]}')
    else:
        lines.append(f'{n}=={it["metadata"]["version"]}')
open("/content/wheel_reqs.txt", "w").write("\n".join(lines) + "\n")
print(len(lines), "packages to download; skipped:", sorted(skipped))
PY
mkdir -p wheels
pip download -q --no-deps -d wheels -r /content/wheel_reqs.txt 2>&1 | tail -3
cp /content/wheel_reqs.txt wheels/
du -sh wheels; ls wheels | wc -l
tar -C /content -cf /content/wheels.tar wheels
gcloud storage cp /content/wheels.tar $B/cache/wheels.tar 2>&1 | tail -1
gcloud storage ls -l $B/cache/ 
echo PREP_DONE
