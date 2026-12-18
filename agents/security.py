import re
from typing import ClassVar


class SecretFilter:
    """Filtre professionnel pour masquer les secrets avant l'envoi au LLM."""
    
    # Liste de motifs (Regex) pour détecter les secrets courants
    PATTERNS: ClassVar[list] = [
        # Mots de passe (ex: password = "mon_super_mot_de_passe")
        (re.compile(r'(?i)(password|passwd|pwd)\s*=\s*["\'](?!\[SECRET)([^"\']+)["\']'), r'\1 = "[SECRET_MASQUÉ]"'),
        
        # Clés API (ex: api_key = "sk-1234567890abcdef")
        (re.compile(r'(?i)(api_key|apikey|secret_key|access_token)\s*=\s*["\'](?!\[SECRET)([^"\']+)["\']'), r'\1 = "[SECRET_MASQUÉ]"'),
        
        # Clés AWS (très spécifiques)
        (re.compile(r'(?i)(AKIA[0-9A-Z]{16})'), r'[SECRET_AWS_MASQUÉ]'),
        
        # Tokens GitHub (ex: ghp_1234567890abcdef)
        (re.compile(r'(ghp_[a-zA-Z0-9]{36})'), r'[SECRET_GITHUB_MASQUÉ]'),
        
        # Clés OpenAI avec tirets (sk-proj-...)
        (re.compile(r'(sk-proj-[a-zA-Z0-9_-]+)'), r'[SECRET_OPENAI_MASQUÉ]'),
        
        # Clés OpenAI classiques (sk-...)
        (re.compile(r'(sk-[a-zA-Z0-9]{20,})'), r'[SECRET_OPENAI_MASQUÉ]'),
        
        # Mots de passe sans guillemets, style fichier de config (ex: DB_PASSWORD=secret).
        # Volontairement strict : en début de ligne, sans espaces, valeur seule sur la ligne,
        # pour ne pas modifier du code Python normal (password == h, password = input()).
        (re.compile(r'(?im)^([ \t]*(?:export[ \t]+)?\w*(?:password|passwd|pwd))='
                    r'(?!(?:None|True|False)\b)([^\s"\'()\[\]{},;=]+)(?=[ \t]*(?:$|#))'),
         r'\1="[SECRET_MASQUÉ]"'),
        
        # Secrets de fichiers de configuration, en clair et sans guillemets. Trois formes, toutes limitées au début de ligne
        # pour ne pas toucher au code Python normal (token=compute(x), api_key=api_key, max_tokens=...).
        # 1) Dockerfile : « ENV DB_PASSWORD=valeur » ou « ARG API_KEY=valeur ». La valeur ne doit pas être une
        #    référence ($VAR, ${VAR}) ni déjà masquée.
        (re.compile(r'(?im)^([ \t]*(?:ENV|ARG)[ \t]+\w*(?:password|passwd|pwd|secret|token|api_?key|access_?key|secret_?key|private_?key))='
                    r'(?!["\']?(?:\$|\[SECRET|None\b|True\b|False\b))(?:"[^"\n]+"|\'[^\'\n]+\'|[^\s"\']+)'),
         r'\1="[SECRET_MASQUÉ]"'),

        # 2) Fichier .env ou export : « API_KEY=abcdef1234567890 » seul sur la ligne. Les noms secret/token/clé exigent une
        #    valeur d'au moins 12 caractères contenant un chiffre (un nom de variable comme api_key=api_key n'est pas masqué).
        (re.compile(r'(?im)^([ \t]*(?:export[ \t]+)?\w*(?:secret|token|api_?key|access_?key|secret_?key|private_?key))='
                    r'(?=[^\s]*\d)([^\s"\'()\[\]{},;=$]{12,})(?=[ \t]*(?:$|#))'),
         r'\1="[SECRET_MASQUÉ]"'),

        # 3) YAML : « API_TOKEN: abcdef1234567890abcdef » (workflow, docker-compose). Même garde-fou : 16 caractères au moins,
        #    avec un chiffre ; « ${{ secrets.X }} » et les références ne sont pas touchées.
        (re.compile(r'(?im)^([ \t]*(?:-[ \t]+)?\w*(?:password|passwd|pwd|secret|token|api_?key|access_?key|secret_?key|private_?key)):[ \t]+'
                    r'(?=[^\s#]*\d)([A-Za-z0-9_\-+/=.]{16,})(?=[ \t]*(?:#.*)?$)'),
         r'\1: "[SECRET_MASQUÉ]"'),

        # Tokens Bearer / JWT
        (re.compile(r'(Bearer\s+[A-Za-z0-9\-._~+/]+=*)'), r'[SECRET_BEARER_MASQUÉ]'),
        
        # Clés privées (PEM)
        (re.compile(r'-----BEGIN\s+(RSA\s+)?PRIVATE\s+KEY-----'), r'[SECRET_CLE_PRIVEE_MASQUÉE]'),
        
        # Adresses email (pour éviter les fuites de données personnelles)
        (re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'), r'[EMAIL_MASQUÉ]')
    ]

    @classmethod
    def sanitize(cls, code: str) -> tuple[str, bool]:
        """
        Masque les secrets dans le code.
        Renvoie un tuple : (code_nettoyé, booléen_indiquant_si_un_secret_a_été_trouvé)
        """
        has_secret = False
        sanitized_code = code
        
        for pattern, replacement in cls.PATTERNS:
            if pattern.search(sanitized_code):
                has_secret = True
                sanitized_code = pattern.sub(replacement, sanitized_code)
                
        return sanitized_code, has_secret