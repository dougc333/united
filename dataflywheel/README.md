Dataflywheel is a proven strategy to increase the performance of smaller models when there is a dataset of similar pages. If there are >10k pages and all the tables are similar then we can use a 9B model plus custom harness to outperfrom an opus model. 

| Case | Training data | Result |
|---|---|---|
| [NVIDIA's internal assistant](https://arxiv.org/html/2510.27051v1), a real flywheel | About 410 examples (60% of 685), to send questions to the right expert | 8B model matched the 70B, 96% |
| [AWS, invoices](https://aws.amazon.com/blogs/machine-learning/fine-tune-vlms-for-multipage-document-to-json-with-sagemaker-ai-and-swift/) | 300 invoices from a set with 50 layouts | 98% accuracy, 3B model |
| [Table pictures to HTML](https://towardsdatascience.com/how-i-fine-tuned-granite-vision-2b-to-beat-a-90b-model-insights-and-lessons-learned/) | 10,000 tables | Score up 21 points to 0.77, ahead of a 90B model |
| [Handwritten Bengali land records](https://arxiv.org/pdf/2611.38024) | 6,000, then 20,000, then 41,000 pages | 93.0%, 94.7%, 95.0% |
| [olmOCR 2, general PDFs](https://arxiv.org/html/2510.19817v1) | 268,000 pages, plus 2,186 synthetic ones | Table score 84.9, up from 62.3 in its first version |
| [TRivia, tables of all kinds](https://arxiv.org/html/2512.01248v1) | 750,000 labeled tables, plus 48,000 unlabeled | About 1 point ahead of Gemini 2.5 Pro, 3B model |



one strategy for generating a dataset is to use the output of pymupdf and docling to create when the tables are equal which gives a correct dataset. 

here are teh results. 

9B colab: 802 pages were enough to cut wrong test pages by 73%.

Code generation
http://127.0.0.1:8531/#/