from typing import List, Optional

from src.clients.base_client import BaseLLMClient
from src.logger import get_logger
from src.types.llm_types import LLMClientConfig, LLMProvider

logger = get_logger(__name__)


class LocalLLMClient(BaseLLMClient):

    def __init__(self, config: LLMClientConfig):
        logger.info(f"Initializing LocalLLMClient with provider: {config.provider.value}")

        if config.provider not in [
            LLMProvider.OLLAMA,
            LLMProvider.LMSTUDIO,
            LLMProvider.LLAMACPP,
            LLMProvider.OPENAI_COMPATIBLE
        ]:
            logger.error(f"Invalid provider for LocalLLMClient: {config.provider.value}")
            raise ValueError(f"Invalid provider for LocalLLMClient: {config.provider}")

        if config.provider == LLMProvider.OLLAMA and not config.api_base:
            config.api_base = "http://localhost:11434"
            logger.debug("Set default Ollama API base to http://localhost:11434")
        elif config.provider == LLMProvider.LMSTUDIO and not config.api_base:
            config.api_base = "http://localhost:1234/v1"
            logger.debug("Set default LMStudio API base to http://localhost:1234/v1")
        elif config.provider == LLMProvider.LLAMACPP and not config.api_base:
            config.api_base = "http://localhost:8080/v1"
            logger.debug("Set default LlamaCpp API base to http://localhost:8080/v1")

        super().__init__(config)
        logger.debug(f"LocalLLMClient initialized successfully with API base: {config.api_base}")

    def get_supported_models(self) -> List[str]:
        logger.trace(f"Getting supported models for {self.config.provider.value}")

        if self.config.provider == LLMProvider.OLLAMA:
            models = [
                "llama3.3:latest",
                "llama3.2:latest",
                "llama3.1:latest",
                "qwen2.5:latest",
                "gemma2:latest",
                "phi3:latest",
                "mistral:latest",
                "mixtral:latest",
                "codellama:latest",
                "deepseek-coder-v2:latest",
                "nomic-embed-text:latest",
                "mxbai-embed-large:latest",
            ]
            logger.trace(f"Returning {len(models)} Ollama models")
            return models
        else:
            logger.trace(f"No predefined models for provider {self.config.provider.value}")
            return []

    async def list_available_models(self) -> List[str]:
        logger.info(f"Listing available models for {self.config.provider.value}")

        if self.config.provider == LLMProvider.OLLAMA:
            import aiohttp
            try:
                logger.debug(f"Fetching models from Ollama API at {self.config.api_base}/api/tags")

                async with aiohttp.ClientSession() as session:
                    async with session.get(f"{self.config.api_base}/api/tags") as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            models = [model["name"] for model in data.get("models", [])]
                            logger.info(f"Found {len(models)} available Ollama models")
                            logger.trace(f"Available models: {models}")
                            return models
                        else:
                            logger.warning(f"Failed to fetch Ollama models, status: {resp.status}")

            except Exception as e:
                logger.error(f"Error fetching Ollama models: {str(e)}")
                logger.debug(f"Error type: {type(e).__name__}")

        logger.debug("Falling back to predefined supported models")
        return self.get_supported_models()