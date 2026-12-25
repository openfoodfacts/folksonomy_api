import math
from decimal import Decimal

import pytest
from pydantic import ValidationError

from folksonomy.models import (
    ApplicabilitySpec,
    BooleanValuesSpec,
    DisplayRange,
    InputWidgetConfig,
    KnowledgePanel,
    KnowledgePanelConfig,
    KnowledgePanelElement,
    KnowledgePanelTableColumn,
    KnowledgePanelTableElement,
    KnowledgePanelTableRow,
    KnowledgePanelTableValue,
    KnowledgePanelTextElement,
    KnowledgePanelTitleElement,
    NumericPreset,
    PermittedValue,
    ProductTag,
    PropertyDocumentation,
    PropertyExample,
    PropertyReferences,
    PropertyRenameRequest,
    PropertySummary,
    UnitSpec,
    ValueConstraints,
    VisualRef,
    _fits_decimal_places,
)


def _base_doc(**overrides) -> dict:
    """Build a minimal valid PropertyDocumentation payload for unit tests."""
    payload = {
        "key": "organic",
        "name": {"en": "Organic", "fr": "Biologique"},
        "description": {"en": "Indicates organic certification."},
        "why_contribute": {"en": "Helps shoppers filter organic products."},
        "references": {
            "open_food_facts_wiki": "https://wiki.openfoodfacts.org/Folksonomy/Property/organic"
        },
        "value_type": "boolean",
        "input_widget": {"type": "toggle", "variant": "switch"},
    }
    payload.update(overrides)
    return payload


# ---------------------------------------------------------------------------
# Valid property models across all five supported value_types
# ---------------------------------------------------------------------------


def test_valid_boolean_property_applies_default_values():
    doc = PropertyDocumentation(**_base_doc())
    assert doc.schema_version == 1
    assert isinstance(doc.boolean_values, BooleanValuesSpec)
    assert doc.boolean_values.true_value == "yes"
    assert doc.boolean_values.false_value == "no"
    assert doc.boolean_values.true_label == {"en": "Yes"}
    assert doc.boolean_values.false_label == {"en": "No"}
    assert doc.boolean_values.true_icon == "✅"
    assert doc.boolean_values.false_icon == "❌"
    assert doc.references.wikidata_url is None


def test_valid_string_property_with_constraints():
    doc = PropertyDocumentation(
        **_base_doc(
            key="manufacturer:reference_number",
            name={"en": "Manufacturer Reference"},
            value_type="string",
            constraints=ValueConstraints(
                min_length=2,
                max_length=32,
                pattern=r"^[A-Z0-9-]+$",
            ),
            input_widget=InputWidgetConfig(
                type="text",
                variant="input",
                placeholder={"en": "e.g. A123-4"},
            ),
        )
    )
    assert doc.value_type == "string"
    assert doc.boolean_values is None
    assert doc.constraints is not None
    assert doc.constraints.pattern == r"^[A-Z0-9-]+$"


def test_valid_enum_single_and_multiselect_properties():
    single = PropertyDocumentation(
        **_base_doc(
            key="maturity_level",
            name={"en": "Maturity Level"},
            value_type="enum",
            permitted_values=[
                PermittedValue(value="unripe", label={"en": "Unripe"}),
                PermittedValue(value="ripe", label={"en": "Ripe"}, icon="🍌"),
            ],
            input_widget=InputWidgetConfig(type="select", variant="dropdown"),
        )
    )
    assert single.allow_multiple is False
    assert single.multiple_separator is None

    multi = PropertyDocumentation(
        **_base_doc(
            key="packaging:material",
            name={"en": "Packaging Material"},
            value_type="enum",
            allow_multiple=True,
            permitted_values=[
                PermittedValue(value="plastic", label={"en": "Plastic"}),
                PermittedValue(value="glass", label={"en": "Glass"}),
            ],
            input_widget=InputWidgetConfig(type="multiselect", variant="checkbox"),
        )
    )
    assert multi.allow_multiple is True
    assert multi.multiple_separator == ","

    custom_sep = PropertyDocumentation(
        **_base_doc(
            key="packaging:material_custom",
            name={"en": "Packaging Material"},
            value_type="enum",
            allow_multiple=True,
            multiple_separator=";",
            permitted_values=[
                PermittedValue(value="plastic,ldpe", label={"en": "Plastic (LDPE)"}),
                PermittedValue(value="glass", label={"en": "Glass"}),
            ],
            input_widget=InputWidgetConfig(type="multiselect", variant="chips"),
        )
    )
    assert custom_sep.multiple_separator == ";"


def test_valid_integer_property_with_logarithmic_slider_and_display_ranges():
    doc = PropertyDocumentation(
        **_base_doc(
            key="scoville_scale",
            name={"en": "Scoville Scale", "fr": "Échelle de Scoville"},
            icon="🌶️",
            references=PropertyReferences(
                open_food_facts_wiki="https://wiki.openfoodfacts.org/Folksonomy/Property/scoville_scale",
                wikidata_property="P2658",
            ),
            value_type="integer",
            unit=UnitSpec(symbol="SHU", name={"en": "Scoville Heat Units"}),
            constraints=ValueConstraints(min_value=0),
            display_ranges=[
                DisplayRange(min=0, max=100, label={"en": "Mild"}, icon="🫑"),
                DisplayRange(min=1000, max=10000, label={"en": "Medium"}, icon="🌶️"),
                DisplayRange(min=100000, max=None, label={"en": "Very hot"}, icon="🔥"),
            ],
            examples=[PropertyExample(value="2500", description={"en": "Jalapeño"})],
            input_widget=InputWidgetConfig(
                type="slider",
                variant="logarithmic",
                ui_min=1,
                ui_max=100000,
                allow_custom=True,
            ),
            applicability=ApplicabilitySpec(
                projects=["openfoodfacts"],
                categories=["en:spices", "zh-hant:chili-sauces", "en:100-pure-chili"],
            ),
            knowledge_panel=KnowledgePanelConfig(
                level="info", display_type="value_with_scale"
            ),
        )
    )
    assert doc.references.wikidata_url == "https://www.wikidata.org/wiki/Property:P2658"
    assert doc.constraints is not None and doc.constraints.min_value == 0
    assert doc.input_widget.ui_min == 1


