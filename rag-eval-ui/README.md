# Hierarchical Stratified RAG Evaluation UI

Standalone React/Vite frontend for exploring corpus strata, evaluation runs,
failure classes, and closed-loop RAG optimization. It is intentionally separate
from `/Users/dc/united/ui`, `chatbot`, and `voicebridge`.

## Run

```bash
cd /Users/dc/united/rag-eval-ui
npm install
npm run dev
```

Open <http://127.0.0.1:8510>.

The current application uses realistic local demo data and interactions. A later
backend can replace the constants in `src/App.tsx` with endpoints for corpus
stats, sampling manifests, trajectories, and evaluation runs.
