import os
from typing import Optional, Type
from urllib.parse import urlparse

from src.clients.anthropic_client import AnthropicClient
from src.clients.base_client import BaseLLMClient
from src.clients.local_client import LocalLLMClient
from src.clients.openai_client import OpenAIClient
from src.types.llm.client import LLMClient
from src.config import LLMClientConfig, LLMProvider


class LLMClientFactory:

    _client_registry = {
        LLMProvider.OPENAI: OpenAIClient,
        LLMProvider.ANTHROPIC: AnthropicClient,
        LLMProvider.GOOGLE: BaseLLMClient,
        LLMProvider.COHERE: BaseLLMClient,
        LLMProvider.AZURE: BaseLLMClient,
        LLMProvider.BEDROCK: BaseLLMClient,
        LLMProvider.VERTEX: BaseLLMClient,
        LLMProvider.GROQ: BaseLLMClient,
        LLMProvider.DEEPSEEK: BaseLLMClient,
        LLMProvider.MISTRAL: BaseLLMClient,
        LLMProvider.TOGETHER: BaseLLMClient,
        LLMProvider.REPLICATE: BaseLLMClient,
        LLMProvider.HUGGINGFACE: BaseLLMClient,
        LLMProvider.OLLAMA: LocalLLMClient,
        LLMProvider.LMSTUDIO: LocalLLMClient,
        LLMProvider.LLAMACPP: LocalLLMClient,
        LLMProvider.OPENAI_COMPATIBLE: LocalLLMClient,
    }

    @classmethod
    def create_client(
        cls,
        api_url: Optional[str] = None,
        provider: Optional[LLMProvider] = None,
        config: Optional[LLMClientConfig] = None
    ) -> LLMClient:
        if config:
            return cls._create_from_config(config)

        api_url = api_url or os.environ.get("LLM_API_URL")
        if not api_url and not provider:
            raise ValueError("Either api_url or provider must be specified")

        if not provider:
            provider = cls._detect_provider(api_url)

        client_config = cls._build_config(provider, api_url)
        return cls._create_from_config(client_config)

    @classmethod
    def _detect_provider(cls, api_url: str) -> LLMProvider:
        parsed = urlparse(api_url)
        hostname = parsed.hostname or ""
        path = parsed.path.lower()

        provider_patterns = {
            "api.openai.com": LLMProvider.OPENAI,
            "api.anthropic.com": LLMProvider.ANTHROPIC,
            "generativelanguage.googleapis.com": LLMProvider.GOOGLE,
            "api.cohere.ai": LLMProvider.COHERE,
            ".openai.azure.com": LLMProvider.AZURE,
            "bedrock-runtime": LLMProvider.BEDROCK,
            "vertexai.googleapis.com": LLMProvider.VERTEX,
            "api.groq.com": LLMProvider.GROQ,
            "api.deepseek.com": LLMProvider.DEEPSEEK,
            "api.mistral.ai": LLMProvider.MISTRAL,
            "api.together.xyz": LLMProvider.TOGETHER,
            "api.replicate.com": LLMProvider.REPLICATE,
            "api-inference.huggingface.co": LLMProvider.HUGGINGFACE,
        }

        for pattern, provider in provider_patterns.items():
            if pattern in hostname:
                return provider

        if "localhost" in hostname or "127.0.0.1" in hostname or "0.0.0.0" in hostname:
            port = parsed.port
            if port == 11434 or "ollama" in path:
                return LLMProvider.OLLAMA
            elif port == 1234:
                return LLMProvider.LMSTUDIO
            elif port == 8080:
                return LLMProvider.LLAMACPP
            else:
                return LLMProvider.OPENAI_COMPATIBLE

        return LLMProvider.OPENAI_COMPATIBLE

    @classmethod
    def _build_config(cls, provider: LLMProvider, api_url: Optional[str] = None) -> LLMClientConfig:
        config_dict = {"provider": provider}

        if api_url:
            parsed = urlparse(api_url)
            if provider in [LLMProvider.OLLAMA, LLMProvider.LMSTUDIO,
                          LLMProvider.LLAMACPP, LLMProvider.OPENAI_COMPATIBLE]:
                config_dict["api_base"] = api_url
            else:
                config_dict["api_url"] = api_url

        env_mappings = {
            LLMProvider.OPENAI: "OPENAI_API_KEY",
            LLMProvider.ANTHROPIC: "ANTHROPIC_API_KEY",
            LLMProvider.GOOGLE: "GOOGLE_API_KEY",
            LLMProvider.COHERE: "COHERE_API_KEY",
            LLMProvider.GROQ: "GROQ_API_KEY",
            LLMProvider.DEEPSEEK: "DEEPSEEK_API_KEY",
            LLMProvider.MISTRAL: "MISTRAL_API_KEY",
            LLMProvider.TOGETHER: "TOGETHER_API_KEY",
            LLMProvider.REPLICATE: "REPLICATE_API_TOKEN",
            LLMProvider.HUGGINGFACE: "HUGGINGFACE_API_KEY",
        }

        if provider == LLMProvider.AZURE:
            config_dict["api_key"] = os.environ.get("AZURE_API_KEY", "")
            config_dict["api_version"] = os.environ.get("AZURE_API_VERSION", "2024-02-15-preview")
        elif provider == LLMProvider.BEDROCK:
            config_dict["region"] = os.environ.get("AWS_DEFAULT_REGION", "us-east-1")
        elif provider == LLMProvider.VERTEX:
            config_dict["project_id"] = os.environ.get("GCP_PROJECT_ID", "")
            config_dict["region"] = os.environ.get("GCP_REGION", "us-central1")
        elif provider in env_mappings:
            api_key_env = env_mappings[provider]
            config_dict["api_key"] = os.environ.get(api_key_env, "")

        generic_api_key = os.environ.get("LLM_API_KEY")
        if generic_api_key and not config_dict.get("api_key"):
            config_dict["api_key"] = generic_api_key

        return LLMClientConfig(**config_dict)

    @classmethod
    def _create_from_config(cls, config: LLMClientConfig) -> LLMClient:
        client_class = cls._client_registry.get(config.provider, BaseLLMClient)
        return client_class(config)

    @classmethod
    def register_client(cls, provider: LLMProvider, client_class: Type[LLMClient]):
        cls._client_registry[provider] = client_class