#!/bin/sh
# Démarrage de la VM simulée : clé SSH autorisée, serveur SSH, puis démon Docker.
set -e

# La clé publique autorisée arrive par la variable AUTHORIZED_KEY (docker run -e ...).
mkdir -p /home/deploy/.ssh
printf '%s\n' "$AUTHORIZED_KEY" > /home/deploy/.ssh/authorized_keys
chown -R deploy:deploy /home/deploy/.ssh
chmod 700 /home/deploy/.ssh
chmod 600 /home/deploy/.ssh/authorized_keys

# sshd passe en arrière-plan tout seul.
/usr/sbin/sshd

# Le démon Docker devient le processus principal. --group docker : la socket appartient au
# groupe docker (donc à l'utilisateur deploy). "$@" : options en plus (ex. --insecure-registry).
exec dockerd-entrypoint.sh dockerd --host=unix:///var/run/docker.sock --group docker "$@"
