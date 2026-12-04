# Token and cost estimate for visual PDF-to-HTML comparison

Estimate date: 2026-11-30

## Corpus size

- Documents: 305
- PDF pages: 1,923
- Visual comparisons: 1,923
- Images sent per comparison: 2 (source PDF page + rendered HTML page)
- Total image inputs: 3,846

This estimate is for a vision-model QA pass that receives the two page images plus a short rubric and returns structured errors. It does not include regenerating HTML, OCR, retries caused by service errors, or a human review session.

## Token assumptions

Exact image tokenization depends on model, resolution, tiling, and detail level, so it cannot be known without recording usage from real calls. The following planning ranges are appropriate for full-page, high-detail comparison:

| Scenario | Input tokens/page | Output tokens/page | Total input | Total output |
|---|---:|---:|---:|---:|
| Low | 4,000 | 250 | 7,692,000 | 480,750 |
| Expected | 6,000 | 400 | 11,538,000 | 769,200 |
| High | 10,000 | 800 | 19,230,000 | 1,538,400 |

The expected 6,000 input tokens/page assumes roughly 2,750 tokens per page image plus 500 prompt/rubric tokens. The estimate treats each page independently so failures can be retried without resending the full document.

## Estimated OpenAI API cost

The calculations use standard API rates published on 2026-11-30. Prices are per 1M tokens and may change. Image inputs to vision-capable flagship models are billed as input tokens. Pricing source: https://developers.openai.com/api/docs/pricing

| Model | Input / 1M | Output / 1M | Low | Expected | High |
|---|---:|---:|---:|---:|---:|
| `gpt-6-luna` | $0.05 | $0.25 | $0.50 | $0.77 | $1.35 |
| `gpt-6.1-terra` | $0.50 | $2.50 | $5.05 | $7.69 | $13.46 |
| `gpt-6.2-sol` | $2.00 | $10.00 | $20.19 | $30.77 | $53.84 |
| `gpt-6.2-astra` | $8.00 | $40.00 | $80.77 | $123.07 | $215.38 |

Formula:

```text
cost = (input_tokens / 1,000,000 × input_rate)
     + (output_tokens / 1,000,000 × output_rate)
```

## Recommended budget

For a first-pass visual comparison, budget approximately:

- **11.54M input tokens**
- **0.77M output tokens**
- **$7.69 using `gpt-6.1-terra`**, or **$30.77 using `gpt-6.2-sol`**

Use a stronger model only for pages flagged by the first pass. Running `gpt-6.2-astra` across every page is estimated at $123.07 for the expected case and is unlikely to be cost-effective as the initial filter.

## Iteration-loop multiplier

If every page is compared repeatedly, multiply the cost by the average number of comparisons:

| Average comparisons/page | Terra expected cost | Sol expected cost | Astra expected cost |
|---:|---:|---:|---:|
| 1.0 | $7.69 | $30.77 | $123.07 |
| 1.5 | $11.54 | $46.16 | $184.61 |
| 2.0 | $15.38 | $61.54 | $246.14 |
| 4.0 maximum | $30.76 | $123.08 | $492.28 |

The realistic total should be closer to 1.0-1.5 comparisons/page if only failed pages are corrected and rechecked.

## Optional source-code context

The generated specs total 3,270,414 bytes and the HTML totals 4,802,005 bytes. Sending all spec JSON and HTML source in addition to the images would add approximately **2.0M text input tokens** using a rough 4-characters/token conversion. That increases expected cost by approximately:

- `gpt-6.1-terra`: +$1.00
- `gpt-6.2-sol`: +$4.00
- `gpt-6.2-astra`: +$16.00

Do not send the full corpus source with every request. Send only the current page's spec/HTML when the visual model needs code-level diagnosis.

## How to obtain the exact number

Run a 25-page stratified pilot containing:

- ordinary single-column pages
- the 12 automated-failure documents
- image-heavy forms
- RTL pages
- two-column pages
- OCR-required pages after OCR

Record API `input_tokens`, `output_tokens`, image dimensions, model, and detail setting for every call. Use the pilot mean and 90th percentile to replace the planning assumptions before running all 1,923 pages.

