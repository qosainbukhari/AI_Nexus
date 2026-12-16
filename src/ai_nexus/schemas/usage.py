from pydantic import BaseModel


class UsageSummary(BaseModel):
    total_requests: int
    successful_requests: int
    failed_requests: int
    input_tokens: int
    output_tokens: int
