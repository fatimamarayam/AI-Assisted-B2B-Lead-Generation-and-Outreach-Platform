"""L2 model router: one place to choose the LLM per task (SDD 3.5, NFR-MAIN-02).
Default is a local Ollama model, so no data leaves the machine (C-06). A workspace may set its own
OpenAI-compatible key (FR-M02-05); jobs run inside use_workspace_llm(), and then that model is used."""
from contextlib import contextmanager
from contextvars import ContextVar

from app.core.config import get_settings

PROVIDERS = {  # OpenAI-compatible endpoints; the user may type any model name the provider offers
    "openai": ("https://api.openai.com/v1", "gpt-4o-mini"),
    "groq": ("https://api.groq.com/openai/v1", "openai/gpt-oss-20b"),  # fast (~1000 tok/s); llama-3.3-70b is enterprise-only on Groq (Dec 2026)
    "openrouter": ("https://openrouter.ai/api/v1", "meta-llama/llama-3.3-70b-instruct:free"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/", "gemini-2.5-flash"),
}
_workspace_llm: ContextVar[dict | None] = ContextVar("workspace_llm", default=None)


def workspace_llm_config(workspace) -> dict | None:
    if not workspace or not workspace.llm_provider or not workspace.llm_api_key_enc:
        return None
    from app.core.crypto import decrypt
    base, default_model = PROVIDERS[workspace.llm_provider]
    return {"provider": workspace.llm_provider, "base_url": base, "model": workspace.llm_model or default_model,
            "api_key": decrypt(workspace.llm_api_key_enc)}


@contextmanager
def use_workspace_llm(workspace_id: str | None):
    """Run the block with the workspace's own LLM key, if it set one."""
    cfg = None
    if workspace_id:
        from app.core.db import SessionLocal
        from app.modules.auth.models import Workspace
        with SessionLocal() as db:
            cfg = workspace_llm_config(db.get(Workspace, workspace_id))
    token = _workspace_llm.set(cfg)
    try:
        yield cfg
    finally:
        _workspace_llm.reset(token)


def chat_model(task: str = "extract"):
    s = get_settings()
    temperature = 0.4 if task == "write" else 0.0
    cfg = _workspace_llm.get()
    if cfg:
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model=cfg["model"], base_url=cfg["base_url"], api_key=cfg["api_key"],
                          temperature=temperature, timeout=s.llm_timeout_s, max_retries=2)

    from langchain_ollama import ChatOllama
    model = {"extract": s.model_extract, "write": s.model_write, "classify": s.model_classify}[task]
    # num_ctx: Ollama's default context (about 4k tokens) silently cuts long prompts, so set it explicitly.
    extra = {"num_gpu": s.llm_num_gpu} if s.llm_num_gpu is not None else {}
    if is_thinking_model(model):
        extra["reasoning"] = False  # Qwen3 / Qwen3.5 think by default: direct answers are faster and keep JSON clean
    return ChatOllama(model=model, base_url=s.ollama_base_url, temperature=temperature,
                      num_ctx=s.llm_num_ctx, client_kwargs={"timeout": s.llm_timeout_s}, **extra)


def is_thinking_model(model: str) -> bool:
    """Models that write a <think> block unless told not to (Qwen3 family, DeepSeek-R1, gpt-oss)."""
    m = (model or "").lower()
    return m.startswith(("qwen3", "deepseek-r1")) and "instruct" not in m
