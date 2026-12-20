"""Provider presets: name, request format, address and key source for each provider.

Adding a provider usually means adding one entry. "format" selects the translator:
"openai-chat" (pygig.ai.openai_chat) or "anthropic" (pygig.ai.anthropic).
"""

PRESETS = [
    # Providers that need an API key.
    {"id": "openai", "label": "OpenAI", "format": "openai-chat",
     "base_url": "https://api.openai.com/v1", "needs_key": True,
     "key_env": "OPENAI_API_KEY", "key_url": "https://platform.openai.com/api-keys"},
    {"id": "anthropic", "label": "Anthropic (Claude)", "format": "anthropic",
     "base_url": "https://api.anthropic.com/v1", "needs_key": True,
     "key_env": "ANTHROPIC_API_KEY", "key_url": "https://platform.claude.com/settings/keys"},
    {"id": "openrouter", "label": "OpenRouter", "format": "openai-chat",
     "base_url": "https://openrouter.ai/api/v1", "needs_key": True,
     "key_env": "OPENROUTER_API_KEY", "key_url": "https://openrouter.ai/keys"},
    {"id": "gemini", "label": "Google Gemini", "format": "openai-chat",
     "base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "needs_key": True,
     "key_env": "GEMINI_API_KEY", "key_url": "https://aistudio.google.com/apikey"},
    {"id": "deepseek", "label": "DeepSeek", "format": "openai-chat",
     "base_url": "https://api.deepseek.com", "needs_key": True,
     "key_env": "DEEPSEEK_API_KEY", "key_url": "https://platform.deepseek.com/api_keys"},
    {"id": "mistral", "label": "Mistral", "format": "openai-chat",
     "base_url": "https://api.mistral.ai/v1", "needs_key": True,
     "key_env": "MISTRAL_API_KEY", "key_url": "https://console.mistral.ai/api-keys"},
    {"id": "groq", "label": "Groq", "format": "openai-chat",
     "base_url": "https://api.groq.com/openai/v1", "needs_key": True,
     "key_env": "GROQ_API_KEY", "key_url": "https://console.groq.com/keys"},
    {"id": "xai", "label": "xAI", "format": "openai-chat",
     "base_url": "https://api.x.ai/v1", "needs_key": True,
     "key_env": "XAI_API_KEY", "key_url": "https://console.x.ai"},
    {"id": "together", "label": "Together AI", "format": "openai-chat",
     "base_url": "https://api.together.xyz/v1", "needs_key": True,
     "key_env": "TOGETHER_API_KEY", "key_url": "https://api.together.xyz/settings/api-keys"},
    {"id": "kimi", "label": "Kimi (Moonshot)", "format": "openai-chat",
     "base_url": "https://api.moonshot.ai/v1", "needs_key": True,
     "key_env": "KIMI_API_KEY", "key_url": ""},

    # Models on this computer: no key needed.
    # 127.0.0.1, not "localhost": on some systems "localhost" means the IPv6
    # address ::1, where these servers are not listening.
    {"id": "ollama", "label": "Ollama (on this computer)", "format": "openai-chat",
     "base_url": "http://127.0.0.1:11434/v1", "needs_key": False,
     "key_env": "", "key_url": ""},
    {"id": "lmstudio", "label": "LM Studio (on this computer)", "format": "openai-chat",
     "base_url": "http://127.0.0.1:1234/v1", "needs_key": False,
     "key_env": "", "key_url": ""},
]


def get_preset(provider_id):
    """Return the preset with this id, e.g. get_preset("openai")."""
    for preset in PRESETS:
        if preset["id"] == provider_id:
            return preset
    raise RuntimeError(f'Unknown provider "{provider_id}" in the settings. Type /model to choose again.')
