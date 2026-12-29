# Image du backend. À construire depuis la RACINE du dépôt :
#   docker build -f Backend/Dockerfile -t slm-backend:1 .
#
# Dans l'image, le bac à sable est en mode "fake" (/execute n'exécute rien) : un conteneur n'a pas
# accès à Docker. Pour exécuter vraiment du code, lancer le backend directement sur un PC avec Docker.
# Image fixée par empreinte (reproductible). Mise à jour : docker pull python:3.11-slim, puis
# docker inspect --format="{{index .RepoDigests 0}}" python:3.11-slim
FROM python:3.11-slim@sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SANDBOX_MODE=fake \
    LLM_BACKEND=stub

WORKDIR /app

# Dépendances du backend (couche réutilisée tant que requirements.txt ne change pas)
COPY Backend/requirements.txt /tmp/backend-requirements.txt
RUN pip install --no-cache-dir -r /tmp/backend-requirements.txt

# Code du dépôt (voir .dockerignore) : Backend/, et agents/, models/, llm/ quand ils existent
COPY . /app

# Dépendances des agents de D, seulement si son dossier est présent
RUN if [ -f agents/requirements.txt ]; then pip install --no-cache-dir -r agents/requirements.txt; fi

# Utilisateur sans droits ; seuls dossiers inscriptibles : Backend/data (journal d'audit)
# et logs (journal des agents de D, créé au chargement du pipeline)
RUN useradd --uid 10002 --no-create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p /app/Backend/data /app/logs \
    && chown -R appuser /app/Backend/data /app/logs
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"

CMD ["python", "-m", "uvicorn", "Backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
