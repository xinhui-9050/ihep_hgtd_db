from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ModuleSelectionArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    module_ids: list[str] = Field(
        min_length=1,
        description=(
            "Complete module serial numbers, preserving the requested order."
        ),
    )

    @field_validator("module_ids")
    @classmethod
    def validate_module_ids(cls, module_ids: list[str]) -> list[str]:
        normalized = [module_id.strip() for module_id in module_ids]

        if any(not module_id for module_id in normalized):
            raise ValueError("module_ids cannot contain empty values")

        if len(normalized) != len(set(normalized)):
            raise ValueError("module_ids cannot contain duplicate values")

        return normalized


class GetModuleDataArguments(ModuleSelectionArguments):
    pass


class GetStatisticsArguments(ModuleSelectionArguments):
    statistics_type: Literal[
        "dimension_summary",
        "asic_mf_edge_metrics",
    ] = Field(
        default="dimension_summary",
        description=(
            "dimension_summary returns length and width statistics; "
            "asic_mf_edge_metrics returns HV and LV edge metrics."
        ),
    )


class CreatePlotArguments(ModuleSelectionArguments):
    plot_type: Literal[
        "module_dimensions",
        "dimension_histograms",
        "asic_mf_edge",
    ] = Field(
        description=(
            "module_dimensions plots each module's length and width; "
            "dimension_histograms plots length and width histograms; "
            "asic_mf_edge plots ASIC MF Edge values and derived metrics."
        )
    )
    bins: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Histogram bin count; used only for dimension_histograms.",
    )
