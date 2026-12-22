"""Secrets dans les Dockerfiles, fichiers CI et commandes docker."""
import pytest

from Backend.app.secret_filter import mask_secrets

VALUE = "valeur-de-" + "demonstration"      # faux secret construit à l'exécution
LETTERS_ONLY = "mot" + "depasse" + "ordinaire"


@pytest.mark.parametrize("line", [
    "ENV DB_PASSWORD={v}",
    "ENV API_KEY={v}",
    "env db_password={v}",
    "ARG GITHUB_TOKEN={v}",
    "ENV DB_PASSWORD {v}",
    "RUN docker run -e DB_PASSWORD={v} image",
    "docker build --build-arg API_TOKEN={v} .",
])
def test_secret_values_are_masked(line):
    text = "FROM python:3.11-slim\n" + line.format(v=VALUE) + "\n"
    result = mask_secrets(text)
    assert VALUE not in result.text
    assert result.count >= 1


def test_password_made_of_letters_only_is_masked_after_env():
    result = mask_secrets(f"FROM python:3.11-slim\nENV DB_PASSWORD={LETTERS_ONLY}\n")
    assert LETTERS_ONLY not in result.text


@pytest.mark.parametrize("line", [
    "ENV DB_PASSWORD=${DB_PASSWORD}",
    "ENV DB_PASSWORD=$DB_PASSWORD",
    "ARG DB_PASSWORD",
    "ENV PATH=/usr/local/bin:$PATH",
    "ENV MAX_TOKENS=512",
    "ENV TOKEN_FILE=/run/secrets/token",
    "ENV APP_ENV=production",
    "ENV DB_PASSWORD=changeme",
    "      GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}",
])
def test_references_and_harmless_values_are_left_alone(line):
    text = "FROM python:3.11-slim\n" + line + "\n"
    result = mask_secrets(text)
    assert result.text == text
    assert result.count == 0