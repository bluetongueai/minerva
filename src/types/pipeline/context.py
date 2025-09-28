from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional
from datetime import datetime
import uuid


@dataclass
class PipelineContext:
    """Context passed through pipeline stages containing metadata and state."""

    pipeline_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    metadata: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    stage_outputs: Dict[str, Any] = field(default_factory=dict)
    start_time: datetime = field(default_factory=datetime.now)

    def add_error(self, stage_name: str, error: str) -> None:
        """Add an error to the context."""
        self.errors.append(f"[{stage_name}] {error}")

    def add_warning(self, stage_name: str, warning: str) -> None:
        """Add a warning to the context."""
        self.warnings.append(f"[{stage_name}] {warning}")

    def set_stage_output(self, stage_name: str, output: Any) -> None:
        """Store output from a stage for later access."""
        self.stage_outputs[stage_name] = output

    def get_stage_output(self, stage_name: str) -> Optional[Any]:
        """Retrieve output from a previous stage."""
        return self.stage_outputs.get(stage_name)
