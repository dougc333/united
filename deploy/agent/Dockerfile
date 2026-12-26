# One image for both deployments, so that the comparison is fair. Built by ../deploy.sh image, from the folder `united`.
# The search index (about 1 GB) is part of the image: Substrate has no stable shared volumes yet, and every copy starts with the same data.
FROM --platform=$BUILDPLATFORM node:22-slim AS ui
WORKDIR /ui
COPY agent_ui/ui/package.json agent_ui/ui/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY agent_ui/ui/index.html agent_ui/ui/tsconfig.json agent_ui/ui/vite.config.ts ./
COPY agent_ui/ui/src ./src
RUN npm run build

FROM python:3.12-slim
RUN pip install --no-cache-dir pymupdf==2.2 jsonschema==4.26.0 && useradd --uid 10001 --no-create-home agent
WORKDIR /app
ARG INDEX
# Largest and least often changed first. The files on the Mac can only be read by their owner, hence --chown.
COPY --chown=10001:10001 --from=pdfs . /app/
COPY --chown=10001:10001 --from=index . /app/search_evals/runs/
COPY --chown=10001:10001 search_evals/provider_search /app/search_evals/provider_search
COPY --chown=10001:10001 search_evals/plans.json search_evals/zips.csv search_evals/search_config.json search_evals/index_words.json search_evals/limits.json /app/search_evals/
COPY --chown=10001:10001 search_evals/results /app/search_evals/results
COPY --chown=10001:10001 search_evals/questions/questions.json /app/search_evals/questions/questions.json
COPY --chown=10001:10001 agent_ui/server.py agent_ui/standin.py /app/agent_ui/
COPY --chown=10001:10001 --from=ui /ui/dist /app/agent_ui/ui/dist
COPY --chown=10001:10001 deploy/agent/serve.py /app/deploy/agent/serve.py
ENV AGENT_INDEX=${INDEX} PORT=8080 PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
ENTRYPOINT ["python", "/app/deploy/agent/serve.py"]
