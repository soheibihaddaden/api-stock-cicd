#!/usr/bin/env bash
# scripts/test-deploiement-local.sh : test de bout en bout du déploiement, sans cloud.
#
# Monte en local ce que le pipeline utilise en vrai :
#   - un registre d'images (registry:3), à la place de GHCR ;
#   - deux "VM" (staging et production) simulées par des conteneurs SSH + Docker ;
# puis lance le VRAI script deploy/deploy.sh contre elles et vérifie :
#   1. un premier déploiement en staging (v1) ;
#   2. une mise à jour (v2) qui conserve les données PostgreSQL ;
#   3. une image cassée (v3) : le déploiement échoue ET la v2 est remise en ligne (rollback) ;
#   4. la promotion de la v2 en production ;
#   5. les secrets écrits sur la VM ne sont lisibles que par l'utilisateur deploy.
#
# Utilisation : ./scripts/test-deploiement-local.sh   (environ 2 minutes ; Docker requis)

set -euo pipefail

RACINE="$(cd "$(dirname "$0")/.." && pwd)"
PREFIXE="cicd-test"
RESEAU="$PREFIXE-reseau"
REG_PORT="${REG_PORT:-5001}"
IMAGE_LOCALE="localhost:$REG_PORT/api-stock-cicd"
# Vu depuis les VM, le registre s'appelle "registre" (alias sur le réseau Docker).
IMAGE_VM="registre:5000/api-stock-cicd"
TMP="$(mktemp -d)"

# Nettoyage garanti, même en cas d'échec (trap ... EXIT).
nettoyer() {
    docker rm -f "$PREFIXE-registre" "$PREFIXE-staging" "$PREFIXE-production" >/dev/null 2>&1 || true
    docker network rm "$RESEAU" >/dev/null 2>&1 || true
    rm -rf "$TMP"
}
trap nettoyer EXIT

etape() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
ok() { printf '    \033[32mOK\033[0m %s\n' "$*"; }
echec() { printf '    \033[31mÉCHEC\033[0m %s\n' "$*"; exit 1; }

# Port SSH publié par chaque VM simulée.
port_de() { case "$1" in staging) echo 2201 ;; production) echo 2202 ;; esac; }

# Exécuter une commande sur une VM (mêmes options que le pipeline).
sur_vm() {
    local vm="$1"; shift
    ssh -i "$TMP/cle" -p "$(port_de "$vm")" -o BatchMode=yes -o StrictHostKeyChecking=accept-new \
        -o UserKnownHostsFile="$TMP/known_hosts" deploy@127.0.0.1 "$@"
}

# Lancer le vrai script de déploiement contre une VM simulée.
deployer() {
    local vm="$1" version="$2" attendue="${3:-$2}"
    SSH_HOST=127.0.0.1 SSH_PORT="$(port_de "$vm")" SSH_USER=deploy SSH_KEY="$TMP/cle" \
    SSH_KNOWN_HOSTS_FILE="$TMP/known_hosts" \
    POSTGRES_PASSWORD="mdp-$vm-test" SECRET_KEY="cle-secrete-de-test-$vm-0123456789abcdef0123456789abcdef" \
    FIRST_ADMIN_EMAIL=admin@example.com FIRST_ADMIN_PASSWORD=admin12345 \
    EXPECTED_VERSION="$attendue" WAIT_TIMEOUT=60 \
        "$RACINE/deploy/deploy.sh" "$vm" "$IMAGE_VM:$version" 2>&1 | sed 's/^/    | /'
    # PIPESTATUS[0] : code de retour de deploy.sh (et non celui de sed).
    return "${PIPESTATUS[0]}"
}

# Jeton JWT de l'administrateur sur une VM.
jeton() {
    sur_vm "$1" "curl -fsS -X POST http://127.0.0.1:8000/auth/login -d 'username=admin@example.com&password=admin12345'" \
        | python3 -c "import json,sys; print(json.load(sys.stdin)['access_token'])"
}

# Version annoncée par /health sur une VM.
version_en_ligne() {
    sur_vm "$1" "curl -fsS http://127.0.0.1:8000/health" | python3 -c "import json,sys; print(json.load(sys.stdin)['version'])"
}

etape "Préparation : registre local et deux VM simulées"
docker build -q -t "$PREFIXE-vm" "$RACINE/scripts/vm-locale" >/dev/null
docker network create "$RESEAU" >/dev/null
docker run -d --name "$PREFIXE-registre" --network "$RESEAU" --network-alias registre \
    -p "127.0.0.1:$REG_PORT:5000" registry:3 >/dev/null
