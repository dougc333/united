# One record per provider

`providers.db` joins the entries of all provider directories into one record per provider. It is built by free code on the Mac and only reads the entries in `providers/out/v3-all` and `providers/out/extra-v3`.

```bash
bin/py provider_records/build.py
```

```bash
bin/py provider_records/check.py 30
```

The build takes about 12 minutes. `report.json` has the counts, also of what was left out and why.

## Which entries belong together

`listings.matched` says how each entry was joined:

| matched | Meaning |
|---|---|
| `npi` | The same NPI. |
| `provider id` | No NPI, but the plan's own 12- or 14-digit ID. Without its last 3 digits, which are the office, 99.3% of these IDs always go with one NPI. The name must share a word as well. |
| `name, address, phone` | No usable ID, but all three are the same. |
| empty | Nothing to join it by, so it is a record of its own. |

A name alone never joins anything. The table `possibly_same` lists people without an NPI who have the same full name as another record in the same state. That is a hint, not a match.

Only entries that pass every check are used.

## Tables

- **providers:** one row per provider.
  - `name` is the name printed in the most directories; `names` has all of them.
  - `kind` is `person`, `organization` or `unclear`. The directories don't print this, so it is estimated from the name.
  - `specialties` is as printed; `specialties_english` is only the first language.
  - `languages` are the provider's own; `languages_staff` are those of staff and interpreters.
  - `new_patients` is `yes`, `no`, `not stated` or `differs by directory`.
  - Lists are JSON, the most frequent value first.
- **offices:** one row per address of a provider, with county, phones, hours, hospitals and `new_patients` for that office.
- **listings:** one row per printed entry, with document, page, and `run` and `row` for the original in `providers/out/<run>/providers.db`.
- **documents:** file, state, title, edition and date as printed, and the general notes.
- **legend:** what each footnote means, per document and kind of page.
- **conflicts:** providers whose names under one NPI share no word. Many are a clinic and its owner.
- **possibly_same:** see above.

## New patients and footnotes

- `new_patients` only says yes or no when the entry or its footnote says so. The general note "Unless noted, all providers accept new patients" is in `documents.rules`, and does not turn "not stated" into "yes".
- `patient_limits` has the printed words, such as "Does Not Accept Male Patients".
- `meanings` are the footnotes printed on the same page. Some directories print them only on every second page; those are in `meanings_from_facing_page`. A code without any printed meaning is in `codes_without_meaning`.

## Known gaps

- Hospital names are split into a list only where the split is certain. Otherwise the text stays as printed.
- `check_specialties.py` lists specialties that look cut or broken.
