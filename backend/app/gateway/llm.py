"""L2 model router: one place to choose the LLM per task (SDD 3.5, NFR-MAIN-02).
Default is a local Ollama model, so no data leaves the machine (C-06)."""
from app.core.config import get_settings


def chat_model(task: str = "extract"):
    from langchain_ollama import ChatOllama

    s = get_settings()
    model = {"extract": s.model_extract, "write": s.model_write, "classify": s.model_classify}[task]
    temperature = 0.4 if task == "write" else 0.0
    return ChatOllama(model=model, base_url=s.ollama_base_url, temperature=temperature)
