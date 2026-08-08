from typing import List, Literal, Optional, Union

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


class ModuleSelectionArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    module_ids: List[str] = Field(
        min_length=1,
        description=(
            "Complete module serial numbers, preserving the requested order."
        ),
    )

    @field_validator("module_ids")
    @classmethod
    def validate_module_ids(cls, module_ids: List[str]) -> List[str]:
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


class ModuleFilterCondition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: str = Field(
        min_length=1,
        description=(
            "Exact CSV column name or one of the derived fields "
            "ASIC_MF_EDGE_HV_MEAN, ASIC_MF_EDGE_HV_DIFFERENCE, "
            "ASIC_MF_EDGE_LV_MEAN, ASIC_MF_EDGE_LV_DIFFERENCE, or "
            "LOADING_STATUS."
        ),
    )
    operator: Literal[
        "eq",
        "ne",
        "lt",
        "le",
        "gt",
        "ge",
        "between",
        "contains",
        "is_missing",
        "is_not_missing",
    ] = Field(
        description=(
            "Comparison operator. between is inclusive and uses value as "
            "the lower bound and upper_value as the upper bound."
        )
    )
    value: Optional[Union[str, float, bool]] = Field(
        default=None,
        description=(
            "Comparison value. Omit only for is_missing or is_not_missing."
        ),
    )
    upper_value: Optional[Union[str, float]] = Field(
        default=None,
        description="Inclusive upper bound used only by between.",
    )

    @field_validator("field")
    @classmethod
    def normalize_field(cls, field: str) -> str:
        return field.strip().upper()

    @model_validator(mode="after")
    def validate_values(self):
        if self.operator in {"is_missing", "is_not_missing"}:
            if self.value is not None or self.upper_value is not None:
                raise ValueError(
                    f"{self.operator} does not accept comparison values"
                )
            return self

        if self.value is None:
            raise ValueError(f"{self.operator} requires value")

        if self.operator == "between":
            if self.upper_value is None:
                raise ValueError("between requires upper_value")
        elif self.upper_value is not None:
            raise ValueError(
                "upper_value is accepted only when operator is between"
            )

        return self


class SelectModulesArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selection_type: Literal[
        "serial_numbers",
        "serial_number_range",
        "all",
        "conditions",
    ] = Field(
        description=(
            "serial_numbers selects one or more exact SNs; "
            "serial_number_range selects an inclusive range of trailing SN "
            "numbers; all selects every module; conditions filters fields."
        )
    )
    module_ids: List[str] = Field(
        default_factory=list,
        description=(
            "Exact complete serial numbers used only by serial_numbers."
        ),
    )
    start_suffix: Optional[int] = Field(
        default=None,
        ge=0,
        description=(
            "Inclusive trailing SN number used only by serial_number_range."
        ),
    )
    end_suffix: Optional[int] = Field(
        default=None,
        ge=0,
        description=(
            "Inclusive trailing SN number used only by serial_number_range. "
            "For a single suffix, it may be omitted and defaults to "
            "start_suffix."
        ),
    )
    conditions: List[ModuleFilterCondition] = Field(
        default_factory=list,
        description="Field conditions used only by conditions selection.",
    )
    condition_match: Literal["all", "any"] = Field(
        default="all",
        description=(
            "all applies logical AND; any applies logical OR to conditions."
        ),
    )

    @field_validator("module_ids")
    @classmethod
    def validate_module_ids(cls, module_ids: List[str]) -> List[str]:
        normalized = [module_id.strip() for module_id in module_ids]

        if any(not module_id for module_id in normalized):
            raise ValueError("module_ids cannot contain empty values")

        if len(normalized) != len(set(normalized)):
            raise ValueError("module_ids cannot contain duplicate values")

        return normalized

    @model_validator(mode="after")
    def validate_selection(self):
        if self.selection_type == "serial_numbers":
            if not self.module_ids:
                raise ValueError("serial_numbers requires module_ids")
            if (
                self.start_suffix is not None
                or self.end_suffix is not None
                or self.conditions
            ):
                raise ValueError(
                    "serial_numbers accepts only module_ids"
                )
            return self

        if self.selection_type == "serial_number_range":
            if self.start_suffix is None:
                raise ValueError(
                    "serial_number_range requires start_suffix"
                )
            if self.end_suffix is None:
                self.end_suffix = self.start_suffix
            if self.start_suffix > self.end_suffix:
                raise ValueError(
                    "start_suffix cannot be greater than end_suffix"
                )
            if self.module_ids or self.conditions:
                raise ValueError(
                    "serial_number_range accepts only suffix bounds"
                )
            return self

        if self.selection_type == "all":
            if (
                self.module_ids
                or self.start_suffix is not None
                or self.end_suffix is not None
                or self.conditions
            ):
                raise ValueError("all does not accept selection criteria")
            return self

        if not self.conditions:
            raise ValueError("conditions selection requires conditions")
        if (
            self.module_ids
            or self.start_suffix is not None
            or self.end_suffix is not None
        ):
            raise ValueError("conditions accepts only field conditions")

        return self
