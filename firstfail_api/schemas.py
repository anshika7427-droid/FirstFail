"""Separate request types prevent current outcomes from reaching the planner."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Slug = Annotated[str, StringConstraints(strict=True, min_length=1, max_length=64,
                                      pattern=r'^[a-z0-9][a-z0-9_-]*$')]
Name = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1,
                                      max_length=240, pattern=r'^[^\x00-\x1f\x7f]+$')]
Positive = Annotated[int, Field(strict=True, ge=1, le=2147483647)]
Mode = Literal['any', 'change']


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')


class ProjectIn(Strict):
    slug: Slug = Field(examples=['shop'])


class PlanIn(Strict):
    cycle: Positive = Field(examples=[6])
    mode: Mode = 'any'
    tests: list[Name] = Field(min_length=1, max_length=500,
                              examples=[['checkout', 'login', 'search', 'profile', 'new_feature']])

    @field_validator('tests')
    @classmethod
    def unique(cls, value):
        if len(set(value)) != len(value):
            raise ValueError('Supply each test name once.')
        return value


class Execution(Strict):
    name: Name
    duration_ms: Positive
    verdict: Annotated[int, Field(strict=True, ge=0, le=1, description='0 = pass, 1 = failure')]


class ResultsIn(Strict):
    results: list[Execution] = Field(min_length=1, max_length=500, examples=[[
        {'name': 'checkout', 'duration_ms': 4, 'verdict': 1},
        {'name': 'login', 'duration_ms': 2, 'verdict': 0},
        {'name': 'search', 'duration_ms': 3, 'verdict': 1},
        {'name': 'profile', 'duration_ms': 5, 'verdict': 0},
        {'name': 'new_feature', 'duration_ms': 6, 'verdict': 0}]])

    @field_validator('results')
    @classmethod
    def unique(cls, value):
        if len({row.name for row in value}) != len(value):
            raise ValueError('Only one result per test is allowed.')
        return value


class Item(BaseModel):
    position: int
    name: str
    previous: Literal['pass', 'fail', 'unknown']
    runs: int
    failures: int
    estimated_ms: int | None
    priority: float | None


class PlanOut(BaseModel):
    project: str
    cycle: int
    mode: Mode
    strategy: str
    queue: list[Item]


class Wait(BaseModel):
    total_ms: int
    first_test: str | None
    position: int | None
    elapsed_ms: int | None
    runtime_pct: float | None


class Summary(BaseModel):
    project: str
    cycle: int
    status: Literal['planned', 'completed', 'cancelled']
    modes: list[Mode]


class Detail(Summary):
    plans: dict[Mode, list[Item]]
    results: list[Execution]
    replay: dict[Mode, Wait]
