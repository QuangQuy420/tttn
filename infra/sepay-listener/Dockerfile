# ============================================================================
# sepay-listener — the SePay CLI in a container, so a plain `docker compose up` also
# forwards SePay Test mode webhooks to the gateway (see listen.mjs). Local dev only.
# The CLI is one static binary, so alpine is enough.
# ============================================================================
FROM node:24-alpine
RUN npm install -g sepay-cli@0.1.9
# The login (hosts.yml) lives here; compose mounts a named volume on it so it survives rebuilds.
ENV SEPAY_CONFIG_DIR=/sepay-config \
    SEPAY_NO_UPDATE_NOTIFIER=1
RUN mkdir /sepay-config && chown node:node /sepay-config
COPY listen.mjs /app/listen.mjs
USER node
CMD ["node", "/app/listen.mjs"]
