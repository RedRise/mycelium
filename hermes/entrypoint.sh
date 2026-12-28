#!/bin/sh
set -eu
umask 077

home=/opt/data
bundle=/opt/mycelium
bridge="$home/scripts/whatsapp-bridge"
mkdir -p "$home/plugins" "$bridge"

for file in config.yaml SOUL.md; do
    if [ ! -e "$home/$file" ]; then
        cp "$bundle/hermes/$file" "$home/$file"
    fi
done

ln -sfnT "$bundle/player" "$home/plugins/mycelium"
ln -sfnT /opt/hermes/scripts/whatsapp-bridge/node_modules "$bridge/node_modules"

for file in baseball.py espn-demo.json; do
    if ! cmp -s "$bundle/player/$file" "$home/scripts/$file"; then
        install -m 600 "$bundle/player/$file" "$home/scripts/$file"
    fi
done

exec /opt/hermes/.venv/bin/hermes "$@"