def test_valid_integer_chips_and_decimal_properties():
    ram = PropertyDocumentation(
        **_base_doc(
            key="consumer_electronics:ram_memory:capacity:gb",
            name={"en": "RAM Capacity"},
            icon="off:ram-memory",
            references=PropertyReferences(
                open_food_facts_wiki="https://wiki.openfoodfacts.org/Folksonomy/Property/consumer_electronics:ram_memory:capacity:gb",
                wikidata_property="P13525",
            ),
            value_type="integer",
            unit=UnitSpec(symbol="GB", name={"en": "Gigabytes"}),
            constraints=ValueConstraints(min_value=1),
            numeric_presets=[
                NumericPreset(value=8, label={"en": "8 GB"}, icon="off:ram-8gb"),
                NumericPreset(value=16, label={"en": "16 GB"}, icon="off:ram-16gb"),
            ],
            input_widget=InputWidgetConfig(
                type="number",
                variant="chips",
                ui_min=1,
                ui_max=256,
                ui_step=1,
                allow_custom=True,
            ),
            applicability=ApplicabilitySpec(
                projects=["openproductsfacts"], categories=["en:smartphones"]
            ),
        )
    )
    assert len(ram.numeric_presets) == 2

    sar = PropertyDocumentation(
        **_base_doc(
            key="consumer_electronics:specific_absorption_rate_head:w_kg",
            name={"en": "Head SAR"},
            value_type="decimal",
            unit=UnitSpec(symbol="W/kg", name={"en": "Watts per kilogram"}),
            constraints=ValueConstraints(min_value=0.0, max_value=4.0, decimal_places=2),
            numeric_presets=[
                NumericPreset(value=0.5, label={"en": "0.50 W/kg"}),
                NumericPreset(value=1.23, label={"en": "1.23 W/kg"}),
                NumericPreset(value=1e-2, label={"en": "0.01 W/kg"}),
            ],
            input_widget=InputWidgetConfig(
                type="slider", variant="linear", ui_min=0.0, ui_max=2.0, ui_step=0.01
            ),
        )
    )
    assert sar.value_type == "decimal"


# ---------------------------------------------------------------------------
# Strict schema, widget matrix, and boolean rules
# ---------------------------------------------------------------------------


def test_extra_fields_forbidden():
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        PropertyDocumentation(**_base_doc(unknown_field="oops"))


@pytest.mark.parametrize(
    ("value_type", "extra", "widget"),
    [
        ("boolean", {}, {"type": "slider", "variant": "linear", "ui_min": 0, "ui_max": 1}),
        ("boolean", {}, {"type": "toggle", "variant": "switch", "allow_custom": True}),
        ("integer", {}, {"type": "toggle", "variant": "switch"}),
        ("integer", {}, {"type": "number", "variant": "chips"}),
        ("integer", {}, {"type": "slider", "variant": "logarithmic", "ui_min": 0, "ui_max": 100}),
        (
            "integer",
            {},
            {
                "type": "slider",
                "variant": "logarithmic",
                "ui_min": 1,
                "ui_max": 100,
                "ui_step": 1,
            },
        ),
        ("string", {}, {"type": "select", "variant": "dropdown"}),
        ("string", {}, {"type": "text", "variant": "switch"}),
    ],
)
def test_invalid_widget_value_type_combinations(value_type, extra, widget):
    with pytest.raises(ValidationError):
        PropertyDocumentation(
            **_base_doc(value_type=value_type, input_widget=widget, **extra)
        )


def test_boolean_configuration_validation():
    with pytest.raises(ValidationError, match="boolean_values is only valid"):
        PropertyDocumentation(
            **_base_doc(
                value_type="string",
                boolean_values=BooleanValuesSpec(),
                input_widget={"type": "text", "variant": "input"},
            )
        )

    with pytest.raises(ValidationError, match="distinct"):
        BooleanValuesSpec(true_value="yes", false_value="yes")

    with pytest.raises(ValidationError, match="only support 'boolean_values'"):
        PropertyDocumentation(
            **_base_doc(unit=UnitSpec(symbol="u", name={"en": "Unit"}))
        )


# ---------------------------------------------------------------------------
# Finite numeric values, strict integer checks, and decimal normalization
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("bad_num", [math.nan, math.inf, -math.inf, True, False, "1"])
def test_non_finite_and_invalid_numeric_values_rejected(bad_num):
    with pytest.raises(ValidationError):
        ValueConstraints(min_value=bad_num)
    with pytest.raises(ValidationError):
        ValueConstraints(max_value=bad_num)
    with pytest.raises(ValidationError):
        NumericPreset(value=bad_num, label={"en": "Bad"})
    with pytest.raises(ValidationError):
        DisplayRange(min=bad_num, max=10, label={"en": "Bad"})
    with pytest.raises(ValidationError):
        DisplayRange(min=0, max=bad_num, label={"en": "Bad"})
    with pytest.raises(ValidationError):
        InputWidgetConfig(
            type="number", variant="input", ui_min=bad_num, ui_max=10, ui_step=1
        )
    with pytest.raises(ValidationError):
        InputWidgetConfig(
            type="number", variant="input", ui_min=0, ui_max=10, ui_step=bad_num
        )


@pytest.mark.parametrize("bad_int", [True, False, 2.0, 1.5, "2"])
def test_integer_only_fields_reject_booleans_floats_and_strings(bad_int):
    with pytest.raises(ValidationError):
        ValueConstraints(decimal_places=bad_int)
    with pytest.raises(ValidationError):
        ValueConstraints(min_length=bad_int)
    with pytest.raises(ValidationError):
        ValueConstraints(max_length=bad_int)


def test_schema_version_rejects_boolean():
    with pytest.raises(ValidationError):
        PropertyDocumentation(**_base_doc(schema_version=True))


def test_integer_property_rejects_floats_and_decimal_places():
    base_int = dict(
        value_type="integer",
        input_widget={"type": "number", "variant": "input"},
    )
    with pytest.raises(ValidationError, match="decimal_places"):
        PropertyDocumentation(
            **_base_doc(**base_int, constraints=ValueConstraints(decimal_places=2))
        )
    with pytest.raises(ValidationError, match="must be an integer"):
        PropertyDocumentation(
            **_base_doc(**base_int, constraints=ValueConstraints(min_value=1.0))
        )
    with pytest.raises(ValidationError, match="must be an integer"):
        PropertyDocumentation(
            **_base_doc(
                **base_int,
                numeric_presets=[NumericPreset(value=8.5, label={"en": "8.5"})],
            )
        )
    with pytest.raises(ValidationError, match="must be an integer"):
        PropertyDocumentation(
            **_base_doc(
                **base_int,
                display_ranges=[DisplayRange(min=0.5, max=10, label={"en": "Low"})],
            )
        )
    with pytest.raises(ValidationError, match="must be an integer"):
        PropertyDocumentation(
            **_base_doc(
                value_type="integer",
                input_widget={"type": "number", "variant": "input", "ui_step": 0.5},
            )
        )


