from abc import ABC, abstractmethod
from typing import List, Optional, Union

from pydantic import BaseModel
from src.config import CompletionConfig, EmbeddingConfig, StructuredOutputConfig, LLMProvider
from src.types.llm.message import Message
from src.types.llm.completion_response import CompletionResponse
from src.types.llm.embedding_response import EmbeddingResponse

class LLMClient(ABC):

    @abstractmethod
    async def complete(
        self,
        messages: List[Message],
        config: Optional[CompletionConfig] = None
    ) -> CompletionResponse:
        pass

    @abstractmethod
    async def complete_structured(
        self,
        messages: List[Message],
        output_config: StructuredOutputConfig,
        completion_config: Optional[CompletionConfig] = None
    ) -> BaseModel:
        pass

    @abstractmethod
    async def embed(
        self,
        texts: Union[str, List[str]],
        config: Optional[EmbeddingConfig] = None
    ) -> EmbeddingResponse:
        pass

    @abstractmethod
    async def health_check(self, model: Optional[str] = None) -> bool:
        pass

    @abstractmethod
    def get_provider(self) -> LLMProvider:
        pass

    @abstractmethod
    def get_supported_models(self) -> List[str]:
        pass
