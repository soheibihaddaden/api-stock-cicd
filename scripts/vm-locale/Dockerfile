# scripts/vm-locale/Dockerfile : une "VM" de test, simulée par un conteneur.
#
# Elle reproduit ce que le pipeline attend d'une vraie VM (celle créée par le projet
# infra-aws-terraform-ansible) : un serveur SSH, Docker + Docker Compose, et un
# utilisateur "deploy" autorisé à utiliser Docker. Elle sert à tester deploy/deploy.sh
# de bout en bout sans payer de serveur (voir scripts/test-deploiement-local.sh).

# Image officielle "Docker dans Docker" : un démon Docker complet dans un conteneur.
FROM docker:29-dind

# openssh-server : le serveur SSH ; bash : le shell attendu par deploy.sh ; curl : tests.
# adduser -D : utilisateur sans mot de passe ; addgroup deploy docker : droit d'utiliser Docker.
# "*" dans /etc/shadow : compte sans mot de passe mais NON verrouillé (sinon SSH refuse même par clé).
# ssh-keygen -A : génère les clés d'hôte du serveur SSH.
RUN apk add --no-cache openssh-server bash curl \
    && adduser -D -s /bin/bash deploy \
    && addgroup deploy docker \
    && sed -i 's/^deploy:!/deploy:*/' /etc/shadow \
    && ssh-keygen -A \
    && printf 'PasswordAuthentication no\nPermitRootLogin no\n' >> /etc/ssh/sshd_config

COPY entrypoint.sh /usr/local/bin/vm-entrypoint.sh

# Pas de TLS pour le démon Docker : il n'écoute que sur sa socket locale.
ENV DOCKER_TLS_CERTDIR=

ENTRYPOINT ["vm-entrypoint.sh"]