def test_decimal_precision_normalizes_trailing_zeros_and_scientific_notation():
    assert _fits_decimal_places(Decimal("1.2300"), 2) is True
    assert _fits_decimal_places(Decimal("1.50"), 2) is True
    assert _fits_decimal_places(Decimal("100.00"), 2) is True
    assert _fits_decimal_places(Decimal("1e-2"), 2) is True
    assert _fits_decimal_places(Decimal("1.5e2"), 2) is True
    assert _fits_decimal_places(Decimal("1.20E+1"), 0) is True
    assert _fits_decimal_places(Decimal("1.23E+1"), 0) is False
    assert _fits_decimal_places(Decimal("1.23E+1"), 1) is True
    assert _fits_decimal_places(Decimal("0.000"), 2) is True
    assert _fits_decimal_places(Decimal("-0.00"), 0) is True
    assert _fits_decimal_places(Decimal("1.234"), 2) is False
    assert _fits_decimal_places(Decimal("1.2e-3"), 2) is False
    # Precision beyond Python's default 28-digit Decimal context must not round away digits.
    beyond_ctx = Decimal("1." + ("0" * 30) + "1")
    beyond_ctx_trailing = Decimal("1." + ("0" * 30) + "100")
    assert _fits_decimal_places(beyond_ctx, 2) is False
    assert _fits_decimal_places(beyond_ctx, 30) is False
    assert _fits_decimal_places(beyond_ctx, 31) is True
    assert _fits_decimal_places(beyond_ctx_trailing, 30) is False
    assert _fits_decimal_places(beyond_ctx_trailing, 31) is True

    # Model-level check with trailing zeros & scientific notation
    doc = PropertyDocumentation(
        **_base_doc(
            key="caffeine_ratio",
            name={"en": "Caffeine Ratio"},
            value_type="decimal",
            constraints=ValueConstraints(min_value=0, decimal_places=2),
            numeric_presets=[
                NumericPreset(value=1.2300, label={"en": "1.23"}),
                NumericPreset(value=1e-2, label={"en": "0.01"}),
                NumericPreset(value=1.5e2, label={"en": "150"}),
            ],
            input_widget=InputWidgetConfig(type="number", variant="chips"),
        )
    )
    assert len(doc.numeric_presets) == 3

    with pytest.raises(ValidationError, match="decimal_places=2"):
        PropertyDocumentation(
            **_base_doc(
                key="caffeine_ratio",
                name={"en": "Caffeine Ratio"},
                value_type="decimal",
                constraints=ValueConstraints(min_value=0, decimal_places=2),
                numeric_presets=[NumericPreset(value=1.2e-3, label={"en": "0.0012"})],
                input_widget=InputWidgetConfig(type="number", variant="chips"),
            )
        )


# ---------------------------------------------------------------------------
# Enum multiple-selection, separator, presets, and display_ranges
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value_type", "extra", "widget"),
    [
        ("boolean", {}, {"type": "toggle", "variant": "switch"}),
        ("integer", {}, {"type": "number", "variant": "input"}),
        ("decimal", {}, {"type": "number", "variant": "input"}),
        ("string", {}, {"type": "text", "variant": "input"}),
    ],
)
def test_allow_multiple_rejected_for_non_enum_types(value_type, extra, widget):
    with pytest.raises(ValidationError, match="only supported for 'enum'"):
        PropertyDocumentation(
            **_base_doc(
                value_type=value_type,
                allow_multiple=True,
                input_widget=widget,
                **extra,
            )
        )


def test_enum_multiple_selection_and_separator_rules():
    enum_values = [
        PermittedValue(value="a", label={"en": "A"}),
        PermittedValue(value="b", label={"en": "B"}),
    ]
    with pytest.raises(ValidationError, match="multiselect"):
        PropertyDocumentation(
            **_base_doc(
                value_type="enum",
                allow_multiple=True,
                permitted_values=enum_values,
                input_widget={"type": "select", "variant": "dropdown"},
            )
        )
    with pytest.raises(ValidationError, match="select"):
        PropertyDocumentation(
            **_base_doc(
                value_type="enum",
                allow_multiple=False,
                permitted_values=enum_values,
                input_widget={"type": "multiselect", "variant": "checkbox"},
            )
        )
    with pytest.raises(ValidationError, match="multiple_separator can only be set"):
        PropertyDocumentation(
            **_base_doc(
                value_type="enum",
                allow_multiple=False,
                multiple_separator=",",
                permitted_values=enum_values,
                input_widget={"type": "select", "variant": "dropdown"},
            )
        )
    with pytest.raises(ValidationError, match="cannot contain multiple_separator"):
        PropertyDocumentation(
            **_base_doc(
                value_type="enum",
                allow_multiple=True,
                multiple_separator=",",
                permitted_values=[PermittedValue(value="a,b", label={"en": "A and B"})],
                input_widget={"type": "multiselect", "variant": "checkbox"},
            )
        )
    # Multi-character separator boundary overlaps must be rejected to prevent ambiguous joins.
    for sep, bad_val in (
        ("--", "a-"),
        ("--", "-b"),
        ("::", "foo:"),
        ("::", ":bar"),
        ("||", "left|"),
        ("||", "|right"),
        ("aba", "xab"),
    ):
        with pytest.raises(ValidationError, match="overlap boundary"):
            PropertyDocumentation(
                **_base_doc(
                    value_type="enum",
                    allow_multiple=True,
                    multiple_separator=sep,
                    permitted_values=[
                        PermittedValue(value=bad_val, label={"en": "Bad"}),
                        PermittedValue(value="ok", label={"en": "OK"}),
                    ],
                    input_widget={"type": "multiselect", "variant": "checkbox"},
                )
            )
    # Ordinary single-character comma selections and non-overlapping multi-character values still pass.
    valid_multi_char = PropertyDocumentation(
        **_base_doc(
            value_type="enum",
            allow_multiple=True,
            multiple_separator="::",
            permitted_values=[
                PermittedValue(value="a:b", label={"en": "A:B"}),
                PermittedValue(value="c:d", label={"en": "C:D"}),
            ],
            examples=[PropertyExample(value="a:b::c:d", description={"en": "Both"})],
            input_widget={"type": "multiselect", "variant": "checkbox"},
        )
    )
    assert valid_multi_char.multiple_separator == "::"
    # Non-self-overlapping multi-character separator must not reject values ending/starting with a partial char.
    valid_non_overlapping = PropertyDocumentation(
        **_base_doc(
            value_type="enum",
            allow_multiple=True,
            multiple_separator="ab",
            permitted_values=[
                PermittedValue(value="data", label={"en": "Data"}),
                PermittedValue(value="other", label={"en": "Other"}),
            ],
            examples=[PropertyExample(value="dataabother", description={"en": "Both"})],
            input_widget={"type": "multiselect", "variant": "checkbox"},
        )
    )
    assert valid_non_overlapping.multiple_separator == "ab"
    valid_comma = PropertyDocumentation(
        **_base_doc(
            value_type="enum",
            allow_multiple=True,
            multiple_separator=",",
            permitted_values=[
                PermittedValue(value="a", label={"en": "A"}),
                PermittedValue(value="b", label={"en": "B"}),
            ],
            examples=[PropertyExample(value="a,b", description={"en": "Both"})],
            input_widget={"type": "multiselect", "variant": "checkbox"},
        )
    )
    assert valid_comma.multiple_separator == ","
    with pytest.raises(ValidationError, match="duplicate values"):
        PropertyDocumentation(
            **_base_doc(
                value_type="enum",
                permitted_values=[
                    PermittedValue(value="a", label={"en": "A1"}),
                    PermittedValue(value="a", label={"en": "A2"}),
                ],
                input_widget={"type": "select", "variant": "dropdown"},
            )
        )


