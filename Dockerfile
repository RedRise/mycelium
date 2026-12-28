FROM nousresearch/hermes-agent:v1.1.0@sha256:33935c28e77a282086c6e976adb9887221b846fa7f8ef775a93b8b5d47f0c84e

RUN cd /opt/hermes/scripts/whatsapp-bridge \
    && npm ci --omit=dev --ignore-scripts --no-audit --no-fund --cache /tmp/mycelium-npm \
    && sha256sum package.json | cut -c1-16 > node_modules/.hermes-pkg-hash \
    && rm -rf /tmp/mycelium-npm

COPY hermes/ /opt/mycelium/hermes/
COPY player/ /opt/mycelium/player/
COPY lab/ /opt/mycelium/lab/

RUN git apply /opt/mycelium/hermes/whatsapp-code.patch \
    && node --check /opt/hermes/scripts/whatsapp-bridge/bridge.js

USER 10000:10000
ENTRYPOINT ["/bin/sh", "/opt/mycelium/hermes/entrypoint.sh"]
CMD ["gateway", "run"]
