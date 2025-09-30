from pydantic import BaseModel

class SourceCode(BaseModel):
    url: str
    language: str
    description: str
    created_at: str
    updated_at: str