def test_numeric_presets_constraints_and_widget_bounds():
    with pytest.raises(ValidationError, match="duplicate values"):
        PropertyDocumentation(
            **_base_doc(
                value_type="integer",
                numeric_presets=[
                    NumericPreset(value=8, label={"en": "8"}),
                    NumericPreset(value=8, label={"en": "8 again"}),
                ],
                input_widget={"type": "number", "variant": "chips"},
            )
        )
    with pytest.raises(ValidationError, match="below constraints.min_value"):
        PropertyDocumentation(
            **_base_doc(
                value_type="integer",
                constraints=ValueConstraints(min_value=4),
                numeric_presets=[NumericPreset(value=2, label={"en": "2"})],
                input_widget={"type": "number", "variant": "chips"},
            )
        )
    with pytest.raises(ValidationError, match="ui_min cannot be less than"):
        PropertyDocumentation(
            **_base_doc(
                value_type="integer",
                constraints=ValueConstraints(min_value=1),
                input_widget={"type": "number", "variant": "input", "ui_min": 0},
            )
        )
    with pytest.raises(ValidationError, match="ui_max cannot exceed"):
        PropertyDocumentation(
            **_base_doc(
                value_type="integer",
                constraints=ValueConstraints(max_value=100),
                input_widget={"type": "number", "variant": "input", "ui_max": 200},
            )
        )


def test_display_range_ordering_overlaps_gaps_and_bounds():
    # Touching half-open [0, 100) and [100, 1000) and gap to [2000, +inf) are valid
    valid = PropertyDocumentation(
        **_base_doc(
            value_type="integer",
            constraints=ValueConstraints(min_value=0),
            display_ranges=[
                DisplayRange(min=0, max=100, label={"en": "Low"}),
                DisplayRange(min=100, max=1000, label={"en": "Mid"}),
                DisplayRange(min=2000, max=None, label={"en": "High"}),
            ],
            input_widget={"type": "number", "variant": "input"},
        )
    )
    assert len(valid.display_ranges) == 3

    # Overlapping ranges rejected
    with pytest.raises(ValidationError, match="non-overlapping"):
        PropertyDocumentation(
            **_base_doc(
                value_type="integer",
                display_ranges=[
                    DisplayRange(min=0, max=100, label={"en": "Low"}),
                    DisplayRange(min=50, max=200, label={"en": "Mid"}),
                ],
                input_widget={"type": "number", "variant": "input"},
            )
        )

    # Unordered ranges rejected
    with pytest.raises(ValidationError, match="non-overlapping"):
        PropertyDocumentation(
            **_base_doc(
                value_type="integer",
                display_ranges=[
                    DisplayRange(min=100, max=200, label={"en": "Mid"}),
                    DisplayRange(min=0, max=50, label={"en": "Low"}),
                ],
                input_widget={"type": "number", "variant": "input"},
            )
        )

    # Middle unbounded tails rejected
    with pytest.raises(ValidationError, match="only the last display_range"):
        PropertyDocumentation(
            **_base_doc(
                value_type="integer",
                display_ranges=[
                    DisplayRange(min=0, max=None, label={"en": "Open"}),
                    DisplayRange(min=100, max=200, label={"en": "Next"}),
                ],
                input_widget={"type": "number", "variant": "input"},
            )
        )

    # Range outside constraints rejected
    with pytest.raises(ValidationError, match="cannot be below constraints.min_value"):
        PropertyDocumentation(
            **_base_doc(
                value_type="integer",
                constraints=ValueConstraints(min_value=10),
                display_ranges=[DisplayRange(min=0, max=50, label={"en": "Too low"})],
                input_widget={"type": "number", "variant": "input"},
            )
        )


# ---------------------------------------------------------------------------
# Keys, localization, references, summary, and PR #317 Knowledge Panel models
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_key",
    ["", "Color", "invalid key", "foo..bar", "foo:", "con", "consumer_electronics:aux:gb"],
)
def test_invalid_property_keys_rejected(bad_key):
    with pytest.raises(ValidationError):
        PropertyDocumentation(**_base_doc(key=bad_key))


def test_localization_and_reference_validation():
    with pytest.raises(ValidationError, match="English"):
        PropertyDocumentation(**_base_doc(name={"fr": "Biologique"}))

    with pytest.raises(ValidationError, match="wikidata_property"):
        PropertyReferences(
            open_food_facts_wiki="https://wiki.openfoodfacts.org/Folksonomy/Property/organic",
            wikidata_property="Q123",
        )


def test_property_summary_model():
    summary = PropertySummary(
        key="scoville_scale",
        name={"en": "Scoville Scale"},
        description={"en": "Measures spiciness."},
        icon="🌶️",
        value_type="integer",
        unit_symbol="SHU",
        projects=["openfoodfacts"],
        categories=["en:spices"],
        themes=["spiciness"],
    )
    assert summary.unit_symbol == "SHU"


def test_knowledge_panel_models_match_pr_317_defaults_and_serialization():
    col = KnowledgePanelTableColumn(text="Property")
    val = KnowledgePanelTableValue(text="SHU")
    title = KnowledgePanelTitleElement(title="Scoville Scale")
    text_elem = KnowledgePanelTextElement(html="<p>Measures heat</p>")

    assert col.type == "text"
    assert val.type == "text"
    assert title.type == "h1"
    assert title.icon_url is None
    assert text_elem.source_text is None
    assert text_elem.source_url is None

    panel = KnowledgePanel(
        panel_id="folksonomy_property_scoville_scale",
        title_element=KnowledgePanelTitleElement(title="Scoville Scale", type="h2"),
        elements=[
            KnowledgePanelElement(element_type="text", text_element=text_elem),
            KnowledgePanelElement(
                element_type="table",
                table_element=KnowledgePanelTableElement(
                    id="property_metadata_scoville_scale",
                    columns=[col, KnowledgePanelTableColumn(text="Value")],
                    rows=[KnowledgePanelTableRow(values=[val, KnowledgePanelTableValue(text="2500")])],
                ),
            ),
        ],
        topics=["folksonomy"],
        level="info",
    )
    dumped = panel.model_dump()
    assert dumped["panel_id"] == "folksonomy_property_scoville_scale"
    assert dumped["title_element"]["type"] == "h2"
    assert dumped["topics"] == ["folksonomy"]
    assert dumped["level"] == "info"
    assert dumped["size"] is None
    assert dumped["elements"][0]["table_element"] is None
    assert dumped["elements"][1]["text_element"] is None


