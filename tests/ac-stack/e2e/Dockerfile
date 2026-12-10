# Clean machine for the end-to-end chain: no Claude Code settings, no knowledge base, no sign-in.
FROM node:22-bookworm-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 git ca-certificates cron \
 && apt-get clean
ARG CLAUDE_VERSION=latest
RUN npm install -g @anthropic-ai/claude-code@${CLAUDE_VERSION}
RUN useradd -m tester
USER tester
WORKDIR /home/tester
ENV DISABLE_AUTOUPDATER=1 PYTHONDONTWRITEBYTECODE=1
