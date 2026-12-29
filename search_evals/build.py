"""Build the search index for the current provider data. Does nothing if it is up to date.  bin/py search_evals/build.py [--force] [--clean: deletes the indexes of older data]"""
import sys

from provider_search import adapters
from provider_search.data import RUNS, SOURCES, index_path, read_only

out = index_path()
if out.exists() and "--force" not in sys.argv:
    print("up to date:", out)
else:
    print(adapters.run_build_index(SOURCES, out))
    from provider_search.pipelines import plans
    print(len(plans.write([r[0] for r in read_only(out).execute("select path from documents")])), "directories with a plan name")
    print(out)
if "--clean" in sys.argv:                          # older indexes can be made again, but a running front end may still use one
    for old in RUNS.glob("index-*.db"):
        if not old.name.startswith(out.stem):
            old.unlink()
