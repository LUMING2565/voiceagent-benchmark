"""Validation at the persistence boundary."""
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator, model_validator


class ToolCall(BaseModel):
    name: Literal["query_order", "cancel_order"]
    arguments: dict[str, Any]


class MockTurn(BaseModel):
    intent: str = ""
    response: str = ""
    tool: Literal["query_order", "cancel_order"] | None = None
    args: dict[str, Any] = Field(default_factory=dict)
    calls: list[ToolCall] = Field(default_factory=list, max_length=6)

    @model_validator(mode="after")
    def no_conflicting_calls(self):
        if self.tool and self.calls:
            raise ValueError("mock.tool 与 mock.calls 不能同时填写")
        return self


class Turn(BaseModel):
    user: str = Field(min_length=1, max_length=4000)
    expected_intent: str = Field(min_length=1, max_length=100)
    expected_tool: Literal["query_order", "cancel_order"] | None = None
    expected_args: dict[str, Any] = Field(default_factory=dict)
    expected_calls: list[ToolCall] = Field(default_factory=list, max_length=6)
    expected_response_contains: list[str] = Field(default_factory=list)
    context_args: dict[str, Any] = Field(default_factory=dict)
    expected_recovery: bool = False
    mock: MockTurn = Field(default_factory=MockTurn)

    @model_validator(mode="after")
    def coherent_checks(self):
        if self.expected_calls and (self.expected_tool or self.expected_args):
            raise ValueError("expected_calls 不能与 expected_tool / expected_args 同时填写")
        if any(not text.strip() for text in self.expected_response_contains):
            raise ValueError("响应关键词不能为空")
        if self.expected_recovery and not self.expected_response_contains:
            raise ValueError("失败恢复场景必须指定响应关键词")
        return self


class Scenario(BaseModel):
    id: int | None = None
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(default="自定义", max_length=80)
    description: str = Field(default="", max_length=2000)
    turns: list[Turn] = Field(min_length=1, max_length=30)

    @field_validator("name")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("名称不能为空")
        return value.strip()


class Config(BaseModel):
    id: int | None = None
    name: str = Field(min_length=1, max_length=120)
    provider: Literal["mock", "openai"] = "mock"
    model: str = Field(default="", max_length=200)
    base_url: str = Field(default="", max_length=500)

