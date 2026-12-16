"""Fail if any AI/LLM software could be used by the pipeline.

Two layers: a reviewed allowlist (anything unknown fails, including AI tools
that don't exist yet) and a blocklist (known AI names fail even if someone adds
them to the allowlist).
"""

import ast
import re
import sys
import tomllib

from ctami.config import ROOT

# Every package in uv.lock, reviewed by a person. Extend only after checking.
REVIEWED_PACKAGES = {
    "ctami",
    # direct
    "httpx", "openpyxl", "polars", "pydantic", "pyyaml", "pytest",
    # pulled in by the above
    "annotated-types", "anyio", "certifi", "colorama", "et-xmlfile", "h11", "httpcore", "idna",
    "iniconfig", "packaging", "pluggy", "polars-runtime-32", "pydantic-core",
    "pygments", "typing-extensions", "typing-inspection",
}
REVIEWED_IMPORTS = {"ctami", "httpx", "openpyxl", "polars", "pydantic", "yaml", "pytest"}

AI_NAME = re.compile(
    r"openai|anthropic|claude|gemini|generativeai|genai|mistral|cohere|ollama|llama|litellm"
    r"|langchain|langgraph|transformers|huggingface|hugging-face|vertexai|bedrock|groq"
    r"|replicate|dspy|torch|tensorflow|vllm|gpt|(^|[-_.])(ai|llm)($|[-_.])",
    re.IGNORECASE,
)
AI_HOST = re.compile(
    r"api\.openai\.com|api\.anthropic\.com|generativelanguage\.googleapis|aiplatform\.googleapis"
    r"|bedrock-runtime|api\.mistral\.ai|api\.cohere|api\.groq\.com|openrouter\.ai"
    r"|huggingface\.co|localhost:11434",
    re.IGNORECASE,
)


def locked_packages() -> set[str]:
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    return {package["name"] for package in lock["package"]}


def imported_modules() -> dict[str, str]:
    """Top-level name of every module imported anywhere in our Python -> file."""
    found = {}
    for folder in ("src", "tests", "scripts"):
        for path in sorted((ROOT / folder).rglob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    names = [node.module]
                else:
                    continue
                for name in names:
                    found[name.split(".")[0]] = str(path.relative_to(ROOT))
    return found


def test_every_locked_package_was_reviewed():
    assert locked_packages() - REVIEWED_PACKAGES == set()


def test_every_import_was_reviewed():
    allowed = REVIEWED_IMPORTS | set(sys.stdlib_module_names)
    assert {m: f for m, f in imported_modules().items() if m not in allowed} == {}


def test_no_known_ai_names():
    names = locked_packages() | set(imported_modules()) | REVIEWED_PACKAGES | REVIEWED_IMPORTS
    assert sorted(name for name in names if AI_NAME.search(name)) == []


def test_no_ai_service_addresses():
    files = [ROOT / "Makefile", ROOT / "tools.lock"]
    for folder in ("src", "config", "templates", "scripts"):
        files += [p for p in sorted((ROOT / folder).rglob("*")) if p.suffix != ".pyc"]
    hits = [
        str(path.relative_to(ROOT))
        for path in files
        if path.is_file() and AI_HOST.search(path.read_text(encoding="utf-8", errors="ignore"))
    ]
    assert hits == []


def test_the_blocklist_catches_what_it_should():
    for name in ("openai", "anthropic", "langchain-core", "google-genai", "some-ai", "llm"):
        assert AI_NAME.search(name), name
    for name in ("certifi", "pydantic", "email", "httpx"):
        assert not AI_NAME.search(name), name
