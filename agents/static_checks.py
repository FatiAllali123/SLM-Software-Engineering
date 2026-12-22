"""Contrôles statiques (module ast) partagés par l'agent d'analyse et l'agent de revue.

Ces contrôles sont déterministes : ils donnent des faits vérifiables (numéro de ligne réel,
complexité, motifs à risque). Le modèle ne sert qu'à commenter, jamais à décider de ces faits.
"""
import ast
import re

MAX_FUNCTION_LINES = 30
MAX_COMPLEXITY = 10
MAX_PARAMS = 5
MAX_NESTING = 4
SECRET_NAME = re.compile(r"(password|passwd|pwd|secret|api_?key|token)", re.IGNORECASE)

_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_BLOCKS = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith)
_DECISIONS = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp)
_MUTABLE_CALLS = {"list", "dict", "set"}


def _issue(line: int, severity: str, category: str, message: str) -> dict:
    return {"line": line, "severity": severity, "category": category, "message": message}


def cyclomatic_complexity(node: ast.AST) -> int:
    """Complexité cyclomatique : 1 + nombre de points de décision."""
    score = 1
    for child in ast.walk(node):
        if isinstance(child, _DECISIONS):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += len(child.values) - 1
        elif isinstance(child, ast.comprehension):
            score += 1 + len(child.ifs)
        elif isinstance(child, ast.match_case):
            score += 1
    return score


def max_nesting(node: ast.AST, depth: int = 0) -> int:
    """Profondeur maximale de blocs imbriqués (un `elif` ne compte pas comme un niveau de plus)."""
    best = depth
    for child in ast.iter_child_nodes(node):
        is_elif = (
            isinstance(node, ast.If) and isinstance(child, ast.If)
            and len(node.orelse) == 1 and node.orelse[0] is child
        )
        deeper = depth + 1 if isinstance(child, _BLOCKS) and not is_elif else depth
        best = max(best, max_nesting(child, deeper))
    return best


def function_metrics(tree: ast.AST) -> list[dict]:
    """Nom, arguments, ligne et complexité de chaque fonction ou méthode."""
    found = []
    for node in ast.walk(tree):
        if isinstance(node, _FUNCTIONS):
            found.append({
                "name": node.name,
                "args": [a.arg for a in node.args.args],
                "lineno": node.lineno,
                "complexity": cyclomatic_complexity(node),
            })
    return sorted(found, key=lambda f: f["lineno"])


def _dotted(node: ast.AST) -> str:
    """'os.system' pour un appel os.system(...), '' si le nom n'est pas simple."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return ""


def _keyword_true(call: ast.Call, name: str) -> bool:
    return any(k.arg == name and isinstance(k.value, ast.Constant) and k.value.value is True
               for k in call.keywords)


def _check_function(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[dict]:
    issues = []
    if not ast.get_docstring(node):
        issues.append(_issue(node.lineno, "low", "quality", f"La fonction '{node.name}' n'a pas de docstring."))
    length = (node.end_lineno or node.lineno) - node.lineno
    if length > MAX_FUNCTION_LINES:
        issues.append(_issue(node.lineno, "medium", "quality",
                             f"La fonction '{node.name}' fait {length} lignes (trop longue)."))
    complexity = cyclomatic_complexity(node)
    if complexity > MAX_COMPLEXITY:
        issues.append(_issue(node.lineno, "medium", "quality",
                             f"La fonction '{node.name}' a une complexité cyclomatique de {complexity} "
                             f"(seuil : {MAX_COMPLEXITY})."))
    params = [a for a in node.args.args if a.arg not in ("self", "cls")]
    if len(params) > MAX_PARAMS:
        issues.append(_issue(node.lineno, "low", "quality",
                             f"La fonction '{node.name}' a {len(params)} paramètres (seuil : {MAX_PARAMS})."))
    nesting = max_nesting(node)
    if nesting > MAX_NESTING:
        issues.append(_issue(node.lineno, "low", "quality",
                             f"La fonction '{node.name}' a {nesting} niveaux d'imbrication (seuil : {MAX_NESTING})."))
    for default in [*node.args.defaults, *[d for d in node.args.kw_defaults if d is not None]]:
        mutable = isinstance(default, (ast.List, ast.Dict, ast.Set)) or (
            isinstance(default, ast.Call) and isinstance(default.func, ast.Name)
            and default.func.id in _MUTABLE_CALLS and not default.args and not default.keywords)
        if mutable:
            issues.append(_issue(default.lineno, "medium", "bug",
                                 f"Valeur par défaut modifiable dans '{node.name}' : elle est partagée entre les appels."))
    return issues


def _check_call(node: ast.Call) -> list[dict]:
    name = _dotted(node.func)
    line = node.lineno
    if name == "print":
        return [_issue(line, "low", "style", "Utilisation de 'print()' détectée. Préférez un module de logging.")]
    if name in ("eval", "exec"):
        return [_issue(line, "high", "vulnerability", f"Appel à {name}() : exécution de code arbitraire possible.")]
    if name == "os.system":
        return [_issue(line, "high", "vulnerability", "Appel à os.system() : risque d'injection de commande.")]
    if name.startswith("subprocess.") and _keyword_true(node, "shell"):
        return [_issue(line, "high", "vulnerability", "subprocess avec shell=True : risque d'injection de commande.")]
    if name in ("pickle.load", "pickle.loads", "marshal.load", "marshal.loads"):
        return [_issue(line, "high", "vulnerability", f"{name}() sur des données non fiables permet d'exécuter du code.")]
    if name == "yaml.load" and not any(k.arg == "Loader" for k in node.keywords):
        return [_issue(line, "medium", "vulnerability", "yaml.load() sans Loader sûr : préférez yaml.safe_load().")]
    if name in ("hashlib.md5", "hashlib.sha1"):
        return [_issue(line, "low", "vulnerability", f"{name}() est un algorithme faible (inadapté à la sécurité).")]
    return []


def _check_assign(node: ast.Assign | ast.AnnAssign) -> list[dict]:
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    value = node.value
    if not (isinstance(value, ast.Constant) and isinstance(value.value, str) and value.value):
        return []
    for target in targets:
        label = target.id if isinstance(target, ast.Name) else getattr(target, "attr", "")
        if SECRET_NAME.search(label):
            return [_issue(node.lineno, "medium", "vulnerability",
                           f"Secret probablement écrit en dur dans '{label}'. Utilisez une variable d'environnement.")]
    return []


def run_static_checks(tree: ast.AST) -> list[dict]:
    """Retourne les problèmes détectés, triés par ligne. Toutes les lignes sont réelles."""
    issues = []
    for node in ast.walk(tree):
        if isinstance(node, _FUNCTIONS):
            issues += _check_function(node)
        elif isinstance(node, ast.Call):
            issues += _check_call(node)
        elif isinstance(node, ast.ExceptHandler) and node.type is None:
            issues.append(_issue(node.lineno, "medium", "quality",
                                 "'except:' sans type : capture aussi KeyboardInterrupt et masque les erreurs."))
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            issues += _check_assign(node)
    return sorted(issues, key=lambda i: (i["line"], i["message"]))