def test_existing_models_preserved():
    tag = ProductTag(product="3701027900001", k=" color ", v=" red ")
    assert tag.k == "color"
    assert tag.v == "red"

    rename = PropertyRenameRequest(old_property=" color ", new_property="colour")
    assert rename.old_property == "color"
    assert rename.new_property == "colour"

    with pytest.raises(ValidationError):
        PropertyRenameRequest(old_property="color", new_property="color")


@pytest.mark.parametrize(
    "valid_icon",
    [
        None,
        "a:b",
        "off:ram-8gb",
        "mdi:chili-mild",
        "fa-solid:pepper_hot.v2",
        "a:" + ("b" * 98),  # exact 100-char limit
        "🌶️",
        "✅",
        "1️⃣",
        "#️⃣",
        "🇺🇸",
        "🏳️\u200d🌈",
        "🧑🏽\u200d🌾",
        "🏴󠁧󠁢󠁳󠁣󠁴󠁿",
        "ℹ️",
        "↔️",
        "⭐",
        "👍🏽",
        "✌🏽",
        "⛹🏻\u200d♀️",
        "👨🏻\u200d🤝\u200d👨🏽",
        "❤️\u200d🔥",
        "©️",
        "◻️",
        "◼️",
        "◽",
        "◽️",
        "◾",
        "◾️",
        "⤴️",
        "⤵️",
    ],
)
def test_icon_validation_accepts_identifiers_and_emojis(valid_icon):
    ref = VisualRef(icon=valid_icon)
    assert ref.icon == valid_icon
    spec = BooleanValuesSpec(true_icon=valid_icon, false_icon=valid_icon)
    assert spec.true_icon == valid_icon
    assert spec.false_icon == valid_icon


@pytest.mark.parametrize(
    "bad_icon",
    [
        "",
        "   ",
        "abcdef",
        "x",
        "123",
        "off:",
        ":ram",
        "OFF:ram",
        "-:-",
        "_:.",
        "a:.",
        ".:b",
        "off:-",
        "-off:ram",
        "off:ram-",
        "a:" + ("b" * 99),  # exceeds 100-char limit
        "foo bar",
        "🌶️ spicy",
        "^",
        "`",
        "\u2500",  # box drawing symbol ─
        "\u2610",  # non-emoji ballot box ☐
        "\u00e9\ufe0f",  # non-emoji letter followed by variation selector é️
        "a\ufe0f",
        "\u2139",  # bare text-default ℹ without U+FE0F
        "\u2194",  # bare text-default ↔ without U+FE0F
        "\u25fb",  # bare text-default ◻ without U+FE0F
        "\u25fc",  # bare text-default ◼ without U+FE0F
        "\u2934",  # bare text-default ⤴ without U+FE0F
        "\u2935",  # bare text-default ⤵ without U+FE0F
        "\U0001f322",  # non-emoji black droplet
        "\U0001f3f1",  # non-emoji white pennant
        "\U0001f3f2",  # non-emoji black pennant
        "\U0001f3f6",  # non-emoji black rosette
        "\U0001f546",  # non-emoji white latin cross
        "\U0001f6c6",  # non-emoji triangle with rounded corners
        "\U0001f900",  # non-emoji circled cross formee
        "\ufe0f",  # standalone variation selector
        "\ufe0f✅",  # leading variation selector
        "🌶️\ufe0f",  # repeated variation selector
        "\u200d",  # standalone ZWJ
        "\u200d✅",  # leading ZWJ
        "✅\u200d",  # trailing ZWJ
        "🏳️\u200d\u200d🌈",  # double ZWJ
        "\U0001f3fb",  # standalone skin-tone modifier
        "\U0001f336\U0001f3fd",  # skin-tone modifier on non-Emoji_Modifier_Base (🌶🏽)
        "\u2705\U0001f3fd",  # skin-tone modifier on ✅
        "\u2b50\U0001f3fd",  # skin-tone modifier on ⭐
        "\U0001f46a\U0001f3fd",  # skin-tone modifier on 👪
        "👍🏻🏻",  # repeated skin-tone modifier
        "👍🏽🏽",
        "🌶️🔥",  # arbitrary emoji concatenation
        "✅❌",
        "🇺🇸🇫🇷",
        "1️⃣2️⃣",
    ],
)
def test_icon_validation_rejects_non_emoji_text_and_malformed_ids(bad_icon):
    with pytest.raises(ValidationError):
        VisualRef(icon=bad_icon)
    with pytest.raises(ValidationError):
        BooleanValuesSpec(true_icon=bad_icon)
    with pytest.raises(ValidationError):
        BooleanValuesSpec(false_icon=bad_icon)


def test_applicability_rejects_duplicates_and_preserves_taxonomy_format():
    valid = ApplicabilitySpec(
        projects=["openfoodfacts", "openproductsfacts"],
        categories=["en:spices", "zh-hant:chili-sauces", "en:100-pure-juice"],
        tags=["en:spicy", "fr:piquant"],
        exclude_categories=["en:desserts"],
    )
    assert len(valid.projects) == 2

    with pytest.raises(ValidationError, match="duplicate"):
        ApplicabilitySpec(projects=["openfoodfacts", "openfoodfacts"])
    with pytest.raises(ValidationError, match="duplicate"):
        ApplicabilitySpec(categories=["en:spices", "en:spices"])
    with pytest.raises(ValidationError, match="duplicate"):
        ApplicabilitySpec(tags=["en:spicy", "en:spicy"])
    with pytest.raises(ValidationError, match="duplicate"):
        ApplicabilitySpec(exclude_categories=["en:snacks", "en:snacks"])


def test_property_summary_validation_reuses_shared_helpers():
    base_summary = {
        "key": "consumer_electronics:ram_memory:capacity:gb",
        "name": {"en": "RAM Capacity"},
        "description": {"en": "Volatile memory capacity."},
        "value_type": "integer",
        "projects": ["openproductsfacts"],
        "categories": ["en:smartphones"],
        "themes": ["hardware"],
    }
    assert PropertySummary(**base_summary).key == base_summary["key"]

    for bad_key in ("Color", "con", "bad::key"):
        with pytest.raises(ValidationError):
            PropertySummary(**{**base_summary, "key": bad_key})

    for bad_projects in ([], ["unknown_project"], ["openfoodfacts", "openfoodfacts"]):
        with pytest.raises(ValidationError):
            PropertySummary(**{**base_summary, "projects": bad_projects})

    for bad_categories in (["smartphones"], ["en:smartphones", "en:smartphones"]):
        with pytest.raises(ValidationError):
            PropertySummary(**{**base_summary, "categories": bad_categories})


