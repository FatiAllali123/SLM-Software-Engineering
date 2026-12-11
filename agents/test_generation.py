"""Agent de génération de tests : squelette pytest + complétion par le LLM."""
import ast
import re

from .analysis import syntax_error_response
from .llm_protocol import LLMClient
from .prompts import ANALYSIS_CONTEXT_TEMPLATE, TEST_GENERATION_PROMPT_TEMPLATE
from .schemas import AgentResponse


class PytestSkeletonGenerator(ast.NodeVisitor):
    """Génère un squelette de test pytest intelligent à partir du code source."""
    def __init__(self):
        self.test_code = "import pytest\n\n"
        self.function_names = []

    def visit_FunctionDef(self, node):
        self.function_names.append(node.name)
        args = [arg.arg for arg in node.args.args if arg.arg not in ('self', 'cls')]
        
        self.test_code += f"def test_{node.name}():\n"
        if args:
            default_args = ", ".join(["0" for _ in args])
            self.test_code += "    # TODO: remplacer les 0 par de vraies valeurs\n"
            self.test_code += f"    result = {node.name}({default_args})\n"
            self.test_code += "    assert result is not None\n\n"
        else:
            self.test_code += f"    result = {node.name}()\n"
            self.test_code += "    assert result is not None\n\n"
        
        self.generic_visit(node)


def extract_code(text: str) -> str:
    """Garde le bloc de code de la réponse du modèle, même s'il est entouré d'explications."""
    block = re.search(r"```(?:python)?[ \t]*\n(.*?)```", text, re.DOTALL)
    if block:
        return block.group(1).strip()
    return text.replace("```python", "").replace("```", "").strip()


def run_test_generation(
    code: str, client: LLMClient, analysis: str | None = None, prompt_code: str | None = None
) -> AgentResponse:
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return syntax_error_response("test_generation", e)

    generator = PytestSkeletonGenerator()
    generator.visit(tree)

    if not generator.function_names:
        return AgentResponse(
            agent="test_generation", status="ok", 
            result="Aucune fonction trouvée. Impossible de générer des tests.",
            tokens_in=0, tokens_out=0, latency_s=0.1
        )

    prompt = TEST_GENERATION_PROMPT_TEMPLATE.format(
        skeleton=generator.test_code,
        function_names=", ".join(generator.function_names),
        code=code if prompt_code is None else prompt_code
    )
    # Mode multi-agent : l'analyse de l'agent précédent est transmise
    if analysis:
        prompt += ANALYSIS_CONTEXT_TEMPLATE.format(analysis=analysis)
    
    response = client.generate(prompt)
    llm_code = response.text if response.text else ""
    
    final_tests = generator.test_code
    
    if llm_code:
        clean_llm_code = extract_code(llm_code)
        try:
            ast.parse(clean_llm_code)
            final_tests = clean_llm_code
        except SyntaxError:
            pass

    return AgentResponse(
        agent="test_generation", status="ok",
        result=final_tests,
        tokens_in=response.input_tokens, tokens_out=response.output_tokens,
        latency_s=response.latency_ms / 1000.0
    )