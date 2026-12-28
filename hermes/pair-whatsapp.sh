#!/bin/sh
set -eu
umask 077

mode=${1:---code}
case "$#:$mode" in
    0:--code|1:--code|1:--qr) ;;
    *) printf '%s\n' 'Choisis --code ou --qr.' >&2; exit 2 ;;
esac
if [ ! -t 0 ] || [ ! -t 1 ]; then
    printf '%s\n' 'Ouvre cette commande dans un terminal interactif. Ne redirige pas le code ni le QR.' >&2
    exit 1
fi

home=/opt/data
parent="$home/platforms/whatsapp"
session="$parent/session"
mkdir -p "$parent"
exec 9> "$parent/.pair.lock"
flock -n 9 || { printf '%s\n' 'Un appairage est déjà ouvert.' >&2; exit 1; }
if [ -e "$session/creds.json" ] || [ -e "$home/whatsapp/session/creds.json" ]; then
    printf '%s\n' 'Une session WhatsApp existe déjà. Aucun appairage remplacé.' >&2
    exit 1
fi

stage=$(mktemp -d "$parent/.pair.XXXXXX")
failure='Saisie interrompue ou invalide.'
cleanup() {
    status=$?
    printf '\033[?1049l'
    rm -rf -- "$stage"
    if [ "$status" -eq 0 ]; then
        printf '%s\n' 'Appairage enregistré. La passerelle est toujours arrêtée.'
    elif [ "$status" -eq 124 ]; then
        printf '%s\n' 'Appairage non enregistré. Le délai a expiré.' >&2
    else
        printf 'Appairage non enregistré. %s\n' "$failure" >&2
    fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
printf '\033[?1049h\033[2J\033[H'
phone=
if [ "$mode" = --qr ]; then
    printf '%s\n' 'Sur le compte WhatsApp dédié, ouvre Appareils connectés → Connecter un appareil et scanne le QR.'
else
    printf 'Numéro du compte dédié, indicatif inclus, sans espaces : '
    IFS= read -r phone
    phone=${phone#+}
    if ! printf '%s\n' "$phone" | grep -Eq '^[1-9][0-9]{6,14}$'; then
        failure='Numéro invalide. Saisis l’indicatif international sans espaces.'
        exit 1
    fi
fi

failure='La passerelle native n’a pas confirmé la connexion.'
MYCELIUM_WA_PHONE="$phone" timeout --foreground 240s node \
    /opt/hermes/scripts/whatsapp-bridge/bridge.js --pair-only --session "$stage"
failure='Identité absente de la session confirmée.'
/opt/hermes/.venv/bin/python - "$stage/creds.json" <<'PY'
import json
import sys

with open(sys.argv[1]) as file:
    creds = json.load(file)
identity = (creds.get('me') or {}).get('id')
if not isinstance(identity, str) or not identity:
    raise SystemExit('WhatsApp n’a pas confirmé l’identité.')
PY
mv -T -- "$stage" "$session"