# Clé SSH jetable, comme celle que le pipeline reçoit dans ses secrets.
ssh-keygen -q -t ed25519 -N '' -C "test-deploiement" -f "$TMP/cle"
for vm in staging production; do
    docker run -d --privileged --name "$PREFIXE-$vm" --hostname "vm-$vm" --network "$RESEAU" \
        -p "127.0.0.1:$(port_de "$vm"):22" -e AUTHORIZED_KEY="$(cat "$TMP/cle.pub")" \
        "$PREFIXE-vm" --insecure-registry=registre:5000 >/dev/null
done
ok "registre sur localhost:$REG_PORT, VM staging (port 2201) et production (port 2202)"

etape "Images de test : v1, v2, et v3 qui plante au démarrage"
for version in v1 v2; do
    docker build -q --build-arg APP_VERSION="$version" -t "$IMAGE_LOCALE:$version" "$RACINE" >/dev/null
    docker push -q "$IMAGE_LOCALE:$version" >/dev/null
done
printf 'FROM %s:v2\nENV APP_VERSION=v3\nCMD ["python", "-c", "raise SystemExit(\\"configuration invalide\\")"]\n' \
    "$IMAGE_LOCALE" | docker build -q -t "$IMAGE_LOCALE:v3" - >/dev/null
docker push -q "$IMAGE_LOCALE:v3" >/dev/null
ok "v1, v2 et v3 poussées dans le registre local"

etape "Attente des VM (SSH + Docker)"
for vm in staging production; do
    for _ in $(seq 60); do
        sur_vm "$vm" "docker info" >/dev/null 2>&1 && break
        sleep 2
    done
    sur_vm "$vm" "docker info" >/dev/null 2>&1 || echec "VM $vm injoignable"
done
ok "les deux VM répondent"

etape "1. Premier déploiement en staging (v1)"
deployer staging v1 || echec "déploiement v1"
[ "$(version_en_ligne staging)" = v1 ] || echec "la VM ne sert pas la v1"
ok "staging sert la v1"
# Une donnée créée en v1 doit survivre aux déploiements suivants.
JETON="$(jeton staging)"
sur_vm staging "curl -fsS -X POST http://127.0.0.1:8000/categories -H 'Authorization: Bearer $JETON' \
    -H 'Content-Type: application/json' -d '{\"name\": \"Créée en v1\"}'" >/dev/null
ok "catégorie « Créée en v1 » enregistrée"

etape "2. Mise à jour de staging (v2)"
deployer staging v2 || echec "déploiement v2"
[ "$(version_en_ligne staging)" = v2 ] || echec "la VM ne sert pas la v2"
JETON="$(jeton staging)"
sur_vm staging "curl -fsS http://127.0.0.1:8000/categories -H 'Authorization: Bearer $JETON'" | grep -q "Créée en v1" \
    || echec "données perdues"
ok "staging sert la v2 et la base a conservé ses données"

etape "3. Image cassée (v3) : le déploiement doit échouer et revenir à la v2"
if deployer staging v3; then
    echec "le déploiement d'une image cassée aurait dû échouer"
fi
[ "$(version_en_ligne staging)" = v2 ] || echec "le rollback n'a pas remis la v2 en ligne"
[ "$(sur_vm staging "cat api-stock/.image-deployee")" = "$IMAGE_VM:v2" ] || echec ".image-deployee incorrect"
ok "échec détecté, rollback automatique : staging sert toujours la v2"

etape "3 bis. Version inattendue : l'image v1 annoncée comme v2 doit être refusée"
if deployer staging v1 v2; then
    echec "une version différente de celle attendue aurait dû être refusée"
fi
[ "$(version_en_ligne staging)" = v2 ] || echec "le rollback n'a pas remis la v2 en ligne"
ok "version incohérente détectée, retour à la v2"

etape "4. Promotion de la v2 en production"
deployer production v2 || echec "déploiement production"
[ "$(version_en_ligne production)" = v2 ] || echec "la production ne sert pas la v2"
ok "production sert la v2"

etape "5. Sécurité des secrets sur la VM"
droits="$(sur_vm production "stat -c '%a %U' api-stock/.env")"
[ "$droits" = "600 deploy" ] || echec "droits du .env : $droits"
sur_vm production "netstat -ltn | grep -q '127.0.0.1:8000'" || echec "l'API devrait n'écouter que sur 127.0.0.1"
ok ".env en 600, API joignable seulement en local (derrière Nginx)"

printf '\n\033[1;32mTous les tests de déploiement sont passés.\033[0m\n'
