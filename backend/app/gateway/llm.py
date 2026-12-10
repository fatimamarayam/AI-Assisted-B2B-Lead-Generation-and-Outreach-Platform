"""L2 model router: one place to choose the LLM per task (SDD 3.5, NFR-MAIN-02).
Default is a local Ollama model, so no data leaves the machine (C-06)."""
from app.core.config import get_settings


def chat_model(task: str = "extract"):
    from langchain_ollama import ChatOllama

    s = get_settings()
    model = {"extract": s.model_extract, "write": s.model_write, "classify": s.model_classify}[task]
    temperature = 0.4 if task == "write" else 0.0
    # num_ctx: Ollama's default context (about 4k tokens) silently cuts long prompts, so set it explicitly.
    extra = {"num_gpu": s.llm_num_gpu} if s.llm_num_gpu is not None else {}
    return ChatOllama(model=model, base_url=s.ollama_base_url, temperature=temperature,
                      num_ctx=s.llm_num_ctx, client_kwargs={"timeout": s.llm_timeout_s}, **extra)