def test_value_constraints_regex_pattern_max_length():
    exact_500 = "^" + ("a" * 498) + "$"
    assert len(exact_500) == 500
    assert ValueConstraints(pattern=exact_500).pattern == exact_500

    too_long = "^" + ("a" * 499) + "$"
    assert len(too_long) == 501
    with pytest.raises(ValidationError):
        ValueConstraints(pattern=too_long)

    with pytest.raises(ValidationError, match="invalid regex pattern"):
        ValueConstraints(pattern="[unclosed")

    # Excessive repeat counts raise OverflowError inside re.compile() on Python 3.11+.
    with pytest.raises(ValidationError, match="invalid regex pattern"):
        ValueConstraints(pattern=r"a{99999999999999999999}")


def test_knowledge_panel_structural_validation_preserves_pr_317_compatibility():
    text_elem = KnowledgePanelTextElement(html="<p>Text</p>")
    table_elem = KnowledgePanelTableElement(
        id="tbl",
        columns=[KnowledgePanelTableColumn(text="Property"), KnowledgePanelTableColumn(text="Value")],
        rows=[],
    )
    # Valid PR #317 types and open-string unknown element_type without known payload
    assert KnowledgePanelElement(element_type="text", text_element=text_elem).element_type == "text"
    assert KnowledgePanelElement(element_type="table", table_element=table_elem).element_type == "table"
    assert KnowledgePanelElement(element_type="custom").element_type == "custom"

    # Empty or whitespace-only element_type rejected
    for empty_type in ("", "   "):
        with pytest.raises(ValidationError, match="element_type cannot be empty"):
            KnowledgePanelElement(element_type=empty_type)

    # Known types reject missing payload, wrong payload, and both payloads
    with pytest.raises(ValidationError, match="requires text_element"):
        KnowledgePanelElement(element_type="text")
    with pytest.raises(ValidationError, match="forbids table_element"):
        KnowledgePanelElement(element_type="text", table_element=table_elem)
    with pytest.raises(ValidationError, match="forbids table_element"):
        KnowledgePanelElement(
            element_type="text",
            text_element=text_elem,
            table_element=table_elem,
        )

    with pytest.raises(ValidationError, match="requires table_element"):
        KnowledgePanelElement(element_type="table")
    with pytest.raises(ValidationError, match="forbids text_element"):
        KnowledgePanelElement(element_type="table", text_element=text_elem)
    with pytest.raises(ValidationError, match="forbids text_element"):
        KnowledgePanelElement(
            element_type="table",
            text_element=text_elem,
            table_element=table_elem,
        )

    # Unknown element_type rejects either known payload
    with pytest.raises(ValidationError, match="cannot attach text_element or table_element"):
        KnowledgePanelElement(element_type="custom", text_element=text_elem)
    with pytest.raises(ValidationError, match="cannot attach text_element or table_element"):
        KnowledgePanelElement(element_type="custom", table_element=table_elem)

    with pytest.raises(ValidationError, match="expected 2"):
        KnowledgePanelTableElement(
            id="tbl",
            columns=[KnowledgePanelTableColumn(text="Property"), KnowledgePanelTableColumn(text="Value")],
            rows=[KnowledgePanelTableRow(values=[KnowledgePanelTableValue(text="only-one")])],
        )


# ---------------------------------------------------------------------------
# Regression tests for refined schema validation rules
# ---------------------------------------------------------------------------


def test_references_wikidata_url_roundtrip_and_override_rejection():
    ref_with_pid = PropertyReferences(
        open_food_facts_wiki="https://wiki.openfoodfacts.org/Folksonomy/Property/scoville_scale",
        wikidata_property="P2658",
    )
    assert (
        PropertyReferences.model_validate(ref_with_pid.model_dump()) == ref_with_pid
    )
    assert (
        PropertyReferences.model_validate(ref_with_pid.model_dump(mode="json"))
        == ref_with_pid
    )

    ref_no_pid = PropertyReferences(
        open_food_facts_wiki="https://wiki.openfoodfacts.org/Folksonomy/Property/organic"
    )
    assert PropertyReferences.model_validate(ref_no_pid.model_dump()) == ref_no_pid
    assert (
        PropertyReferences.model_validate(ref_no_pid.model_dump(mode="json"))
        == ref_no_pid
    )

    doc = PropertyDocumentation(
        **_base_doc(
            key="scoville_scale",
            value_type="integer",
            references=ref_with_pid,
            input_widget={"type": "number", "variant": "input"},
        )
    )
    assert PropertyDocumentation.model_validate(doc.model_dump()) == doc
    assert PropertyDocumentation.model_validate(doc.model_dump(mode="json")) == doc

    with pytest.raises(ValidationError, match="wikidata_url"):
        PropertyReferences(
            open_food_facts_wiki="https://wiki.openfoodfacts.org/Folksonomy/Property/scoville_scale",
            wikidata_property="P2658",
            wikidata_url="https://www.wikidata.org/wiki/Property:P999",
        )
    with pytest.raises(ValidationError, match="wikidata_url"):
        PropertyReferences(
            open_food_facts_wiki="https://wiki.openfoodfacts.org/Folksonomy/Property/scoville_scale",
            wikidata_property="P2658",
            wikidata_url=None,
        )
    with pytest.raises(ValidationError, match="wikidata_url"):
        PropertyReferences(
            open_food_facts_wiki="https://wiki.openfoodfacts.org/Folksonomy/Property/organic",
            wikidata_url="https://evil.example/P1",
        )


def test_one_sided_numeric_widget_bounds_against_constraints():
    # Valid exact boundary overlap
    assert (
        PropertyDocumentation(
            **_base_doc(
                value_type="integer",
                constraints=ValueConstraints(min_value=10),
                input_widget={"type": "number", "variant": "input", "ui_max": 10},
            )
        ).input_widget.ui_max
        == 10
    )
    assert (
        PropertyDocumentation(
            **_base_doc(
                value_type="integer",
                constraints=ValueConstraints(max_value=10),
                input_widget={"type": "number", "variant": "input", "ui_min": 10},
            )
        ).input_widget.ui_min
        == 10
    )

    with pytest.raises(ValidationError, match="ui_max cannot be less than constraints.min_value"):
        PropertyDocumentation(
            **_base_doc(
                value_type="integer",
                constraints=ValueConstraints(min_value=10),
                input_widget={"type": "number", "variant": "input", "ui_max": 5},
            )
        )

    with pytest.raises(ValidationError, match="ui_min cannot exceed constraints.max_value"):
        PropertyDocumentation(
            **_base_doc(
                value_type="integer",
                constraints=ValueConstraints(max_value=10),
                input_widget={"type": "number", "variant": "input", "ui_min": 20},
            )
        )


