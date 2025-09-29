"""Base abstract tool class for agent tools."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Type, get_type_hints
from enum import Enum
import inspect
import json


class ToolParameterType(Enum):
    """Supported parameter types for tools."""
    STRING = "string"
    INTEGER = "integer"
    NUMBER = "number"
    BOOLEAN = "boolean"
    ARRAY = "array"
    OBJECT = "object"


@dataclass
class ToolParameter:
    """Definition of a tool parameter."""
    name: str
    type: ToolParameterType
    description: str
    required: bool = True
    default: Any = None
    enum: Optional[list] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    min_length: Optional[int] = None
    max_length: Optional[int] = None


@dataclass
class ToolResult:
    """Result returned by a tool execution."""
    success: bool
    data: Any = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert result to dictionary."""
        return {
            "success": self.success,
            "data": self.data,
            "error": self.error,
            "metadata": self.metadata
        }


class Tool(ABC):
    """Abstract base class for all tools."""

    def __init__(self, name: Optional[str] = None, description: Optional[str] = None):
        """
        Initialize tool.

        Args:
            name: Tool name (defaults to class name)
            description: Tool description (defaults to class docstring)
        """
        self._name = name or self.__class__.__name__
        self._description = description or (self.__class__.__doc__ or "").strip()
        self._parameters = self._build_parameters()

    @property
    def name(self) -> str:
        """Get tool name."""
        return self._name

    @property
    def description(self) -> str:
        """Get tool description."""
        return self._description

    @property
    def parameters(self) -> Dict[str, ToolParameter]:
        """Get tool parameters."""
        return self._parameters

    def _build_parameters(self) -> Dict[str, ToolParameter]:
        """
        Build parameter definitions from execute method signature.

        Override this method to provide custom parameter definitions.
        """
        params = {}
        sig = inspect.signature(self.execute)
        hints = get_type_hints(self.execute)

        for param_name, param in sig.parameters.items():
            if param_name == 'self':
                continue

            param_type = hints.get(param_name, Any)
            required = param.default == inspect.Parameter.empty
            default = None if required else param.default

            # Map Python types to ToolParameterType
            if param_type == str:
                type_enum = ToolParameterType.STRING
            elif param_type == int:
                type_enum = ToolParameterType.INTEGER
            elif param_type == float:
                type_enum = ToolParameterType.NUMBER
            elif param_type == bool:
                type_enum = ToolParameterType.BOOLEAN
            elif param_type == list:
                type_enum = ToolParameterType.ARRAY
            elif param_type == dict:
                type_enum = ToolParameterType.OBJECT
            else:
                type_enum = ToolParameterType.OBJECT

            params[param_name] = ToolParameter(
                name=param_name,
                type=type_enum,
                description=f"Parameter {param_name}",
                required=required,
                default=default
            )

        return params

    @abstractmethod
    async def execute(self, **kwargs) -> ToolResult:
        """
        Execute the tool with given parameters.

        Args:
            **kwargs: Tool-specific parameters

        Returns:
            ToolResult containing execution outcome
        """
        pass

    def validate_parameters(self, **kwargs) -> tuple[bool, Optional[str]]:
        """
        Validate provided parameters against tool schema.

        Args:
            **kwargs: Parameters to validate

        Returns:
            Tuple of (is_valid, error_message)
        """
        # Check required parameters
        for param_name, param_def in self.parameters.items():
            if param_def.required and param_name not in kwargs:
                return False, f"Required parameter '{param_name}' is missing"

        # Validate parameter types and constraints
        for param_name, value in kwargs.items():
            if param_name not in self.parameters:
                continue  # Allow extra parameters

            param_def = self.parameters[param_name]

            # Type validation
            if not self._validate_type(value, param_def.type):
                return False, f"Parameter '{param_name}' has invalid type"

            # Enum validation
            if param_def.enum and value not in param_def.enum:
                return False, f"Parameter '{param_name}' must be one of {param_def.enum}"

            # Range validation for numbers
            if param_def.type in [ToolParameterType.INTEGER, ToolParameterType.NUMBER]:
                if param_def.min_value is not None and value < param_def.min_value:
                    return False, f"Parameter '{param_name}' must be >= {param_def.min_value}"
                if param_def.max_value is not None and value > param_def.max_value:
                    return False, f"Parameter '{param_name}' must be <= {param_def.max_value}"

            # Length validation for strings and arrays
            if param_def.type in [ToolParameterType.STRING, ToolParameterType.ARRAY]:
                length = len(value)
                if param_def.min_length is not None and length < param_def.min_length:
                    return False, f"Parameter '{param_name}' must have length >= {param_def.min_length}"
                if param_def.max_length is not None and length > param_def.max_length:
                    return False, f"Parameter '{param_name}' must have length <= {param_def.max_length}"

        return True, None

    def _validate_type(self, value: Any, expected_type: ToolParameterType) -> bool:
        """Validate value matches expected type."""
        type_checks = {
            ToolParameterType.STRING: lambda v: isinstance(v, str),
            ToolParameterType.INTEGER: lambda v: isinstance(v, int) and not isinstance(v, bool),
            ToolParameterType.NUMBER: lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
            ToolParameterType.BOOLEAN: lambda v: isinstance(v, bool),
            ToolParameterType.ARRAY: lambda v: isinstance(v, list),
            ToolParameterType.OBJECT: lambda v: isinstance(v, dict),
        }

        check_fn = type_checks.get(expected_type, lambda v: True)
        return check_fn(value)

    async def run(self, **kwargs) -> ToolResult:
        """
        Run tool with parameter validation.

        Args:
            **kwargs: Tool parameters

        Returns:
            ToolResult from execution
        """
        # Validate parameters
        is_valid, error = self.validate_parameters(**kwargs)
        if not is_valid:
            return ToolResult(success=False, error=error)

        # Execute tool
        try:
            return await self.execute(**kwargs)
        except Exception as e:
            return ToolResult(success=False, error=str(e))

    def get_schema(self) -> Dict[str, Any]:
        """
        Get JSON schema for tool parameters.

        Returns:
            JSON schema compatible with OpenAI function calling
        """
        properties = {}
        required = []

        for param_name, param_def in self.parameters.items():
            prop = {
                "type": param_def.type.value,
                "description": param_def.description
            }

            # Arrays require items schema
            if param_def.type == ToolParameterType.ARRAY:
                prop["items"] = {"type": "string"}  # Default to string items

            if param_def.enum:
                prop["enum"] = param_def.enum
            if param_def.min_value is not None:
                prop["minimum"] = param_def.min_value
            if param_def.max_value is not None:
                prop["maximum"] = param_def.max_value
            if param_def.min_length is not None:
                prop["minLength"] = param_def.min_length
            if param_def.max_length is not None:
                prop["maxLength"] = param_def.max_length

            properties[param_name] = prop

            if param_def.required:
                required.append(param_name)

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required
                }
            }
        }

    def __repr__(self) -> str:
        """String representation."""
        return f"{self.__class__.__name__}(name='{self.name}')"