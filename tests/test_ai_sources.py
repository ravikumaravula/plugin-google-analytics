"""Which GA4 session sources count as AI assistants."""

import pytest
from google_analytics_ai_sources import ai_source


@pytest.mark.parametrize("source, name", [
    ("chatgpt.com", "ChatGPT"), ("chat.openai.com", "ChatGPT"), ("chatgpt", "ChatGPT"), ("ChatGPT.com ", "ChatGPT"),
    ("perplexity.ai", "Perplexity AI"), ("www.perplexity.ai", "Perplexity AI"), ("perplexity", "Perplexity AI"),
    ("gemini.google.com", "Gemini"), ("copilot.microsoft.com", "Copilot"), ("claude.ai", "Claude"),
    ("you.com", "You.com"), ("chat.deepseek.com", "DeepSeek"), ("grok.com", "Grok"),
])
def test_assistants(source, name):
    assert ai_source(source) == name


@pytest.mark.parametrize("source", [
    "", "(direct)", "(not set)", "google", "google.com", "bing", "thankyou.com", "notclaude.ai", "claude.ai.example.com",
    "microsoft.com", "x.com",
])
def test_everything_else(source):
    assert ai_source(source) == ""