def test_examples_validated_against_value_type_constraints_and_duplicates():
    # Boolean valid & invalid
    valid_bool = PropertyDocumentation(
        **_base_doc(
            examples=[
                PropertyExample(value="yes", description={"en": "Certified organic"}),
                PropertyExample(value="no", description={"en": "Conventional"}),
            ]
        )
    )
    assert len(valid_bool.examples) == 2

    with pytest.raises(ValidationError, match="boolean example"):
        PropertyDocumentation(
            **_base_doc(
                examples=[PropertyExample(value="maybe", description={"en": "Invalid"})]
            )
        )
    with pytest.raises(ValidationError, match="duplicate example value"):
        PropertyDocumentation(
            **_base_doc(
                examples=[
                    PropertyExample(value="yes", description={"en": "EU Organic"}),
                    PropertyExample(value="yes", description={"en": "USDA Organic"}),
                ]
            )
        )

    # Enum single & multiselect valid & invalid
    enum_opts = [
        PermittedValue(value="plastic", label={"en": "Plastic"}),
        PermittedValue(value="glass", label={"en": "Glass"}),
    ]
    with pytest.raises(ValidationError, match="not in permitted_values"):
        PropertyDocumentation(
            **_base_doc(
                value_type="enum",
                permitted_values=enum_opts,
                examples=[PropertyExample(value="metal", description={"en": "Invalid"})],
                input_widget={"type": "select", "variant": "dropdown"},
            )
        )
    with pytest.raises(ValidationError, match="duplicate example value"):
        PropertyDocumentation(
            **_base_doc(
                value_type="enum",
                permitted_values=enum_opts,
                examples=[
                    PropertyExample(value="glass", description={"en": "Bottle"}),
                    PropertyExample(value="glass", description={"en": "Jar"}),
                ],
                input_widget={"type": "select", "variant": "dropdown"},
            )
        )
    multi_valid = PropertyDocumentation(
        **_base_doc(
            value_type="enum",
            allow_multiple=True,
            permitted_values=enum_opts,
            examples=[
                PropertyExample(value="glass", description={"en": "Glass only"}),
                PropertyExample(value="plastic,glass", description={"en": "Mixed"}),
            ],
            input_widget={"type": "multiselect", "variant": "checkbox"},
        )
    )
    assert len(multi_valid.examples) == 2

    for bad_multi in ("plastic,", "plastic,metal", "plastic,plastic"):
        with pytest.raises(ValidationError):
            PropertyDocumentation(
                **_base_doc(
                    value_type="enum",
                    allow_multiple=True,
                    permitted_values=enum_opts,
                    examples=[PropertyExample(value=bad_multi, description={"en": "Bad"})],
                    input_widget={"type": "multiselect", "variant": "checkbox"},
                )
            )
    with pytest.raises(ValidationError, match="duplicate example value"):
        PropertyDocumentation(
            **_base_doc(
                value_type="enum",
                allow_multiple=True,
                permitted_values=enum_opts,
                examples=[
                    PropertyExample(value="plastic,glass", description={"en": "Order 1"}),
                    PropertyExample(value="glass,plastic", description={"en": "Order 2"}),
                ],
                input_widget={"type": "multiselect", "variant": "checkbox"},
            )
        )

    # Integer examples
    valid_int = PropertyDocumentation(
        **_base_doc(
            value_type="integer",
            constraints=ValueConstraints(min_value=-10, max_value=100),
            examples=[
                PropertyExample(value="0", description={"en": "Zero"}),
                PropertyExample(value="-5", description={"en": "Minus five"}),
            ],
            input_widget={"type": "number", "variant": "input"},
        )
    )
    assert len(valid_int.examples) == 2

    for bad_int in ("2.5", "08", "+5", "-0", "1_000", "abc", "-11", "101"):
        with pytest.raises(ValidationError):
            PropertyDocumentation(
                **_base_doc(
                    value_type="integer",
                    constraints=ValueConstraints(min_value=-10, max_value=100),
                    examples=[PropertyExample(value=bad_int, description={"en": "Bad"})],
                    input_widget={"type": "number", "variant": "input"},
                )
            )
    with pytest.raises(ValidationError, match="duplicate example value"):
        PropertyDocumentation(
            **_base_doc(
                value_type="integer",
                examples=[
                    PropertyExample(value="10", description={"en": "Ten A"}),
                    PropertyExample(value="10", description={"en": "Ten B"}),
                ],
                input_widget={"type": "number", "variant": "input"},
            )
        )

    # Decimal examples
    valid_dec = PropertyDocumentation(
        **_base_doc(
            value_type="decimal",
            constraints=ValueConstraints(min_value=0.0, max_value=4.0, decimal_places=2),
            examples=[
                PropertyExample(value="0", description={"en": "Zero"}),
                PropertyExample(value="1.20", description={"en": "Normalized 1.2"}),
            ],
            input_widget={"type": "number", "variant": "input"},
        )
    )
    assert len(valid_dec.examples) == 2

    for bad_dec in ("1_000.5", ".5", "-0", "-0.0", "1.234", "-0.1", "4.01", "NaN"):
        with pytest.raises(ValidationError):
            PropertyDocumentation(
                **_base_doc(
                    value_type="decimal",
                    constraints=ValueConstraints(
                        min_value=0.0, max_value=4.0, decimal_places=2
                    ),
                    examples=[PropertyExample(value=bad_dec, description={"en": "Bad"})],
                    input_widget={"type": "number", "variant": "input"},
                )
            )
    with pytest.raises(ValidationError, match="duplicate example value"):
        PropertyDocumentation(
            **_base_doc(
                value_type="decimal",
                constraints=ValueConstraints(decimal_places=2),
                examples=[
                    PropertyExample(value="1.5", description={"en": "One point five"}),
                    PropertyExample(value="1.50", description={"en": "Same numeric value"}),
                ],
                input_widget={"type": "number", "variant": "input"},
            )
        )
    # Distinct decimals beyond the default 28-digit Decimal context must not collide.
    high_prec_doc = PropertyDocumentation(
        **_base_doc(
            value_type="decimal",
            examples=[
                PropertyExample(
                    value="1." + ("0" * 30) + "1",
                    description={"en": "Tiny offset 1"},
                ),
                PropertyExample(
                    value="1." + ("0" * 30) + "2",
                    description={"en": "Tiny offset 2"},
                ),
            ],
            input_widget={"type": "number", "variant": "input"},
        )
    )
    assert len(high_prec_doc.examples) == 2

    # String examples
    valid_str = PropertyDocumentation(
        **_base_doc(
            value_type="string",
            constraints=ValueConstraints(min_length=3, max_length=8, pattern=r"^[A-Z0-9-]+$"),
            examples=[PropertyExample(value="A12-4", description={"en": "Valid code"})],
            input_widget={"type": "text", "variant": "input"},
        )
    )
    assert len(valid_str.examples) == 1

    for bad_str in ("A1", "ABCDEFGHI", "abc123"):
        with pytest.raises(ValidationError):
            PropertyDocumentation(
                **_base_doc(
                    value_type="string",
                    constraints=ValueConstraints(
                        min_length=3, max_length=8, pattern=r"^[A-Z0-9-]+$"
                    ),
                    examples=[PropertyExample(value=bad_str, description={"en": "Bad"})],
                    input_widget={"type": "text", "variant": "input"},
                )
            )
    with pytest.raises(ValidationError, match="duplicate example value"):
        PropertyDocumentation(
            **_base_doc(
                value_type="string",
                examples=[
                    PropertyExample(value="ABC", description={"en": "First"}),
                    PropertyExample(value="ABC", description={"en": "Duplicate"}),
                ],
                input_widget={"type": "text", "variant": "input"},
            )
        )


