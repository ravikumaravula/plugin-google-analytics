"""Which GA4 session sources are AI assistants.

GA4 reports either the referring host (`chatgpt.com`) or a utm_source, which
some assistants set to a bare name (`perplexity`). To add an assistant, add its
hosts or names here; the next sync labels new rows, and a new name also needs a
colour in widget/report/charts.tsx or it is drawn as "Other AI".
"""

from __future__ import annotations

AI_SOURCES: dict[str, tuple[str, ...]] = {
    "ChatGPT":       ("chatgpt.com", "openai.com", "chatgpt", "openai"),
    "Perplexity AI": ("perplexity.ai", "perplexity"),
    "Gemini":        ("gemini.google.com", "bard.google.com", "gemini"),
    "Copilot":       ("copilot.microsoft.com", "copilot.com", "copilot"),
    "Claude":        ("claude.ai", "claude"),
    "DeepSeek":      ("deepseek.com", "deepseek"),
    "Grok":          ("grok.com", "x.ai", "grok"),
    "Meta AI":       ("meta.ai",),
    "Mistral":       ("mistral.ai", "mistral"),
    "You.com":       ("you.com",),
    "Phind":         ("phind.com", "phind"),
}

_NAMES = {source: name for name, sources in AI_SOURCES.items() for source in sources}


def ai_source(session_source: str) -> str:
    """The assistant's name, or '' for any other source. A host matches itself
    and its subdomains, never part of another name (`thankyou.com`)."""
    host = session_source.strip().lower()
    while host:
        if host in _NAMES:
            return _NAMES[host]
        _, dot, parent = host.partition(".")
        host = parent if "." in parent else ""
    return ""
