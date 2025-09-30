from typing import Optional
from pydantic import BaseModel, Field, field_validator

class Dataset(BaseModel):
    """Dataset reference extracted from academic papers."""
    name: str = Field(description="The common name or colloquial name of the dataset")
    description: str = Field(description="A description of the content and purpose of the dataset")
    url: Optional[str] = Field(default=None, description="The URL of the dataset, if available")
    license: Optional[str] = Field(default=None, description="The dataset license, if known")
    labeled: Optional[bool] = Field(default=None, description="Whether the dataset is labeled")

    @field_validator('labeled', mode='before')
    @classmethod
    def validate_labeled(cls, v):
        """Convert empty strings to None for optional boolean field."""
        if v == '' or v is None:
            return None
        if isinstance(v, bool):
            return v
        if isinstance(v, str):
            v_lower = v.lower().strip()
            if v_lower in ('true', 'yes', '1'):
                return True
            if v_lower in ('false', 'no', '0'):
                return False
            return None
        return v
