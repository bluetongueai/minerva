import json
from typing import Any, Dict, List, Optional, Type, Union

import litellm
from litellm import acompletion, aembedding
from pydantic import BaseModel, ValidationError

from src.logger import get_logger
from src.types.llm.message import Message
from src.types.llm.completion_response import CompletionResponse
from src.types.llm.embedding_response import EmbeddingResponse
from src.types.llm.client import LLMClient
from src.config import (
    CompletionConfig,
    EmbeddingConfig,
    LLMClientConfig,
    LLMProvider,
    StructuredOutputConfig,
)

logger = get_logger(__name__)


class BaseLLMClient(LLMClient):

    def __init__(self, config: LLMClientConfig):
        self.config = config
        logger.info(f"Initializing {self.__class__.__name__} with provider: {config.provider.value}")
        logger.debug(f"Config details - API base: {config.api_base}, Timeout: {config.timeout}, Max retries: {config.max_retries}")
        self._setup_litellm()
        logger.debug(f"{self.__class__.__name__} initialization complete")

    def _setup_litellm(self):
        logger.trace("Setting up LiteLLM configuration")
        litellm.set_verbose = False
        litellm.drop_params = True

        if self.config.api_key:
            litellm.api_key = self.config.api_key
            logger.trace("API key configured")

        if self.config.api_base:
            litellm.api_base = self.config.api_base
            logger.debug(f"API base set to: {self.config.api_base}")

        if self.config.api_version:
            litellm.api_version = self.config.api_version
            logger.trace(f"API version set to: {self.config.api_version}")

        if self.config.timeout:
            litellm.request_timeout = self.config.timeout
            logger.debug(f"Request timeout set to: {self.config.timeout} seconds")

        if self.config.max_retries:
            litellm.num_retries = self.config.max_retries
            logger.debug(f"Max retries set to: {self.config.max_retries}")

    def _prepare_model_name(self, model: str) -> str:
        logger.trace(f"Preparing model name for provider {self.config.provider.value}, input model: {model}")

        if self.config.provider == LLMProvider.OPENAI_COMPATIBLE:
            prepared = f"openai/{model}"
        elif self.config.provider == LLMProvider.OLLAMA:
            prepared = f"ollama/{model}"
        elif self.config.provider == LLMProvider.LMSTUDIO:
            prepared = f"openai/{model}"
        elif self.config.provider == LLMProvider.LLAMACPP:
            prepared = f"openai/{model}"
        elif self.config.provider in [
            LLMProvider.OPENAI, LLMProvider.ANTHROPIC, LLMProvider.GOOGLE,
            LLMProvider.COHERE, LLMProvider.MISTRAL, LLMProvider.GROQ,
            LLMProvider.DEEPSEEK, LLMProvider.TOGETHER, LLMProvider.REPLICATE
        ]:
            prepared = model
        elif self.config.provider == LLMProvider.AZURE:
            prepared = f"azure/{model}"
        elif self.config.provider == LLMProvider.BEDROCK:
            prepared = f"bedrock/{model}"
        elif self.config.provider == LLMProvider.VERTEX:
            prepared = f"vertex_ai/{model}"
        elif self.config.provider == LLMProvider.HUGGINGFACE:
            prepared = f"huggingface/{model}"
        else:
            prepared = model

        logger.trace(f"Prepared model name: {prepared}")
        return prepared

    def _convert_messages(self, messages: List[Message]) -> List[Dict[str, Any]]:
        logger.trace(f"Converting {len(messages)} messages to dict format")
        converted = [msg.model_dump(exclude_none=True) for msg in messages]
        logger.trace(f"Messages converted successfully")
        return converted

    def _prepare_completion_params(self, config: CompletionConfig) -> Dict[str, Any]:
        logger.debug(f"Preparing completion parameters for model: {config.model}")
        logger.trace(f"Config settings - Temperature: {config.temperature}, Max tokens: {config.max_tokens}, Top p: {config.top_p}")

        params = config.model_dump(exclude_none=True)
        params["model"] = self._prepare_model_name(params["model"])

        if self.config.api_base:
            params["api_base"] = self.config.api_base
            logger.trace(f"Using API base: {self.config.api_base}")

        if self.config.api_key:
            params["api_key"] = self.config.api_key
            logger.trace("API key included in parameters")

        if self.config.custom_headers:
            params["extra_headers"] = self.config.custom_headers
            logger.trace(f"Custom headers included: {list(self.config.custom_headers.keys())}")

        logger.debug(f"Completion parameters prepared for model: {params['model']}")
        return params

    async def complete(
        self,
        messages: List[Message],
        config: Optional[CompletionConfig] = None
    ) -> CompletionResponse:
        if not config:
            logger.error("CompletionConfig is required but not provided")
            raise ValueError("CompletionConfig is required")

        logger.info(f"Starting completion request with model: {config.model}")
        logger.debug(f"Message count: {len(messages)}, First message role: {messages[0].role if messages else 'N/A'}")

        try:
            params = self._prepare_completion_params(config)
            params["messages"] = self._convert_messages(messages)

            logger.debug(f"Sending request to LiteLLM with model: {params['model']}")
            logger.trace(f"Full request parameters keys: {list(params.keys())}")

            response = await acompletion(**params)

            logger.debug(f"Received response from {response.model}, ID: {response.id}")

            content = response.choices[0].message.content
            finish_reason = response.choices[0].finish_reason

            logger.debug(f"LLM response content: {content}")
            logger.trace(f"Response finish reason: {finish_reason}, Content length: {len(content) if content else 0}")

            # Extract tool calls if present
            tool_calls = None
            if hasattr(response.choices[0].message, "tool_calls") and response.choices[0].message.tool_calls:
                tool_calls = []
                for tc in response.choices[0].message.tool_calls:
                    tool_calls.append({
                        "id": tc.id,
                        "type": getattr(tc, "type", "function"),
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments
                        }
                    })
                logger.debug(f"Extracted {len(tool_calls)} tool calls from response")

            usage = None
            if hasattr(response, "usage") and response.usage:
                usage = {
                    "prompt_tokens": response.usage.prompt_tokens,
                    "completion_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens
                }
                logger.info(f"Token usage - Prompt: {usage['prompt_tokens']}, Completion: {usage['completion_tokens']}, Total: {usage['total_tokens']}")

            completion_response = CompletionResponse(
                id=response.id,
                model=response.model,
                content=content,
                role="assistant",
                finish_reason=finish_reason,
                usage=usage,
                metadata={"provider": self.config.provider.value},
                tool_calls=tool_calls
            )

            logger.info(f"Completion successful for model: {config.model}")
            return completion_response

        except Exception as e:
            logger.error(f"Completion failed for model {config.model}: {str(e)}")
            logger.debug(f"Error type: {type(e).__name__}, Provider: {self.config.provider.value}")
            raise

    async def complete_structured(
        self,
        messages: List[Message],
        output_config: StructuredOutputConfig,
        completion_config: Optional[CompletionConfig] = None
    ) -> BaseModel:
        if not completion_config:
            logger.error("CompletionConfig is required for structured output")
            raise ValueError("CompletionConfig is required")

        logger.info(f"Starting structured completion with schema: {output_config.schema_model.__name__}")
        logger.debug(f"Strict mode: {output_config.strict}, Max retries: {output_config.max_retries}")

        schema = output_config.schema_model.model_json_schema()
        logger.trace(f"Generated JSON schema with {len(schema.get('properties', {}))} properties")

        config = completion_config.model_copy()
        config.response_format = {
            "type": "json_schema",
            "json_schema": {
                "name": output_config.schema_model.__name__,
                "strict": output_config.strict,
                "schema": schema
            }
        }

        logger.debug(f"Configured response format for structured output")

        for attempt in range(output_config.max_retries):
            logger.debug(f"Structured completion attempt {attempt + 1}/{output_config.max_retries}")

            try:
                response = await self.complete(messages, config)

                logger.debug(f"Structured LLM response content: {response.content}")
                logger.trace(f"Parsing JSON response of length {len(response.content)}")
                parsed_data = json.loads(response.content)

                logger.trace(f"Validating against schema model: {output_config.schema_model.__name__}")
                validated_model = output_config.schema_model(**parsed_data)

                if output_config.include_raw:
                    setattr(validated_model, "_raw_response", response.content)
                    logger.trace("Raw response included in validated model")

                logger.info(f"Structured completion successful for schema: {output_config.schema_model.__name__}")
                return validated_model

            except json.JSONDecodeError as e:
                logger.warning(f"JSON decoding failed (attempt {attempt + 1}/{output_config.max_retries}): {str(e)}")
                logger.debug(f"Failed content preview: {response.content[:200] if response.content else 'No content'}...")

                if attempt == output_config.max_retries - 1:
                    logger.error(f"Max retries reached for structured output, JSON decoding failed")
                    raise

            except ValidationError as e:
                logger.warning(f"Schema validation failed (attempt {attempt + 1}/{output_config.max_retries}): {str(e)}")
                logger.debug(f"Validation errors: {e.errors()}")

                if attempt == output_config.max_retries - 1:
                    logger.error(f"Max retries reached for structured output, validation failed")
                    raise

            error_message = Message(
                role="system",
                content=f"Previous response failed validation: {str(e)}. Please provide a valid JSON response matching the schema."
            )
            messages = messages + [error_message]
            logger.debug("Added error feedback message for retry")

    async def embed(
        self,
        texts: Union[str, List[str]],
        config: Optional[EmbeddingConfig] = None
    ) -> EmbeddingResponse:
        if not config:
            logger.error("EmbeddingConfig is required but not provided")
            raise ValueError("EmbeddingConfig is required")

        if isinstance(texts, str):
            texts = [texts]
            logger.debug("Converted single text string to list")

        logger.info(f"Starting embedding generation for {len(texts)} texts with model: {config.model}")
        logger.debug(f"Batch size: {config.batch_size}, Encoding format: {config.encoding_format}, Dimensions: {config.dimensions}")

        try:
            all_embeddings = []
            total_usage = {"prompt_tokens": 0, "total_tokens": 0}
            total_batches = (len(texts) + config.batch_size - 1) // config.batch_size

            logger.debug(f"Processing {total_batches} batches")

            for i in range(0, len(texts), config.batch_size):
                batch = texts[i:i + config.batch_size]
                batch_num = (i // config.batch_size) + 1

                logger.trace(f"Processing batch {batch_num}/{total_batches} with {len(batch)} texts")

                params = {
                    "model": self._prepare_model_name(config.model),
                    "input": batch,
                    "encoding_format": config.encoding_format
                }

                if config.dimensions:
                    params["dimensions"] = config.dimensions
                    logger.trace(f"Using custom dimensions: {config.dimensions}")

                if self.config.api_base:
                    params["api_base"] = self.config.api_base

                if self.config.api_key:
                    params["api_key"] = self.config.api_key

                logger.debug(f"Sending embedding request for batch {batch_num}")
                response = await aembedding(**params)

                logger.trace(f"Received {len(response.data)} embeddings in batch {batch_num}")

                for item in response.data:
                    # Handle both dict and object responses from LiteLLM
                    if isinstance(item, dict):
                        embedding = item.get('embedding')
                    else:
                        embedding = item.embedding
                    all_embeddings.append(embedding)
                    logger.trace(f"Added embedding with dimension: {len(embedding)}")

                if hasattr(response, "usage") and response.usage:
                    total_usage["prompt_tokens"] += response.usage.prompt_tokens
                    total_usage["total_tokens"] += response.usage.total_tokens
                    logger.debug(f"Batch {batch_num} tokens - Prompt: {response.usage.prompt_tokens}, Total: {response.usage.total_tokens}")

            logger.info(f"Successfully generated {len(all_embeddings)} embeddings")

            if total_usage["total_tokens"] > 0:
                logger.info(f"Total token usage - Prompt: {total_usage['prompt_tokens']}, Total: {total_usage['total_tokens']}")

            return EmbeddingResponse(
                embeddings=all_embeddings,
                model=config.model,
                usage=total_usage if total_usage["total_tokens"] > 0 else None,
                metadata={"provider": self.config.provider.value}
            )

        except Exception as e:
            logger.error(f"Embedding generation failed for model {config.model}: {str(e)}")
            logger.debug(f"Error type: {type(e).__name__}, Provider: {self.config.provider.value}")
            raise

    async def health_check(self, model: Optional[str] = None) -> bool:
        logger.info(f"Starting health check for {self.__class__.__name__}")

        try:
            test_message = [Message(role="user", content="test")]

            # Determine which model to use for health check
            if model:
                # Use explicitly provided model
                test_model = model
            else:
                # Try to use a supported model
                supported_models = self.get_supported_models()
                if supported_models:
                    test_model = supported_models[0]
                else:
                    # For providers without hardcoded model lists, skip health check
                    # These providers (OLLAMA, LMSTUDIO, etc.) need explicit model configuration
                    logger.warning(
                        f"No supported models found for provider {self.config.provider.value}. "
                        "Skipping health check. Provider will be marked as healthy by default."
                    )
                    return True

            logger.debug(f"Health check using model: {test_model}")

            test_config = CompletionConfig(
                model=test_model,
                max_tokens=5,
                temperature=0
            )

            await self.complete(test_message, test_config)

            logger.info(f"Health check successful for {self.__class__.__name__}")
            return True

        except Exception as e:
            logger.error(f"Health check failed for {self.__class__.__name__}: {str(e)}")
            logger.debug(f"Health check error type: {type(e).__name__}")
            return False

    def get_provider(self) -> LLMProvider:
        logger.trace(f"Returning provider: {self.config.provider.value}")
        return self.config.provider

    def get_supported_models(self) -> List[str]:
        logger.trace(f"Getting supported models for provider: {self.config.provider.value}")

        provider_models = {
            LLMProvider.OPENAI: [
                "gpt-4o", "gpt-4o-mini", "gpt-4-turbo", "gpt-4",
                "gpt-3.5-turbo", "text-embedding-3-small", "text-embedding-3-large"
            ],
            LLMProvider.ANTHROPIC: [
                "claude-3-5-sonnet-20241022", "claude-3-5-haiku-20241022",
                "claude-3-opus-20240229", "claude-3-sonnet-20240229"
            ],
            LLMProvider.GOOGLE: [
                "gemini-2.0-flash-exp", "gemini-1.5-pro", "gemini-1.5-flash"
            ],
            LLMProvider.COHERE: [
                "command-r-plus", "command-r", "embed-english-v3.0"
            ],
            LLMProvider.MISTRAL: [
                "mistral-large-latest", "mistral-medium", "mistral-embed"
            ],
            LLMProvider.GROQ: [
                "llama-3.3-70b-versatile", "mixtral-8x7b-32768", "gemma2-9b-it"
            ],
            LLMProvider.DEEPSEEK: [
                "deepseek-chat", "deepseek-coder"
            ],
            LLMProvider.OLLAMA: [],
            LLMProvider.LMSTUDIO: [],
            LLMProvider.LLAMACPP: [],
            LLMProvider.OPENAI_COMPATIBLE: []
        }

        models = provider_models.get(self.config.provider, [])
        logger.trace(f"Found {len(models)} supported models")
        return models