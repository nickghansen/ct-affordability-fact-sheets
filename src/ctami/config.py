"""Schemas for the files in config/. Unknown or missing fields are errors."""

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "config"
UNVERIFIED = "UNVERIFIED"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Source(Strict):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    publisher: str
    title: str
    url: str
    check_url: str = ""  # page a person can open; may use {geoid} and {oews_area}
    access: Literal["api", "download", "manual"]
    vintage: str
    geography: Literal["town", "planning_region", "hud_area", "oews_area", "state"]
    license_note: str
    citation_text: str
    notes: str = ""


class Metric(Strict):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    label: str
    source_ids: list[str] = Field(min_length=1)
    formula: str
    function: str
    unit: str
    rounding: str
    display_format: str
    suppression_rule: str | None = None
    plausible_range: tuple[Decimal, Decimal]


class Occupation(Strict):
    soc_code: str = Field(pattern=r"^\d{2}-\d{4}$")
    label: str


class Constant(Strict):
    """A statewide number read off an official page, with enough to re-find it."""

    label: str
    published_value: Decimal
    published_per: Literal["hour", "month", "year"]
    applies_to: str
    publisher: str
    page_title: str
    citation_url: str = Field(pattern=r"^https://")
    where_on_page: str
    quote: str = Field(min_length=1)
    second_url: str
    second_quote: str
    archived_url: str = Field(pattern=r"^https://web\.archive\.org/web/\d{14}/https?://")
    second_archived_url: str
    effective_date: date | Literal["UNVERIFIED"]
    accessed_on: date
    entered_by: str = Field(min_length=1)
    confirmed_by: str = Field(min_length=1)

    @property
    def unverified_fields(self) -> list[str]:
        return [name for name, value in self if value == UNVERIFIED]


class Ladder(Strict):
    method: Literal["published_50_limit_doubled", "four_person_median_x_factor"]
    one_person_factor: Decimal
    first_pct: int
    last_pct: int
    step_pct: int = Field(gt=0)
    round_to_dollars: int = Field(gt=0)


class Sales(Strict):
    year_pairs: list[tuple[int, int]] = Field(min_length=1)
    min_sales: int = Field(gt=0)
    residential_types: list[str]
    keep_non_use_codes: list[str]
    non_use_codes: dict[str, str]


class Branding(Strict):
    org_name: str
    copyright_line: str
    call_to_action: str
    call_to_action_detail: str
    call_to_action_url: str
    logos: list[str]


class Build(Strict):
    flyer_year: int
    pdf_date: date
    flyer_towns: list[str] = Field(min_length=1)
    snapshots: dict[str, str]
    ladder: Ladder
    hours_per_year: Decimal
    affordable_share_of_income: Decimal
    branding: Branding
    sales: Sales
    acs_max_cv: Decimal
    acs_caution_moe: Decimal
    acs_max_moe: Decimal


class SourcesFile(Strict):
    sources: list[Source]

    @field_validator("sources")
    @classmethod
    def ids_are_unique(cls, sources: list[Source]) -> list[Source]:
        ids = [source.id for source in sources]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate source id")
        return sources


class MetricsFile(Strict):
    metrics: list[Metric]
    state_metrics: list[Metric]


class OccupationsFile(Strict):
    occupations: list[Occupation]


class ConstantsFile(Strict):
    constants: dict[str, Constant]


class Config(Strict):
    build: Build
    sources: list[Source]
    metrics: list[Metric]
    state_metrics: list[Metric]
    occupations: list[Occupation]
    constants: dict[str, Constant]


def load_config(config_dir: Path = CONFIG_DIR) -> Config:
    """Read and check every config file. Raises if anything is malformed."""

    def read(name: str) -> dict:
        return yaml.safe_load((config_dir / name).read_text(encoding="utf-8"))

    build = Build.model_validate(read("build.yaml"))
    metrics = MetricsFile.model_validate(read("metrics.yaml"))
    config = Config(
        build=build,
        sources=SourcesFile.model_validate(read("sources.yaml")).sources,
        metrics=metrics.metrics,
        state_metrics=metrics.state_metrics,
        occupations=OccupationsFile.model_validate(read("occupations.yaml")).occupations,
        constants=ConstantsFile.model_validate(
            read(f"constants_{build.flyer_year}.yaml")
        ).constants,
    )
    known = {source.id for source in config.sources}
    for metric in config.metrics + config.state_metrics:
        unknown = sorted(set(metric.source_ids) - known)
        if unknown:
            raise ValueError(f"metric {metric.id} cites unregistered sources: {unknown}")
    return config
