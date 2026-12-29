# How much data a data flywheel needs

Web search of 25 December 2026. Only the NVIDIA case is a data flywheel: errors from real use were collected and used to improve the system. The others were trained on a prepared data set, TRivia and olmOCR 2 in several steps. They show how much data the training step needs. A narrow task can work with a few hundred examples. Reading many kinds of tables as well as a top model took other teams tens of thousands of pages or more.

| Case | Training data | Result |
|---|---|---|
| [NVIDIA's internal assistant](https://arxiv.org/html/2510.27051v1), a real flywheel | About 410 examples (60% of 685), to send questions to the right expert | 8B model matched the 70B, 96% |
| [AWS, invoices](https://aws.amazon.com/blogs/machine-learning/fine-tune-vlms-for-multipage-document-to-json-with-sagemaker-ai-and-swift/) | 300 invoices from a set with 50 layouts | 98% accuracy, 3B model |
| [Table pictures to HTML](https://towardsdatascience.com/how-i-fine-tuned-granite-vision-2b-to-beat-a-90b-model-insights-and-lessons-learned/) | 10,000 tables | Score up 21 points to 0.77, ahead of a 90B model |
| [Handwritten Bengali land records](https://arxiv.org/pdf/2611.38024) (index pages) | 6,000, then 20,000, then 41,000 pages | 93.0%, 94.7%, 95.0% |
| [olmOCR 2, general PDFs](https://arxiv.org/html/2510.19817v1) | 268,000 pages, plus 2,186 synthetic ones | Table score 84.9, up from 62.3 in its first version |
| [TRivia, tables of all kinds](https://arxiv.org/html/2512.01248v1) | 750,000 labeled tables, plus 48,000 unlabeled | About 1 point ahead of Gemini 2.5 Pro, 3B model |

The scores can't be compared with each other, because each case measures something different.

## What this means for the UHC pages

- About 1,300 training pages exist now. That may be enough for a few layouts that repeat, such as the enrollment guides, but not to beat Opus on all tables.
- Estimate, not a measurement: 5,000 to 20,000 varied pages for a fair try on the main table types. In the Bengali case, most of the gain came by 6,000 pages and little after 20,000.
- Synthetic data does work: olmOCR 2 used it for its last training step.
