# Base Template Configuration by Group

| Base template (`configs/templates/*.json`) | Key configuration settings | Groups 01–30 | Groups 31–60 |
|---|---|---:|---:|
| `single-column-text.json` | `strategy: "lines"`; figure: `auto` (`mask: false`) | **15:** 01–09, 11–12, 18, 20, 22, 26 | **2:** 59, 60 *(fallback)* |
| `two-column-text.json` | `strategy: "lines"`; figure: `auto` (`mask: false`) | **12:** 10, 13–17, 19, 21, 23–24, 28–29 | **1:** 39 |
| `graphic-heavy.json` | `stages: ["figures", "tables", ...]`; figure: `always`; `mask_before_tables: true`; `min_drawings: 40` | **3:** 25, 27, 30 | **8:** 31, 33, 35–37, 40, 45–46 |
| `table-heavy.json` | `strategy: "lines"`; `min_drawings: 4`; looser merge: `0.78/0.22` | **0** | **11:** 32, 34, 38, 41–44, 48, 50–52 |
| `fillable-form.json` | `stages: ["forms", "tables", ...]`; `fallback_horizontal_lines: false`; figure: `off` | **0** | **3:** 47, 53, 54 |
| `scanned-image-only.json` | `stages: ["ocr", "figures", "tables", ...]`; `strategy: "text"`; `ocr.min_words: 10` | **0** | **5:** 49, 55–58 |

## Totals

| Group range | Template assignments |
|---|---:|
| Groups 01–30 | 30 |
| Groups 31–60 | 30 |
| **Total** | **60** |
