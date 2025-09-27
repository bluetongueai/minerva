import asyncio
import logging
from typing import Any, Dict, List, Optional, Type, Union

from pydantic import BaseModel

from src.clients.factory import LLMClientFactory
from src.types.llm_types import (
    CompletionConfig,
    CompletionResponse,
    EmbeddingConfig,
    EmbeddingResponse,
    ILLMClient,
    LLMClientConfig,
    LLMProvider,
    Message,
    StructuredOutputConfig,
)

logger = logging.getLogger(__name__)


class LLMManager:

    def __init__(self, default_client: Optional[ILLMClient] = None):
        self._clients: Dict[str, ILLMClient] = {}
        self._default_client = default_client

    def add_client(self, name: str, client: ILLMClient):
        self._clients[name] = client
        if not self._default_client:
            self._default_client = client

    def create_client(
        self,
        name: str,
        api_url: Optional[str] = None,
        provider: Optional[LLMProvider] = None,
        config: Optional[LLMClientConfig] = None
    ) -> ILLMClient:
        client = LLMClientFactory.create_client(api_url, provider, config)
        self.add_client(name, client)
        return client

    def get_client(self, name: Optional[str] = None) -> ILLMClient:
        if name:
            if name not in self._clients:
                raise ValueError(f"Client '{name}' not found")
            return self._clients[name]

        if not self._default_client:
            raise ValueError("No default client configured")
        return self._default_client

    def set_default_client(self, name: str):
        if name not in self._clients:
            raise ValueError(f"Client '{name}' not found")
        self._default_client = self._clients[name]

    async def complete(
        self,
        messages: List[Message],
        config: CompletionConfig,
        client_name: Optional[str] = None
    ) -> CompletionResponse:
        client = self.get_client(client_name)
        return await client.complete(messages, config)

    async def complete_structured(
        self,
        messages: List[Message],
        output_model: Type[BaseModel],
        completion_config: CompletionConfig,
        client_name: Optional[str] = None,
        strict: bool = True,
        max_retries: int = 3
    ) -> BaseModel:
        client = self.get_client(client_name)
        output_config = StructuredOutputConfig(
            schema_model=output_model,
            strict=strict,
            max_retries=max_retries
        )
        return await client.complete_structured(messages, output_config, completion_config)

    async def embed(
        self,
        texts: Union[str, List[str]],
        config: EmbeddingConfig,
        client_name: Optional[str] = None
    ) -> EmbeddingResponse:
        client = self.get_client(client_name)
        return await client.embed(texts, config)

    async def health_check(self, client_name: Optional[str] = None) -> bool:
        client = self.get_client(client_name)
        return await client.health_check()

    async def health_check_all(self) -> Dict[str, bool]:
        results = {}
        tasks = {
            name: client.health_check()
            for name, client in self._clients.items()
        }

        if tasks:
            completed = await asyncio.gather(*tasks.values(), return_exceptions=True)
            for name, result in zip(tasks.keys(), completed):
                if isinstance(result, Exception):
                    logger.error(f"Health check failed for '{name}': {result}")
                    results[name] = False
                else:
                    results[name] = result

        return results


class ConversationManager:

    def __init__(self):
        self.conversations: Dict[str, List[Message]] = {}

    def create_conversation(self, conversation_id: str, system_prompt: Optional[str] = None):
        messages = []
        if system_prompt:
            messages.append(Message(role="system", content=system_prompt))
        self.conversations[conversation_id] = messages

    def add_message(self, conversation_id: str, message: Message):
        if conversation_id not in self.conversations:
            self.create_conversation(conversation_id)
        self.conversations[conversation_id].append(message)

    def get_messages(self, conversation_id: str) -> List[Message]:
        if conversation_id not in self.conversations:
            raise ValueError(f"Conversation '{conversation_id}' not found")
        return self.conversations[conversation_id]

    def clear_conversation(self, conversation_id: str):
        if conversation_id in self.conversations:
            del self.conversations[conversation_id]

    def trim_conversation(
        self,
        conversation_id: str,
        max_messages: Optional[int] = None,
        preserve_system: bool = True
    ) -> List[Message]:
        if conversation_id not in self.conversations:
            raise ValueError(f"Conversation '{conversation_id}' not found")

        messages = self.conversations[conversation_id]

        if max_messages and len(messages) > max_messages:
            if preserve_system and messages and messages[0].role == "system":
                system_message = messages[0]
                trimmed = [system_message] + messages[-(max_messages - 1):]
            else:
                trimmed = messages[-max_messages:]
            self.conversations[conversation_id] = trimmed

        return self.conversations[conversation_id]


def create_message(role: str, content: str, name: Optional[str] = None) -> Message:
    return Message(role=role, content=content, name=name)


def create_chat_messages(
    user_message: str,
    system_prompt: Optional[str] = None,
    assistant_prefix: Optional[str] = None
) -> List[Message]:
    messages = []

    if system_prompt:
        messages.append(create_message("system", system_prompt))

    messages.append(create_message("user", user_message))

    if assistant_prefix:
        messages.append(create_message("assistant", assistant_prefix))

    return messages


async def simple_complete(
    prompt: str,
    model: str = "gpt-3.5-turbo",
    api_url: Optional[str] = None,
    temperature: float = 0.7,
    max_tokens: Optional[int] = None
) -> str:
    client = LLMClientFactory.create_client(api_url=api_url)
    messages = [Message(role="user", content=prompt)]
    config = CompletionConfig(
        model=model,
        temperature=temperature,
        max_tokens=max_tokens
    )
    response = await client.complete(messages, config)
    return response.content


async def simple_embed(
    texts: Union[str, List[str]],
    model: str = "text-embedding-3-small",
    api_url: Optional[str] = None
) -> List[List[float]]:
    client = LLMClientFactory.create_client(api_url=api_url)
    config = EmbeddingConfig(model=model)
    response = await client.embed(texts, config)
    return response.embeddings