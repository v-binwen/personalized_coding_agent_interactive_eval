FROM public.ecr.aws/x8v8d7g8/mars-base:latest

ARG COPILOT_CLI_VERSION=1.0.80
ARG CLAUDE_CODE_VERSION=2.1.232

RUN curl -fsSL https://gh.io/copilot-install \
    | VERSION="${COPILOT_CLI_VERSION}" PREFIX=/usr/local bash \
 && COPILOT_AUTO_UPDATE=false copilot --version

RUN curl -fsSL https://claude.ai/install.sh \
    | bash -s "${CLAUDE_CODE_VERSION}" \
 && /root/.local/bin/claude --version

ENV PATH="/root/.local/bin:${PATH}" \
    COPILOT_AUTO_UPDATE="false" \
    DISABLE_AUTOUPDATER="1"