@pytest.mark.parametrize("bad_version", [True, False, 1.0, 2.0, "1", 2])
def test_schema_version_rejects_floats_booleans_strings_and_wrong_integers(bad_version):
    with pytest.raises(ValidationError):
        PropertyDocumentation(**_base_doc(schema_version=bad_version))


def test_themes_rejects_empty_and_duplicate_values():
    doc = PropertyDocumentation(**_base_doc(themes=["  certification ", "sustainability"]))
    assert doc.themes == ["certification", "sustainability"]

    for bad_themes in ([""], ["   "], ["certification", "certification"]):
        with pytest.raises(ValidationError):
            PropertyDocumentation(**_base_doc(themes=bad_themes))
        with pytest.raises(ValidationError):
            PropertySummary(
                key="organic",
                name={"en": "Organic"},
                description={"en": "Organic product"},
                value_type="boolean",
                projects=["openfoodfacts"],
                categories=[],
                themes=bad_themes,
            )


def test_property_summary_unit_symbol_consistency():
    valid = PropertySummary(
        key="height:mm",
        name={"en": "Height"},
        description={"en": "Product height."},
        value_type="decimal",
        unit_symbol="mm",
        projects=["openproductsfacts"],
        categories=[],
        themes=["dimensions"],
    )
    assert valid.unit_symbol == "mm"

    for bad_unit in ("", "   ", "u" * 21):
        with pytest.raises(ValidationError):
            PropertySummary(
                key="height:mm",
                name={"en": "Height"},
                description={"en": "Product height."},
                value_type="decimal",
                unit_symbol=bad_unit,
                projects=["openproductsfacts"],
                categories=[],
                themes=[],
            )

    for non_numeric_type, key_name in (
        ("boolean", "organic"),
        ("string", "color"),
        ("enum", "packaging:material"),
    ):
        with pytest.raises(ValidationError, match="unit_symbol is only applicable"):
            PropertySummary(
                key=key_name,
                name={"en": "Name"},
                description={"en": "Description"},
                value_type=non_numeric_type,
                unit_symbol="kg",
                projects=["openfoodfacts"],
                categories=[],
                themes=[],
            )


def test_applicability_rejects_category_exclusion_overlap():
    disjoint = ApplicabilitySpec(
        categories=["en:spices"],
        exclude_categories=["en:water"],
    )
    assert disjoint.exclude_categories == ["en:water"]

    with pytest.raises(ValidationError, match="cannot overlap"):
        ApplicabilitySpec(
            categories=["en:spices", "en:beverages"],
            exclude_categories=["en:spices"],
        )


def test_enum_rejects_allow_custom_and_unit():
    enum_opts = [PermittedValue(value="unripe", label={"en": "Unripe"})]

    with pytest.raises(ValidationError, match="cannot set allow_custom=true"):
        PropertyDocumentation(
            **_base_doc(
                value_type="enum",
                permitted_values=enum_opts,
                input_widget={
                    "type": "select",
                    "variant": "dropdown",
                    "allow_custom": True,
                },
            )
        )

    with pytest.raises(ValidationError, match="cannot set allow_custom=true"):
        PropertyDocumentation(
            **_base_doc(
                value_type="enum",
                allow_multiple=True,
                permitted_values=enum_opts,
                input_widget={
                    "type": "multiselect",
                    "variant": "chips",
                    "allow_custom": True,
                },
            )
        )

    with pytest.raises(ValidationError, match="cannot define unit"):
        PropertyDocumentation(
            **_base_doc(
                value_type="enum",
                unit=UnitSpec(symbol="GB", name={"en": "Gigabytes"}),
                permitted_values=enum_opts,
                input_widget={"type": "select", "variant": "dropdown"},
            )
        )


@pytest.mark.parametrize(
    "unicode_15_emoji",
    [
        "\U0001fada",  # 🫚 ginger root
        "\U0001fadb",  # 🫛 pea pod
        "\U0001f6dc",  # 🛜 wireless
        "\U0001fae8",  # 🫨 shaking face
        "\U0001fabf",  # 🪿 goose
    ],
)
def test_icon_validation_accepts_unicode_15_emojis(unicode_15_emoji):
    assert VisualRef(icon=unicode_15_emoji).icon == unicode_15_emoji
    spec = BooleanValuesSpec(
        true_icon=unicode_15_emoji, false_icon=unicode_15_emoji
    )
    assert spec.true_icon == unicode_15_emoji
    assert spec.false_icon == unicode_15_emoji


@pytest.mark.parametrize(
    ("gap_start", "gap_end"),
    [
        (0x1FA7D, 0x1FA7F),
        (0x1FA89, 0x1FA8F),
        (0x1FABE, 0x1FABE),
        (0x1FAC6, 0x1FACD),
        (0x1FADC, 0x1FADF),
        (0x1FAE9, 0x1FAEF),
    ],
)
def test_icon_validation_rejects_unicode_15_unassigned_gaps(gap_start, gap_end):
    for cp in range(gap_start, gap_end + 1):
        ch = chr(cp)
        for token in (ch, ch + "\ufe0f"):
            with pytest.raises(ValidationError):
                VisualRef(icon=token)
            with pytest.raises(ValidationError):
                BooleanValuesSpec(true_icon=token)
            with pytest.raises(ValidationError):
                BooleanValuesSpec(false_icon=token)
