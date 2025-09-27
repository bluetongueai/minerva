from typing import List

from src.clients.base_client import BaseLLMClient
from src.logger import get_logger
from src.types.llm_types import LLMClientConfig, LLMProvider

logger = get_logger(__name__)


class AnthropicClient(BaseLLMClient):

    def __init__(self, config: LLMClientConfig):
        logger.info("Initializing Anthropic client")
        if config.provider != LLMProvider.ANTHROPIC:
            logger.debug(f"Overriding provider from {config.provider.value} to ANTHROPIC")
            config.provider = LLMProvider.ANTHROPIC
        super().__init__(config)
        logger.debug("Anthropic client initialized successfully")

    def get_supported_models(self) -> List[str]:
        logger.trace("Getting supported Anthropic models")
        models = [
            "claude-3-5-sonnet-20241022",
            "claude-3-5-haiku-20241022",
            "claude-3-opus-20240229",
            "claude-3-sonnet-20240229",
            "claude-3-haiku-20240307",
            "claude-2.1",
            "claude-2.0",
            "claude-instant-1.2",
        ]
        logger.trace(f"Returning {len(models)} supported Anthropic models")
        return models

    def _prepare_model_name(self, model: str) -> str:
        logger.trace(f"Anthropic model name preparation - input: {model}, output: {model} (no transformation)")
        return model