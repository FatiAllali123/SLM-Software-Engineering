# Image fixée par empreinte (reproductible). Mise à jour : docker pull python:3.10-slim, puis
# docker inspect --format="{{index .RepoDigests 0}}" python:3.10-slim
FROM python:3.10-slim@sha256:6ff506466f8b1e981719b468cc0023b8ef000b983cdec0eafe119d01f379e31d

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# pytest pour lancer les tests generes par les agents, coverage pour mesurer leur couverture.
# Installes a la construction seulement : le conteneur d'execution n'a aucun acces a Internet.
RUN pip install --no-cache-dir --root-user-action=ignore pytest==8.3.4 coverage==7.13.5

# Utilisateur sans droits d'administrateur
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin sandbox
USER 10001:10001

WORKDIR /tmp