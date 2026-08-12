#!/usr/bin/env bash
# deploy/deploy.sh : déploie une image de l'API sur une VM, par SSH.
#
# Utilisation :  deploy/deploy.sh <environnement> <image>
#   ex. deploy/deploy.sh staging ghcr.io/soheibihaddaden/api-stock-cicd@sha256:4f2c...
#
# Lancé par le pipeline (job de déploiement) ou à la main. Étapes :
#   1. copie de deploy/docker-compose.yml sur la VM ;
#   2. écriture des secrets dans ~/api-stock/.env sur la VM (droits 600) ;
#   3. connexion au registre si un jeton est fourni (image privée) ;
#   4. pull + redémarrage de l'API, attente du contrôle de santé, vérification de la version ;
#   5. en cas d'échec : retour automatique (rollback) à l'image qui tournait avant.
#
# Variables d'environnement :
#   SSH_HOST (obligatoire)       adresse de la VM
#   SSH_USER (défaut : deploy)   utilisateur SSH, membre du groupe docker sur la VM
#   SSH_PORT (défaut : 22)       port SSH
#   SSH_KEY  (défaut : ~/.ssh/id_ed25519)  clé privée
#   SSH_KNOWN_HOSTS_FILE (défaut : ~/.ssh/known_hosts), SSH_STRICT (défaut : accept-new)
#   POSTGRES_PASSWORD, SECRET_KEY (obligatoires)  secrets de l'environnement
#   FIRST_ADMIN_EMAIL, FIRST_ADMIN_PASSWORD        compte admin créé au 1er démarrage (facultatif)
#   REGISTRY, REGISTRY_USER, REGISTRY_TOKEN        connexion au registre (facultatif)
#   EXPECTED_VERSION   version que /health doit annoncer après déploiement (facultatif)
#   API_BIND, API_PORT adresse/port publiés sur la VM (défaut 127.0.0.1:8000, derrière Nginx)
#   WAIT_TIMEOUT       secondes d'attente du contrôle de santé (défaut 120)
#   DEPLOY_DIR         dossier de l'application sur la VM (défaut api-stock)

# -e : arrêt à la première erreur ; -u : erreur si une variable n'existe pas ;
# -o pipefail : une erreur au milieu d'un "a | b" fait échouer toute la ligne.
set -euo pipefail

# --- Paramètres -----------------------------------------------------------------
if [ "$#" -ne 2 ]; then
    echo "Utilisation : $0 <environnement> <image>" >&2
    exit 2
fi
ENVIRONNEMENT="$1"
IMAGE="$2"

# ${VAR:?message} arrête le script avec ce message si la variable est vide ou absente.
: "${SSH_HOST:?SSH_HOST est obligatoire (adresse de la VM)}"
: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD est obligatoire}"
: "${SECRET_KEY:?SECRET_KEY est obligatoire}"
# ${VAR:-défaut} : valeur par défaut si la variable est vide ou absente.
SSH_USER="${SSH_USER:-deploy}"
SSH_PORT="${SSH_PORT:-22}"
SSH_KEY="${SSH_KEY:-$HOME/.ssh/id_ed25519}"
DEPLOY_DIR="${DEPLOY_DIR:-api-stock}"
WAIT_TIMEOUT="${WAIT_TIMEOUT:-120}"
REGISTRY="${REGISTRY:-ghcr.io}"

# Dossier du script : permet de trouver docker-compose.yml quel que soit le dossier courant.
ICI="$(cd "$(dirname "$0")" && pwd)"

# Options SSH communes :
#   BatchMode=yes : jamais de question interactive (on est dans un pipeline) ;
#   StrictHostKeyChecking=accept-new : accepte une VM inconnue la 1re fois, mais refuse
#   si sa clé CHANGE ensuite (attaque "man in the middle"). Le pipeline peut fournir
#   les known_hosts exacts pour être strict dès le départ (SSH_STRICT=yes).
#   UserKnownHostsFile : fichier des empreintes de VM connues (SSH_KNOWN_HOSTS_FILE).
SSH_OPTS=(-i "$SSH_KEY" -o BatchMode=yes -o ConnectTimeout=10
          -o "StrictHostKeyChecking=${SSH_STRICT:-accept-new}"
          -o "UserKnownHostsFile=${SSH_KNOWN_HOSTS_FILE:-$HOME/.ssh/known_hosts}")
CIBLE="$SSH_USER@$SSH_HOST"

# Petite fonction d'affichage : chaque ligne est préfixée par l'environnement.
log() { printf '[%s] %s\n' "$ENVIRONNEMENT" "$*"; }
# Raccourci : exécuter une commande sur la VM.
distant() { ssh "${SSH_OPTS[@]}" -p "$SSH_PORT" "$CIBLE" "$@"; }

log "Déploiement de $IMAGE sur $SSH_HOST"

# --- 1. Fichier docker-compose ----------------------------------------------------
log "1/4 Copie de docker-compose.yml dans ~/$DEPLOY_DIR"
distant "mkdir -p '$DEPLOY_DIR'"
# scp utilise -P (majuscule) pour le port, contrairement à ssh.
scp "${SSH_OPTS[@]}" -P "$SSH_PORT" -q "$ICI/docker-compose.yml" "$CIBLE:$DEPLOY_DIR/docker-compose.yml"

