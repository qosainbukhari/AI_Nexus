from pydantic import BaseModel, ConfigDict, Field


class CompletionRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=8000)
    system_prompt: str | None = Field(default=None, max_length=2000)

    model_config = ConfigDict(extra="forbid")


class CompletionResponse(BaseModel):
    content: str
    model: str
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int
