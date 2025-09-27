from typing import List, Optional

from src.clients.base_client import BaseLLMClient
from src.logger import get_logger
from src.types.llm_types import LLMClientConfig, LLMProvider

logger = get_logger(__name__)


class OpenAIClient(BaseLLMClient):

    def __init__(self, config: LLMClientConfig):
        logger.info("Initializing OpenAI client")
        if config.provider != LLMProvider.OPENAI:
            logger.debug(f"Overriding provider from {config.provider.value} to OPENAI")
            config.provider = LLMProvider.OPENAI
        super().__init__(config)
        logger.debug("OpenAI client initialized successfully")

    def get_supported_models(self) -> List[str]:
        logger.trace("Getting supported OpenAI models")
        models = [
            "gpt-4o",
            "gpt-4o-2024-11-20",
            "gpt-4o-2024-08-06",
            "gpt-4o-2024-05-13",
            "gpt-4o-mini",
            "gpt-4o-mini-2024-07-18",
            "gpt-4-turbo",
            "gpt-4-turbo-2024-04-09",
            "gpt-4-turbo-preview",
            "gpt-4-0125-preview",
            "gpt-4-1106-preview",
            "gpt-4",
            "gpt-4-0613",
            "gpt-3.5-turbo",
            "gpt-3.5-turbo-0125",
            "gpt-3.5-turbo-1106",
            "text-embedding-3-small",
            "text-embedding-3-large",
            "text-embedding-ada-002",
        ]
        logger.trace(f"Returning {len(models)} supported OpenAI models")
        return models

    def _prepare_model_name(self, model: str) -> str:
        logger.trace(f"OpenAI model name preparation - input: {model}, output: {model} (no transformation)")
        return model