# --- 2. Secrets ---------------------------------------------------------------------
# Les secrets passent par l'ENTRÉE STANDARD de ssh, jamais en argument de commande
# (un argument est visible par tous les utilisateurs de la VM avec "ps").
# umask 077 : le fichier .env est créé lisible uniquement par l'utilisateur deploy.
log "2/4 Écriture des secrets dans ~/$DEPLOY_DIR/.env"
{
    printf 'POSTGRES_USER=stock\n'
    printf 'POSTGRES_DB=stock_db\n'
    printf 'POSTGRES_PASSWORD=%s\n' "$POSTGRES_PASSWORD"
    printf 'SECRET_KEY=%s\n' "$SECRET_KEY"
    printf 'API_BIND=%s\n' "${API_BIND:-127.0.0.1}"
    printf 'API_PORT=%s\n' "${API_PORT:-8000}"
    # Le compte administrateur n'est écrit que s'il est fourni.
    if [ -n "${FIRST_ADMIN_EMAIL:-}" ] && [ -n "${FIRST_ADMIN_PASSWORD:-}" ]; then
        printf 'FIRST_ADMIN_EMAIL=%s\n' "$FIRST_ADMIN_EMAIL"
        printf 'FIRST_ADMIN_PASSWORD=%s\n' "$FIRST_ADMIN_PASSWORD"
    fi
} | distant "umask 077 && cat > '$DEPLOY_DIR/.env'"

# --- 3. Registre ----------------------------------------------------------------------
# Dans le pipeline, le jeton est le GITHUB_TOKEN du job : il expire à la fin du job,
# et on se déconnecte de toute façon après le déploiement (voir l'étape 4).
if [ -n "${REGISTRY_TOKEN:-}" ]; then
    log "3/4 Connexion au registre $REGISTRY"
    printf '%s' "$REGISTRY_TOKEN" | distant "docker login '$REGISTRY' -u '${REGISTRY_USER:?REGISTRY_USER manquant}' --password-stdin >/dev/null"
else
    log "3/4 Pas de jeton de registre : image publique (ou déjà présente sur la VM)"
fi

# --- 4. Déploiement, contrôle de santé, rollback ------------------------------------
# "bash -s" exécute sur la VM le script reçu sur l'entrée standard (le bloc <<'DISTANT'),
# avec les arguments placés après "--". Les guillemets autour de DISTANT empêchent
# le shell LOCAL de remplacer les $variables : elles sont évaluées sur la VM.
# ssh recolle tous ses arguments en UNE chaîne : printf %q protège chaque valeur
# (sans cela, une version attendue vide disparaîtrait et décalerait les suivantes).
log "4/4 Mise à jour de l'API (attente du contrôle de santé : ${WAIT_TIMEOUT}s max)"
ARGS="$(printf '%q ' "$DEPLOY_DIR" "$IMAGE" "${EXPECTED_VERSION:-}" "$WAIT_TIMEOUT" "$REGISTRY")"
set +e
distant "bash -s -- $ARGS" <<'DISTANT'
# Tout le script distant est dans une fonction : bash doit lire la fonction EN ENTIER avant
# de l'exécuter. Sinon, une commande qui lit l'entrée standard (comme "docker compose exec")
# pourrait avaler la suite du script, qui arrive justement par l'entrée standard.
deployer() {
set -uo pipefail
cd "$1"
NOUVELLE="$2"; ATTENDUE="$3"; DELAI="$4"; REGISTRE="$5"

# Toutes les commandes "docker compose" lisent l'image dans IMAGE (voir docker-compose.yml).
export IMAGE="$NOUVELLE"
# --progress quiet : pas de barres de progression (illisibles dans les logs d'un pipeline).
compose() { docker compose --progress quiet "$@"; }

# Toujours se déconnecter du registre en sortant, succès ou échec.
trap 'docker logout "$REGISTRE" >/dev/null 2>&1 || true' EXIT

# L'image qui tourne actuellement (mémorisée au dernier déploiement réussi).
PRECEDENTE="$(cat .image-deployee 2>/dev/null || true)"
echo "    image actuelle : ${PRECEDENTE:-aucune (premier déploiement)}"

reussi=0
# pull AVANT de toucher à quoi que ce soit : si l'image est introuvable, rien ne s'arrête.
if compose pull api; then
    # --wait : rend la main quand les contrôles de santé sont "healthy" (ou échoue au bout du délai).
    if compose up -d --wait --wait-timeout "$DELAI"; then
        # La version annoncée par /health correspond-elle au commit déployé ?
        # "< /dev/null" : par sécurité, exec ne lit jamais l'entrée standard.
        VERSION="$(compose exec -T api python -c \
            "import json, urllib.request; print(json.load(urllib.request.urlopen('http://127.0.0.1:8000/health'))['version'])" \
            < /dev/null)"
        echo "    /health répond, version $VERSION"
        if [ -z "$ATTENDUE" ] || [ "$VERSION" = "$ATTENDUE" ]; then
            reussi=1
        else
            echo "    ERREUR : version $ATTENDUE attendue"
        fi
    fi
fi

if [ "$reussi" = 1 ]; then
    # Succès : on mémorise l'image pour un futur rollback, et on supprime les couches orphelines.
    echo "$NOUVELLE" > .image-deployee
    docker image prune -f >/dev/null
    echo "    déploiement réussi"
    return 0
fi

echo "    ÉCHEC du déploiement : derniers logs de l'API"
compose logs --tail 30 api | sed 's/^/      /'
if [ -n "$PRECEDENTE" ]; then
    echo "    ROLLBACK vers $PRECEDENTE"
    IMAGE="$PRECEDENTE" compose up -d --wait --wait-timeout "$DELAI" && echo "    rollback réussi : l'ancienne version est de nouveau en ligne"
fi
return 1
}
deployer "$@"
DISTANT
resultat=$?
set -e

if [ "$resultat" -ne 0 ]; then
    log "ÉCHEC : $IMAGE n'a pas été déployée"
    exit 1
fi
log "Terminé : $IMAGE est en ligne"
