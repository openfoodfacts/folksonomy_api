# Issue #323 / PR #450 — YAML Property Documentation Implementation

Technical record of the YAML-based property documentation system implemented on branch `feat/323-property-documentation` for Open Food Facts `folksonomy_api` (issue #323, PR #450).

Every statement below reflects the current repository state at commit `4972a27`. No production `properties/` directory or real Open Food Facts property YAML files exist in the repository yet.

---

## 1. Project Context

### Purpose of Issue #323

Issue #323 asks for a beginner-friendly, Git-managed YAML documentation system for Folksonomy properties that does not rely on the Open Food Facts wiki as its primary source, while linking back to the wiki (and optionally Wikidata). The documented metadata is intended to describe:

- Multilingual property names, descriptions, contribution rationales, and usage instructions.
- Standardized icon identifiers (or emoji) and optional image URLs.
- Data types, constraints, boolean mappings, enum options, numeric presets, and visual display ranges.
- Input widget configuration for client UIs (without conflating UI hints with data validation).
- Project/category/tag applicability rules.
- Knowledge Panel presentation hints aligned with the Open Food Facts Knowledge Panel schema from PR #317.

### High-Level Architecture

The implementation follows a strict four-layer separation inside the existing FastAPI application without modifying PostgreSQL tables, authentication, or existing product/stats endpoints:

```text
properties/**/*.yaml (Git-managed; not yet populated in repo)
        │
        ▼
folksonomy/utils/properties.py
  • PropertyYamlLoader (isolated YAML 1.2 SafeLoader subclass)
  • Path/symlink/traversal safety + deterministic discovery
  • Duplicate key / non-string key / merge-override rejection
  • File size limit (512 KiB) & RecursionError/ValueError wrapping
  • load_properties(), load_property(), to_property_summary()
        │
        ▼
folksonomy/models.py
  • StrictSchemaModel (extra="forbid", str_strip_whitespace=True)
  • PropertyDocumentation, PropertySummary, KnowledgePanelConfig
  • Nested value/widget/applicability/reference/visual models
  • 8 KnowledgePanel* response models aligned with PR #317
        │
        ▼
folksonomy/api.py  +  folksonomy/routes/properties.py
  • app_lifespan loads registry once into app.state.properties (MappingProxyType)
  • initialize_transactions exempts only /properties and /properties/*
  • GET /properties                -> list[PropertySummary]
  • GET /properties/{property_key} -> PropertyDocumentation
  • Sanitized 500 handler for PropertyLoaderError, 503 when uninitialized
```

---

## 2. Complete Implementation Walkthrough

Summary of all 10 files changed relative to `main` (`7f94114`):

| File | Change | Role |
| --- | --- | --- |
| `folksonomy/models.py` | Modified (`+1274 / -2` imports) | Strict Pydantic v2 schema, validators, Unicode 15.0 emoji validator, and PR #317 Knowledge Panel models |
| `folksonomy/utils/properties.py` | Added (`516` lines) | YAML 1.2-compatible safe loader, path security, key derivation, and summary builder |
| `folksonomy/routes/properties.py` | Added (`71` lines) | Public read-only `GET /properties` and `GET /properties/{property_key}` routes |
| `folksonomy/api.py` | Modified (`+58 / -1` import) | Lifespan registry initialization, OpenAPI tag, `PropertyLoaderError` handler, DB middleware exemption, router registration |
| `pyproject.toml` | Modified (`+1`) | Adds runtime dependency `pyyaml>=6.0.3` |
| `uv.lock` | Modified (`+2`) | Adds direct `pyyaml` dependency and `>=6.0.3` requirement |
| `tests/test_property_models.py` | Added (`1471` lines) | Schema, validation, emoji, Knowledge Panel, and CodeRabbit regression tests |
| `tests/test_properties_loader.py` | Added (`1012` lines) | YAML 1.2, security, symlink, error wrapping, and timestamp regression tests |
| `tests/test_properties_api.py` | Added (`394` lines) | Route, lifespan, middleware exemption, encoding, and sanitization tests |
| `tests/test_openapi.py` | Modified (`+18`) | Verifies OpenAPI schemas for `/properties` and `/properties/{property_key}` |

### 2.1 `folksonomy/models.py`

- **Why changed:** Provide strict Pydantic v2 validation for YAML property definitions alongside existing API models without altering existing behavior. Only the original two import lines (`from typing import Optional` and `from pydantic import BaseModel, model_validator, field_validator`) were replaced to expand imports.
- **Reuses existing repo code:** Reuses `re_key` (`[a-z0-9_-]+(\:[a-z0-9_-]+)*`) in `_validate_property_key`.
- **Key constants & helpers:**
  - Regex patterns: `RE_LANG_CODE`, `RE_OFF_TAXONOMY_TAG`, `RE_WIKIDATA_PID`, `RE_INTEGER_VALUE`, `RE_DECIMAL_VALUE`, `RE_ICON_ID`, `MAX_ICON_ID_LENGTH = 100`, `RE_KEYCAP_EMOJI`, `RE_FLAG_EMOJI`, `RE_SUBDIVISION_FLAG`.
  - Curated Unicode 15.0 UTS #51 tables: `_EMOJI_BASE_RANGES`, `_TEXT_DEFAULT_EMOJI_RANGES`, `_EMOJI_MODIFIER_BASE_RANGES`.
  - Constants: `ProjectName`, `WINDOWS_RESERVED_NAMES`, `WIDGET_MATRIX`.
  - Validators/helpers: `_reject_bool_before`, `_require_strict_int_before`, `_require_finite_after`, `_is_strict_int`, `_fits_decimal_places`, `_in_ranges`, `_is_emoji_base`, `_is_emoji_segment`, `_is_emoji_token`, `_validate_icon_value`, `_validate_property_key`, `_validate_unique_items`, `_validate_taxonomy_tags`, `_validate_themes`, `validate_localized_text`.
  - Annotated field aliases: `StrictIntField`, `FiniteNumber`, `LocalizedText`.
- **Models added:**
  - Schema base & sub-models: `StrictSchemaModel`, `VisualRef`, `UnitSpec`, `PropertyReferences`, `BooleanValuesSpec`, `PermittedValue`, `NumericPreset`, `DisplayRange`, `PropertyExample`, `ValueConstraints`, `InputWidgetConfig`, `ApplicabilitySpec`, `KnowledgePanelConfig`.
  - Top-level models: `PropertyDocumentation`, `PropertySummary`.
  - PR #317-aligned Knowledge Panel models: `KnowledgePanelTableColumn`, `KnowledgePanelTableValue`, `KnowledgePanelTableRow`, `KnowledgePanelTableElement`, `KnowledgePanelTextElement`, `KnowledgePanelElement`, `KnowledgePanelTitleElement`, `KnowledgePanel`.
- **Design decisions:**
  - `extra="forbid"` rejects misspelled or unknown YAML keys.
  - Booleans are explicitly rejected on numeric and integer-only fields (`isinstance(True, int)` is `True` in Python).
  - Non-finite floats (`NaN`, `inf`, `-inf`) are rejected by `_require_finite_after`.
  - Emoji validation relies on curated Unicode 15.0 ranges instead of `unicodedata.category()`, avoiding runtime discrepancies across Python 3.11+ builds and adding no third-party emoji dependency.
  - `PropertyReferences.wikidata_url` is a `@computed_field` with a `before` validator that accepts matching round-tripped `model_dump()` payloads while rejecting overrides.

### 2.2 `folksonomy/utils/properties.py`

- **Why added:** Safely discover, parse, and validate YAML property documents under a root-level `properties/` directory (not `data/`, which `.dockerignore` excludes).
- **Key constants:**
  - `DEFAULT_PROPERTIES_DIR = Path(__file__).resolve().parent.parent.parent / "properties"`
  - `SUPPORTED_YAML_EXTENSIONS = frozenset({".yaml", ".yml"})`
  - `MAX_YAML_FILE_BYTES = 512 * 1024` (512 KiB)
  - `_YAML12_BOOL_PATTERN`, `_YAML12_INT_PATTERN`, `_EXPLICIT_INT_AS_FLOAT_PATTERN`, `_YAML12_FLOAT_PATTERN`, `_REPLACED_YAML11_TAGS`
- **Exception hierarchy:**
  - `PropertyLoaderError(ValueError)` — stores `source_path: Path | None`.
  - `PropertyDirectoryNotFoundError(PropertyLoaderError, FileNotFoundError)`
  - `PropertyNotFoundError(PropertyLoaderError, FileNotFoundError)`
- **Custom YAML loader:** `PropertyYamlLoader(yaml.SafeLoader)` deep-copies `yaml.SafeLoader.yaml_implicit_resolvers` so PyYAML's global tables are never mutated, replaces YAML 1.1 `bool`/`int`/`float`/`timestamp` implicit resolvers with YAML 1.2 Core Schema resolvers, registers strict constructors (`_construct_yaml12_bool`, `_construct_yaml12_int`, `_construct_yaml12_float`), and replaces the default mapping constructor with `_construct_unique_mapping`.
- **Public functions:** `validate_property_key`, `derive_property_key`, `load_properties`, `load_property`, `to_property_summary`.
- **Internal helpers:** `_resolve_properties_dir`, `_ensure_within_directory`, `_validate_entry_path`, `_collect_property_files`, `_load_yaml_mapping`, `_load_property_file`.
- **Interaction:** Imports `PropertyDocumentation`, `PropertySummary`, and `_validate_property_key` from `folksonomy/models.py`. Consumed by `folksonomy/api.py` (lifespan) and `folksonomy/routes/properties.py` (validation and summaries).

### 2.3 `folksonomy/routes/properties.py`

- **Why added:** Expose public read-only documentation endpoints while reusing existing FastAPI router conventions (`folksonomy/routes/`).
- **Symbols:**
  - `router = APIRouter()`
  - `get_property_registry(request: Request) -> Mapping[str, PropertyDocumentation]`
  - `list_properties(...) -> list[PropertySummary]` (`GET /properties`)
  - `get_property_documentation(property_key: str, ...) -> PropertyDocumentation` (`GET /properties/{property_key}`)
- **Design decisions:**
  - Uses `status.HTTP_422_UNPROCESSABLE_CONTENT` (avoiding Starlette's deprecation warning for `HTTP_422_UNPROCESSABLE_ENTITY`).
  - Returns generic error details (`"Property documentation is currently unavailable"`, `"Invalid property key"`, `"Property documentation not found"`), never exposing filesystem paths or raw exception messages.
  - Keeps `knowledge_panel` nested inside `PropertyDocumentation` rather than adding a separate `/properties/{property_key}/knowledge-panel` endpoint.

### 2.4 `folksonomy/api.py`

- **Why modified:** Wire the property documentation registry, error handler, OpenAPI tag, middleware exemption, and router into the existing FastAPI app.
- **Changes made:**
  - Imports `MappingProxyType`, `properties` router, and `PropertyDirectoryNotFoundError`, `PropertyLoaderError`, `load_properties`.
  - Adds module-level `logger = logging.getLogger(__name__)`.
  - In `app_lifespan` (lines 60–89): loads `MappingProxyType(load_properties())` into `app.state.properties` once at startup. On `PropertyDirectoryNotFoundError`, logs error and re-raises if `exc.source_path is not None and (exc.source_path.exists() or exc.source_path.is_symlink())`; otherwise logs warning and sets `MappingProxyType({})`. On any other `PropertyLoaderError`, logs error and re-raises.
  - Adds OpenAPI tag `"Property Documentation"` (lines 112–115).
  - Adds `@app.exception_handler(PropertyLoaderError)` (lines 148–162) logging `request.url.path`, `exc.source_path`, and `exc` server-side and returning sanitized HTTP `500`.
  - Updates `initialize_transactions` middleware (lines 165–173) to bypass `db.transaction()` only when `request.url.path == "/properties" or request.url.path.startswith("/properties/")`.
  - Calls `app.include_router(properties.router)` (line 188).

### 2.5 `pyproject.toml` and `uv.lock`

- Adds `"pyyaml>=6.0.3"` to `[project].dependencies` in `pyproject.toml` (line 17) and records the direct dependency in `uv.lock` (lines 597 and 620).
- The `pyyaml` `6.0.3` package entry itself was already resolved in `uv.lock` (via `pre-commit`'s dependency graph).
- `python-dotenv` was explicitly excluded from PR #450 and is absent from both `pyproject.toml` and `uv.lock`.
- `pydantic` is locked at `2.13.5` (via `fastapi >=0.162.0,<0.163.0`); `requires-python = ">=3.11"`.

### 2.6 Test Files

- `tests/test_property_models.py` (38 test functions) — Pydantic schema, validation, emoji, PR #317 Knowledge Panel, and CodeRabbit regression tests.
- `tests/test_properties_loader.py` (25 test functions, 43 collected items) — YAML 1.2 loader, safety/symlink checks, key mapping, error wrapping, and invalid timestamp regression test.
- `tests/test_properties_api.py` (9 test functions) — HTTP endpoints, URL-encoded colons, lifespan startup cases (missing dir, regular file, dangling symlink, invalid YAML), sanitized `500`/`503`, and DB middleware exemption.
- `tests/test_openapi.py` (2 test functions; 1 added) — OpenAPI response schemas for `/properties` and `/properties/{property_key}`, and verifies `/properties/{property_key}/knowledge-panel` does not exist.

---

## 3. YAML Documentation Format

### File Placement and Key Derivation

- Root directory: `<repo_root>/properties/` (`DEFAULT_PROPERTIES_DIR`).
- Supported extensions: `.yaml` and `.yml` (matched case-insensitively via `entry.suffix.lower()`).
- Colon-separated keys map to nested directories for cross-platform (Windows-safe) portability:
  - `organic` → `properties/organic.yaml`
  - `nutrients:fat` → `properties/nutrients/fat.yaml`
  - `consumer_electronics:ram_memory:capacity:gb` → `properties/consumer_electronics/ram_memory/capacity/gb.yaml`
- Every segment must satisfy `re_key` (`[a-z0-9_-]+(:[a-z0-9_-]+)*`) and cannot be a Windows reserved device name (`con`, `prn`, `aux`, `nul`, `com1`–`com9`, `lpt1`–`lpt9`).
- Path segments cannot contain literal `:`.
- The file's declared `key` must exactly match the key derived from its relative path.

### `PropertyDocumentation` Fields

All strict schema models inherit from `StrictSchemaModel` (`extra="forbid"`, `str_strip_whitespace=True`).

| Field | Required | Type | Default | Key Validation Rules |
| --- | --- | --- | --- | --- |
| `schema_version` | No | `Literal[1]` | `1` | Strict integer only (rejects `bool`, `float`, `str`) |
| `key` | Yes | `str` | — | Matches `re_key`, no Windows reserved segments, matches path |
| `name` | Yes | `LocalizedText` | — | Non-empty `dict[str, str]`; valid `RE_LANG_CODE` keys; non-empty values; `"en"` required |
| `description` | Yes | `LocalizedText` | — | Same as `name` |
| `why_contribute` | Yes | `LocalizedText` | — | Same as `name` |
| `instructions` | No | `LocalizedText \| None` | `None` | Same as `name` when set |
| `references` | Yes | `PropertyReferences` | — | `open_food_facts_wiki` (`HttpUrl`, required); `wikidata_property` (`^P[1-9][0-9]*$`, optional); computed `wikidata_url` |
| `value_type` | Yes | `Literal["boolean","string","integer","decimal","enum"]` | — | Determines allowed widgets and compatible fields |
| `allow_multiple` | No | `bool` | `False` | `True` only allowed for `value_type == "enum"` |
| `multiple_separator` | No | `str \| None` | `None` (defaults to `","` when `allow_multiple=True` on enum) | Length 1–5; forbidden when `allow_multiple=False`; cannot appear in or boundary-overlap permitted values |
| `unit` | No | `UnitSpec \| None` | `None` | Only valid for numeric types (`integer`/`decimal`); rejected for `boolean`, `enum`, `string` |
| `constraints` | No | `ValueConstraints \| None` | `None` | Numeric or string bounds depending on `value_type`; forbidden for `boolean` and `enum` |
| `boolean_values` | No | `BooleanValuesSpec \| None` | `BooleanValuesSpec()` for `boolean`, else `None` | Rejected for non-boolean properties |
| `permitted_values` | No | `list[PermittedValue]` | `[]` | Required non-empty and unique for `enum`; forbidden for other types |
| `numeric_presets` | No | `list[NumericPreset]` | `[]` | Numeric types only; unique values; required for `number`/`chips`; must obey constraints and `decimal_places` |
| `display_ranges` | No | `list[DisplayRange]` | `[]` | Numeric types only; ordered, non-overlapping half-open `[min, max)`; only first may omit `min`, only last may omit `max` |
| `examples` | No | `list[PropertyExample]` | `[]` | Every example validated against `value_type`, constraints, and duplicates |
| `input_widget` | Yes | `InputWidgetConfig` | — | Must satisfy `WIDGET_MATRIX` and bound rules |
| `applicability` | No | `ApplicabilitySpec` | `projects=["openfoodfacts"]` | Validated unique projects, taxonomy tags, and non-overlapping exclusions |
| `themes` | No | `list[str]` | `[]` | Non-empty trimmed strings, no duplicates |
| `knowledge_panel` | No | `KnowledgePanelConfig` | Defaults below | Presentation hints nested inside `PropertyDocumentation` |
| `icon` | No | `str \| None` | `None` | Inherited from `VisualRef`; matches `RE_ICON_ID` (≤100 chars) or valid Unicode 15.0 emoji token |
| `image_url` | No | `HttpUrl \| None` | `None` | Inherited from `VisualRef` |

### Nested Models

- **`VisualRef`:** `icon: str | None`, `image_url: HttpUrl | None`. Base class for `PermittedValue`, `NumericPreset`, `DisplayRange`, `PropertyDocumentation`, and `PropertySummary`.
- **`UnitSpec`:** `symbol: str` (`min_length=1`, `max_length=20`), `name: LocalizedText`.
- **`PropertyReferences`:** `open_food_facts_wiki: HttpUrl`, `wikidata_property: str | None`, computed `wikidata_url: str | None` (`https://www.wikidata.org/wiki/Property:{pid}`). Round-trip `model_dump()` payloads with matching `wikidata_url` are accepted; mismatched overrides are rejected.
- **`BooleanValuesSpec`:** `true_value="yes"`, `false_value="no"`, `true_label={"en": "Yes"}`, `false_label={"en": "No"}`, `true_icon="✅"`, `false_icon="❌"`. `true_value` and `false_value` must differ; icons validated via `_validate_icon_value`.
- **`PermittedValue(VisualRef)`:** `value: str` (`min_length=1`), `label: LocalizedText`, `description: LocalizedText | None = None`.
- **`NumericPreset(VisualRef)`:** `value: FiniteNumber`, `label: LocalizedText`. Must be a strict `int` for `integer` properties and satisfy `min_value`, `max_value`, and `decimal_places`.
- **`DisplayRange(VisualRef)`:** `min: FiniteNumber | None`, `max: FiniteNumber | None`, `label: LocalizedText`. At least one bound required; if both set, `min < max`. Gaps between consecutive ranges are permitted.
- **`PropertyExample`:** `value: str` (`min_length=1`), `description: LocalizedText`. Validated per `value_type`:
  - `boolean`: must match `true_value` or `false_value`; no duplicates.
  - `enum` (single): must be in `permitted_values`; no duplicates.
  - `enum` (multiple): split by `multiple_separator`; every part must be permitted; no duplicate parts within one example; order-insensitive duplicate selections rejected (`tuple(sorted(parts))`).
  - `integer`: matches `RE_INTEGER_VALUE`; obeys `min_value`/`max_value`; no integer duplicates.
  - `decimal`: matches `RE_DECIMAL_VALUE`; forbids negative zero (`-0`, `-0.0`); obeys `min_value`, `max_value`, `decimal_places`; exact `Decimal` duplicate check.
  - `string`: obeys `min_length`, `max_length`, and `pattern` (checked via `compiled.search`); no duplicates.
- **`ValueConstraints`:** `min_value`, `max_value` (`FiniteNumber | None`), `decimal_places` (`StrictIntField | None`, `0..10`), `min_length` (`>= 0`), `max_length` (`>= 1`), `pattern` (`max_length=500`, compiled with `re.compile`, catching `re.error` and `OverflowError`). Numeric constraints forbidden on `string`; string constraints forbidden on numeric types; `decimal_places` forbidden on `integer`.

### Input Widget Configuration (`InputWidgetConfig` & `WIDGET_MATRIX`)

`InputWidgetConfig` fields: `type`, `variant`, `ui_min`, `ui_max`, `ui_step` (`FiniteNumber | None`), `allow_custom: bool = False`, `helper_text: LocalizedText | None`, `placeholder: LocalizedText | None`.

Allowed `(value_type, type, variant)` combinations:

| `value_type` | `type` | Allowed `variant` values |
| --- | --- | --- |
| `boolean` | `toggle` | `switch`, `radio` |
| `boolean` | `select` | `radio`, `dropdown` |
| `enum` | `select` | `dropdown`, `radio`, `chips`, `image_cards` (`allow_multiple=false`) |
| `enum` | `multiselect` | `checkbox`, `chips`, `image_cards` (`allow_multiple=true`) |
| `integer` | `number` | `input`, `stepper`, `chips` (`chips` requires non-empty `numeric_presets`) |
| `integer` | `slider` | `linear`, `logarithmic` |
| `decimal` | `number` | `input`, `stepper`, `chips` (`chips` requires non-empty `numeric_presets`) |
| `decimal` | `slider` | `linear`, `logarithmic` |
| `string` | `text` | `input`, `textarea`, `url`, `date`, `color`, `autocomplete` |

Additional widget rules:
- `ui_min`, `ui_max`, `ui_step` are allowed only for `number` and `slider`.
- When both set, `ui_min < ui_max`; `ui_step` must be `> 0`.
- `slider` requires both `ui_min` and `ui_max`.
- `logarithmic` slider requires `ui_min > 0` and forbids `ui_step`.
- `boolean` and `enum` forbid `allow_custom=True`.
- One-sided and two-sided `ui_min`/`ui_max` bounds are checked against `constraints.min_value` and `constraints.max_value` so widget bounds cannot sit outside authoritative data constraints.

### Applicability Rules (`ApplicabilitySpec`)

- `projects`: `list[ProjectName]`, default `["openfoodfacts"]`, `min_length=1`, no duplicates. Allowed values: `"openfoodfacts"`, `"openbeautyfacts"`, `"openpetfoodfacts"`, `"openproductsfacts"`.
- `categories`, `tags`, `exclude_categories`: `list[str]`, default `[]`, no duplicates, each matching `RE_OFF_TAXONOMY_TAG` (`^[a-z]{2,3}(?:-[a-z0-9]+)*:[a-z0-9][a-z0-9._-]*$`, e.g. `en:spices`).
- `match_mode`: `Literal["any", "all"] = "any"`.
- `categories` and `exclude_categories` cannot overlap.

### Knowledge Panel Configuration & PR #317 Models

- `KnowledgePanelConfig` (nested in `PropertyDocumentation`):
  - `level`: `Literal["info", "encouragement", "warning", "alert"] = "info"`
  - `display_type`: `Literal["text", "badge", "value_with_icon", "value_with_scale", "list_with_icons"] = "value_with_icon"`
  - `show_unit: bool = True`
  - `show_wiki_link: bool = True`
  - `show_wikidata_link: bool = True`
- Standalone PR #317-aligned response models (defined in `folksonomy/models.py`, not yet wired to any endpoint):
  - `KnowledgePanel`, `KnowledgePanelTitleElement`, `KnowledgePanelElement`, `KnowledgePanelTextElement`, `KnowledgePanelTableElement`, `KnowledgePanelTableRow`, `KnowledgePanelTableValue`, `KnowledgePanelTableColumn`.
  - Structural validators enforce non-empty `element_type`, exact payload matching for `"text"` (`text_element` required, `table_element` forbidden) and `"table"` (`table_element` required, `text_element` forbidden), forbid both known payloads on unknown `element_type` strings, and enforce `len(row.values) == len(columns)` on tables.

### `PropertySummary`

Returned by `GET /properties` via `to_property_summary(doc)`:
- Inherits `VisualRef` (`icon`, `image_url`).
- Fields: `key`, `name`, `description`, `value_type`, `unit_symbol` (optional, allowed only for `integer`/`decimal`), `projects`, `categories`, `themes`.
- Reuses `_validate_property_key`, `_validate_unique_items`, `_validate_taxonomy_tags`, and `_validate_themes`.
- Omits `knowledge_panel`, `instructions`, `why_contribute`, `references`, `constraints`, `examples`, `input_widget`, and preset/range lists.

### Illustrative YAML Examples

> **Note:** The examples below are **illustrative only** to show valid schema shapes based on `folksonomy/models.py`. They are **not** production Open Food Facts property files and do not exist in the repository.

**Illustrative boolean property (`properties/example_flag.yaml`):**

```yaml
schema_version: 1
key: example_flag
name:
  en: Example Flag
  fr: Indicateur d'exemple
description:
  en: Illustrative boolean property using default yes/no stored values.
why_contribute:
  en: Explains why contributors should fill this field.
references:
  open_food_facts_wiki: https://wiki.openfoodfacts.org/Folksonomy/Property/example_flag
value_type: boolean
# boolean_values omitted -> defaults to true_value="yes", false_value="no"
# Unquoted yes/no remain strings under PropertyYamlLoader (YAML 1.2)
examples:
  - value: yes
    description:
      en: Property applies.
input_widget:
  type: toggle
  variant: switch
applicability:
  projects:
    - openfoodfacts
  categories:
    - en:snacks
themes:
  - example
```

**Illustrative nested decimal property (`properties/example_group/weight_g.yaml`):**

```yaml
schema_version: 1
key: example_group:weight_g
name:
  en: Example Weight
description:
  en: Illustrative decimal property stored in grams.
why_contribute:
  en: Demonstrates unit, constraints, presets, display_ranges, and knowledge_panel.
icon: off:sample-icon
references:
  open_food_facts_wiki: https://wiki.openfoodfacts.org/Folksonomy/Property/example_group:weight_g
  wikidata_property: P2658
value_type: decimal
unit:
  symbol: g
  name:
    en: Grams
constraints:
  min_value: 0
  max_value: 1000
  decimal_places: 2
numeric_presets:
  - value: 10.5
    label:
      en: Small
display_ranges:
  - max: 50
    label:
      en: Light
  - min: 50
    label:
      en: Heavy
examples:
  - value: "12.50"
    description:
      en: Twelve and a half grams.
input_widget:
  type: number
  variant: chips
  ui_min: 0
  ui_max: 500
knowledge_panel:
  level: encouragement
  display_type: value_with_scale
  show_unit: true
  show_wiki_link: true
  show_wikidata_link: true
```

**Illustrative multi-select enum property (`properties/example_tags.yaml`):**

```yaml
schema_version: 1
key: example_tags
name:
  en: Example Tags
description:
  en: Illustrative comma-separated multi-select enum property.
why_contribute:
  en: Demonstrates permitted_values and allow_multiple validation.
references:
  open_food_facts_wiki: https://wiki.openfoodfacts.org/Folksonomy/Property/example_tags
value_type: enum
allow_multiple: true
multiple_separator: ","
permitted_values:
  - value: alpha
    label:
      en: Alpha
  - value: beta
    label:
      en: Beta
examples:
  - value: alpha,beta
    description:
      en: Both options selected.
input_widget:
  type: multiselect
  variant: checkbox
```

---

## 4. Loader Implementation (`folksonomy/utils/properties.py`)

Step-by-step execution flow:

1. **Directory resolution (`_resolve_properties_dir`):**
   - Uses `DEFAULT_PROPERTIES_DIR` when `properties_dir is None`.
   - Raises `PropertyDirectoryNotFoundError` (with `source_path=target`) if the path does not exist or is not a directory.
   - Calls `target.resolve(strict=True)`.
   - Note: `_resolve_properties_dir` follows a valid symlink at the root `properties/` directory itself; child entries reject all symlinks in `_validate_entry_path`.

2. **Recursive discovery (`_collect_property_files`):**
   - Uses an explicit stack (no Python recursion) starting at `root`, sorting directory entries by `p.name`.
   - Calls `_validate_entry_path(entry, root)` on every entry, which runs `path.resolve(strict=True)`, verifies `resolved.is_relative_to(root)`, and rejects `entry.is_symlink()` — blocking broken symlinks, escaping symlinks, and internal file/directory symlinks.
   - Tracks `seen_dirs` to guard against directory cycles.
   - Processes only regular files with `.yaml` or `.yml` extensions (case-insensitive).
   - Calls `derive_property_key(entry, root)` (strips suffix, rejects `:` inside segments, joins segments with `:`, validates via `_validate_property_key`).
   - Rejects duplicate files representing the same key (e.g., `foo.yaml` and `foo.yml`).
   - Sorts discovered `(derived_key, file_path)` tuples by `derived_key`.

3. **Safe YAML 1.2 parsing (`_load_yaml_mapping`):**
   - Checks `file_path.stat().st_size <= MAX_YAML_FILE_BYTES` (512 KiB).
   - Reads text with `encoding="utf-8-sig"` (supports UTF-8 BOM).
   - Parses using `yaml.load(content, Loader=PropertyYamlLoader)`:
     - Only `true`/`false` (case-insensitive) resolve as booleans (`yes`, `no`, `on`, `off` remain strings). Explicit `!!bool` rejects non-1.2 values.
     - YAML 1.2 Core Schema integers (`[-+]?[0-9]+`, `0o[0-7]+`, `0x[0-9a-fA-F]+`) and floats (including `.5`, `5.`, scientific notation, `.inf`, `-.inf`, `.nan`). Rejects underscores (`1_000`) and sexagesimal (`1:30`).
     - Implicit `timestamp` resolver is removed so unquoted ISO dates (`2026-01-01`) remain strings.
     - `_construct_unique_mapping` calls `loader.flatten_mapping(node)` and rejects non-string keys (preventing `True == 1` / `False == 0` collisions) and duplicate string keys (including merge-key `<<` overrides).
   - Wraps `yaml.YAMLError`, `RecursionError`, and `ValueError` into `PropertyLoaderError` with `source_path=file_path` and `from exc`.
   - Rejects `None` (empty file), non-`dict` roots, and non-string root keys.

4. **Schema validation & key consistency (`_load_property_file`):**
   - Checks early for string `raw_data.get("key") != expected_key`.
   - Runs `PropertyDocumentation.model_validate(raw_data)`, wrapping `ValidationError` and `RecursionError` into `PropertyLoaderError` with `source_path=file_path`.
   - Re-checks `doc.key == expected_key`.

5. **Registry construction (`load_properties`):**
   - Returns `dict[str, PropertyDocumentation]` in deterministic sorted key order.
   - Checks for duplicate `doc.key` across files (defense-in-depth).

6. **Single-property lookup (`load_property`):**
   - Validates `key` via `validate_property_key` (rejects empty strings, `/`, `\`, `\x00`, `..`, invalid regex, Windows reserved names).
   - Resolves `properties_dir` and traverses segments explicitly, checking exact case-sensitive `entry.name` matches and running `_validate_entry_path` on every directory and matching `.yaml`/`.yml` file.
   - Rejects duplicate `.yaml`/`.yml` matches for the same leaf key; raises `PropertyNotFoundError` if missing.
   - Delegates to `_load_property_file`.

7. **Summary conversion (`to_property_summary`):**
   - Constructs a validated `PropertySummary` from a `PropertyDocumentation` instance.

8. **Missing vs. empty directory behavior:**
   - Calling `load_properties()` directly on a missing directory raises `PropertyDirectoryNotFoundError`.
   - Calling `load_properties()` on an existing empty directory returns `{}`.
   - During FastAPI startup (`app_lifespan`), a genuinely missing default `properties/` directory is caught, logged as a `WARNING`, and converted into an empty `MappingProxyType({})`.

---

## 5. API Implementation (`folksonomy/routes/properties.py` & `folksonomy/api.py`)

### Endpoints

| Method | Path | Parameters | Response Model | Auth / DB |
| --- | --- | --- | --- | --- |
| `GET` | `/properties` | None | `list[PropertySummary]` | Public, no PostgreSQL |
| `GET` | `/properties/{property_key}` | `property_key: str` (path) | `PropertyDocumentation` | Public, no PostgreSQL |

- `GET /properties`:
  - Accesses `registry` via `Depends(get_property_registry)`.
  - Returns `[to_property_summary(registry[key]) for key in sorted(registry)]`.
  - Empty list `[]` with HTTP `200` when the registry is empty.
- `GET /properties/{property_key}`:
  - Accepts both raw (`nutrients:fat`) and URL-encoded (`nutrients%3Afat`) colons in the path parameter.
  - Validates `property_key` with `validate_property_key`; invalid keys return HTTP `422` (`{"detail": "Invalid property key"}`).
  - Missing valid keys return HTTP `404` (`{"detail": "Property documentation not found"}`).
  - Matching keys return HTTP `200` with full `PropertyDocumentation` JSON (including nested `knowledge_panel` and computed `references.wikidata_url`).
- Uninitialized registry (`app.state.properties` missing or `None`):
  - `get_property_registry` logs an error and returns HTTP `503` (`{"detail": "Property documentation is currently unavailable"}`).
- Unexpected `PropertyLoaderError` at runtime:
  - `property_loader_exception_handler` logs `request.url.path`, `exc.source_path`, and `exc` server-side and returns HTTP `500` (`{"detail": "Property documentation is currently unavailable"}`).
- Unsupported HTTP methods (e.g., `POST /properties`) return `405` without entering `db.transaction()`.

### Lifespan & Middleware Behavior

- **`app_lifespan` (`folksonomy/api.py`, lines 60–89):**
  - Runs inside `async with app_logging():`.
  - Loads `load_properties()` once and stores `MappingProxyType(...)` on `app.state.properties`.
  - On `PropertyDirectoryNotFoundError`: if `exc.source_path` exists or is a symlink (covers both regular files and dangling symlinks), logs `ERROR` and re-raises to abort startup; otherwise logs `WARNING` and initializes `MappingProxyType({})`.
  - On any other `PropertyLoaderError`: logs `ERROR` and re-raises to abort startup.
  - `finally: await db.terminate()` remains unchanged.
- **`initialize_transactions` (`folksonomy/api.py`, lines 165–173):**
  - Exempts only `request.url.path == "/properties"` and `request.url.path.startswith("/properties/")`.
  - Prefix lookalikes such as `/properties-other` and all existing routes (`/ping`, `/auth`, `/product/...`, `/keys`, `/values`, `/admin/...`) still run inside `async with db.transaction():`.

---

## 6. Tests

### `tests/test_property_models.py` (38 test functions)

- **Valid model shapes:** default boolean `yes`/`no` values, constrained string, single/multi-select enum, integer with logarithmic slider and display ranges, integer `chips` with presets, and decimal properties.
- **Strictness & type safety:** `extra="forbid"`, invalid widget/value-type matrix combinations, invalid boolean configuration, `NaN`/`inf`/`-inf`/boolean numeric rejection, strict integer rejection of booleans/floats/strings, `schema_version` rejecting booleans/floats/strings/wrong ints, integer properties rejecting float bounds/presets/ranges/steps and `decimal_places`.
- **Precision & constraints:** `_fits_decimal_places` trailing zeros, scientific notation, `-0.00`, and >28-digit `Decimal` values; numeric presets vs constraints and one-sided/two-sided widget bounds; display range ordering, overlaps, permitted gaps, and unbounded tails; regex `max_length=500`, invalid syntax, and `OverflowError`.
- **Enum & multi-value rules:** `allow_multiple` rejected on non-enum types, `select`/`multiselect` alignment, `multiple_separator` rules, duplicate values, multi-character separator boundary overlaps, and rejection of `allow_custom=True` and `unit` on enum.
- **Keys, localization, references, icons, applicability, summaries, examples:** invalid/Windows-reserved keys, missing `en` fallback, `wikidata_url` round-trip and override rejection, standardized icon IDs and Unicode 15.0 emoji/gap ranges (including `🫚`, `🫛`, `🛜`, `🫨`, `🪿` and unassigned gap codepoints), duplicate/overlapping applicability tags, empty/duplicate themes, `PropertySummary` helper reuse and `unit_symbol` restriction, and full per-type `PropertyExample` validation and duplicate detection.
- **Knowledge Panel compatibility:** PR #317 defaults/serialization, empty `element_type`, payload mismatch in both directions, unknown `element_type` rejecting known payloads, and table row length validation.
- **Regression check:** verifies existing API models (`ProductTag`, `PropertyRenameRequest`, etc.) remain preserved.

### `tests/test_properties_loader.py` (25 test functions, 43 collected items)

- **Discovery & ordering:** root `properties/` (not `data/`), flat and nested loading, `.yaml`/`.yml` extensions, non-YAML files ignored, deterministic key order, `to_property_summary()` mapping and copy independence across boolean/enum/string properties.
- **YAML 1.2 isolation:** unquoted `yes`/`no`/`on`/`off` remain strings end-to-end; `true`/`false` become booleans; global `yaml.safe_load` tables remain unmutated; scientific notation, ISO dates as strings, sexagesimal strings, and `.inf`/`-.inf`/`.nan` handling; explicit `!!bool`, `!!int`, `!!float`, and underscore tag rejections; integer values remain Python `int`.
- **Mapping & document safety:** non-string keys, `1` vs `true` / `0` vs `false` collisions, duplicate string keys, merge-key (`<<`) overrides, cyclic list aliases, UTF-8 BOM, empty/non-mapping roots, malformed YAML, invalid UTF-8, invalid Pydantic fields, path/declared key mismatches, invalid/Windows-reserved derived keys, duplicate `.yaml`/`.yml` files.
- **Path & symlink security:** missing directory/property errors, `default_properties_dir=None` for both loaders, directory traversal and invalid lookup keys, escaping file/directory symlinks, internal file/directory symlinks regardless of directory ordering, uppercase extensions and whitespace filenames.
- **Limits & error wrapping:** deep block/flow nesting (`RecursionError` → `PropertyLoaderError`), `MAX_YAML_FILE_BYTES` enforcement (`512 KiB`), monkeypatched `ValueError` during `yaml.load`, and actual PyYAML `!!timestamp 2026-02-30` `ValueError` wrapping.

### `tests/test_properties_api.py` (9 test functions)

- Deterministic `GET /properties` ordering from an intentionally unsorted mapping; `GET /properties/{key}` for flat, nested, raw-colon, and `%3A`-encoded colon keys; `knowledge_panel` nested in detail response and omitted from summary; `POST /properties` returning `405`.
- `404` for unknown valid keys; `422` for invalid keys (`Color`, `con`, `foo..bar`, `foo:`, `nutrients%5Cfat`); `404`/`422` for `nutrients%2Ffat`; verifies no filesystem path leakage.
- `503` when `app.state.properties` is uninitialized.
- Missing default `properties/` directory logs warning and initializes empty `MappingProxyType({})`.
- Regular file at `properties/`, dangling symlink at `properties/` (skips only on `OSError`), and invalid YAML all fail startup and log error.
- Runtime `PropertyLoaderError` returns sanitized `500` and logs internal path/content server-side.
- Registry loads exactly once during lifespan.
- `/ping` and `/properties-other` still enter `db.transaction()`.

### `tests/test_openapi.py` (2 test functions)

- Preserves `test_product_tag_openapi_describes_exact_and_hierarchy_responses`.
- `test_properties_openapi_describes_summary_and_documentation_responses` checks `GET /properties` returns array of `$ref: "#/components/schemas/PropertySummary"`, `GET /properties/{property_key}` returns `$ref: "#/components/schemas/PropertyDocumentation"`, and `/properties/{property_key}/knowledge-panel` is absent.

### Recorded Test Results

- Focused model + loader run before the timestamp regression test: `wsl bash -lc "uv run pytest -q tests/test_property_models.py tests/test_properties_loader.py"` → `203 passed in 2.04s`.
- Complete suite run before the timestamp regression test: `wsl bash -lc "PYTHONASYNCIODEBUG=1 uv run pytest -q tests/"` → `305 passed, 1 warning in 163.04s (0:02:43)` (pre-existing `StarletteDeprecationWarning` for `httpx`).
- Focused loader run after adding `test_invalid_yaml_timestamp_scalar_wrapped_in_property_loader_error`: `wsl bash -lc "uv run pytest -q tests/test_properties_loader.py"` → `43 passed in 1.86s`.
- **Note:** The full suite was not re-run after adding that one additional loader test in `4972a27`.

---

## 7. CodeRabbit Review Changes (Commit `4972a27`)

### Resolved Inline Findings

1. **Decimal precision and normalization** (`folksonomy/models.py`)
   - *Original issue:* `_fits_decimal_places` and `_validate_decimal_examples` used `Decimal.normalize()`, which rounds to Python's active `decimal` context (default 28 digits). Values like `1.` + 30 zeros + `1` could round to `1` and pass `decimal_places=2` or collide as duplicates.
   - *Fix:* `_fits_decimal_places` now returns `True` for `d.is_zero()` or `exponent >= 0` and strips trailing zeros directly from `d.as_tuple()`. Duplicate detection in `_validate_decimal_examples` compares exact `Decimal` objects (`dec in seen` / `seen.add(dec)`), so `1.5` and `1.50` remain duplicates while distinct >28-digit decimals stay distinct.
   - *Regression tests:* Extended `test_decimal_precision_normalizes_trailing_zeros_and_scientific_notation` and `test_examples_validated_against_value_type_constraints_and_duplicates` in `tests/test_property_models.py`.

2. **Multi-character separator boundary overlap** (`folksonomy/models.py`)
   - *Original issue:* `_validate_enum_config` only checked `separator in val`, allowing permitted values whose boundaries overlap a multi-character separator (e.g., `separator="::"` with `"foo:"` or `":bar"`) to produce ambiguous joined strings.
   - *Fix:* For `len(separator) > 1`, rejects any permitted value ending with a non-empty proper prefix of `separator` or starting with a non-empty proper suffix of `separator`. Single-character separators (including default `","`) are unchanged.
   - *Regression test:* Extended `test_enum_multiple_selection_and_separator_rules` in `tests/test_property_models.py` (`--`, `::`, `||`, `aba`, plus valid `::` and `,` cases).

3. **Regex compilation `OverflowError`** (`folksonomy/models.py`)
   - *Original issue:* `ValueConstraints.check_regex` caught only `re.error`, letting `OverflowError` escape for huge quantifiers such as `a{99999999999999999999}` (confirmed on Python 3.11.18: `OverflowError: the repetition number is too large`).
   - *Fix:* Changed `except re.error as exc:` to `except (re.error, OverflowError) as exc:`.
   - *Regression test:* Extended `test_value_constraints_regex_pattern_max_length` in `tests/test_property_models.py`.

4. **YAML scalar `ValueError` handling** (`folksonomy/utils/properties.py`)
   - *Original issue:* `_load_yaml_mapping` caught `yaml.YAMLError` and `RecursionError`, but PyYAML's `construct_yaml_timestamp` raises a bare `ValueError` (`day is out of range for month`) for invalid dates such as `!!timestamp 2026-02-30`.
   - *Fix:* Added `except ValueError as exc:` raising `PropertyLoaderError(..., source_path=file_path) from exc`.
   - *Regression tests:* `test_yaml_scalar_value_error_wrapped_with_source_and_cause` (mocked `yaml.load`) and `test_invalid_yaml_timestamp_scalar_wrapped_in_property_loader_error` (actual PyYAML `description: !!timestamp 2026-02-30`) in `tests/test_properties_loader.py`.

### Unresolved Architectural Concern

- **Invalid property YAML aborts FastAPI startup:** This behavior has **not** been changed. Currently, `app_lifespan` fails fast on invalid YAML, non-directory `properties/`, or dangling symlinks, which prevents unrelated database-backed routes (`/auth`, `/product`, `/stats`, `/ping`) from starting.
- **Alternatives & trade-offs:**
  - *Keep fail-fast (current):* prevents silently serving stale/partial docs and surfaces errors during deploy, but one bad file blocks the entire API.
  - *Degraded mode (`/properties*` returns `503`, core API runs):* isolates docs failures from core traffic without serving partial data, but requires alerting/probes so broken docs do not go unnoticed.
  - *Partial loading (skip bad files):* keeps most docs online, but risks silent omission and inconsistent API responses.
  - *CI-time validation + optional runtime degraded mode:* catches bad YAML in PRs before merge while keeping core traffic resilient to unexpected runtime filesystem issues.

---

## 8. Runtime Verification

### Live Read-Only Probe (`TestClient(folksonomy.api.app)` in WSL, Python 3.11)

Observed directly on commit `4972a27` (no repository files modified):

- **Without a `properties/` directory at repo root (`Test-Path properties` is `False`):**
  - Startup log: `Properties directory not found (/mnt/c/opensource/folksonomy_api/properties); initializing empty property registry.`
  - `GET /properties` → `200`, `[]`
  - `GET /properties/organic` → `404`, `{'detail': 'Property documentation not found'}`
  - `GET /properties/Color` → `422`, `{'detail': 'Invalid property key'}`
  - `GET /ping` → `200`, `'{"ping":"pong @ 2026-12-25 05:59:09.595882"}'` (PostgreSQL was reachable in this WSL environment during the probe)
  - Teardown emitted an unrelated existing warning: `aiopg/pool.py:478: ResourceWarning: Unclosed 1 connections in <aiopg.pool.Pool object ...>`.
- **With a temporary fixture directory containing `nutrients/fat.yaml`:**
  - `GET /properties` → `200`, `['nutrients:fat']`
  - `GET /properties/nutrients:fat` → `200`, `key='nutrients:fat'`, `unit.symbol='g'`
  - `GET /properties/nutrients%3Afat` → `200`, identical JSON body to the raw-colon request.

### Database-Related Runtime Behavior (Observed in Tests)

- In `tests/test_properties_api.py`, a monkeypatched `db.transaction()` that raises `AssertionError` confirms `/properties` and `/properties/{key}` never touch PostgreSQL.
- In `test_non_properties_route_still_uses_db_transaction_middleware`, `GET /ping` and `GET /properties-other` both enter `db.transaction()` (returning `500` when the transaction manager raises before reaching PostgreSQL).

---

## 9. Current Implementation Limitations

- **No real property YAML files yet:** `<repo_root>/properties/` does not exist in the repository; all tests and probes use synthetic temporary fixtures.
- **Startup-time loading only:** No hot reload, file watcher, or admin reload endpoint exists; changes to YAML files require an application restart.
- **Shallow immutability:** `MappingProxyType` protects the top-level registry dict, but `StrictSchemaModel` does not set `frozen=True` and nested lists/dicts on `PropertyDocumentation` remain mutable in place. `app.state.properties` itself can also be reassigned.
- **Per-request summary construction:** `GET /properties` sorts keys and re-validates a fresh `PropertySummary` for every property on each request rather than using a precomputed tuple.
- **Whitespace-trimmed separators:** Because `StrictSchemaModel` enables `str_strip_whitespace=True`, values like `" | "` are trimmed to `"|"` before validation.
- **Static Unicode 15.0 emoji table:** Unicode 16.0+ emoji and strict RGI ZWJ sequence validation are out of scope.
- **Knowledge Panel models not yet exposed as an endpoint:** Standalone `KnowledgePanel*` models exist in `folksonomy/models.py` for PR #317 alignment, while only `KnowledgePanelConfig` is currently returned inside `PropertyDocumentation`.
- **Minor test brittleness / gaps:** `tests/test_openapi.py` asserts FastAPI's auto-generated `"title": "Response List Properties Properties Get"`; `tests/test_properties_api.py` tests uninitialized state via `delattr` (not explicit `None`), accepts either `404` or `422` for `/properties/nutrients%2Ffat`, and does not explicitly test `GET /properties/`, `PUT`/`DELETE` `405`, or dot-containing keys.
- **Unresolved architectural decision:** Fail-fast startup vs. degraded mode for invalid YAML documentation (see Section 7).

---

## 10. Change History and Current Repository State

- **Current branch:** `feat/323-property-documentation`
- **Base commit (`main`, `origin/main`, `upstream/main`):** `7f94114` (`fix: describe product tag array responses in OpenAPI (#438)`)
- **PR #450 commits (both committed and pushed to `origin/feat/323-property-documentation`):**
  1. `8cdf8e4` (`2026-12-24 18:55:51 +0000`) — `feat: add YAML property documentation API (#323)` (10 files, `+4661 / -3`)
  2. `4972a27` (`2026-12-24 20:27:04 +0000`) — `fix: address CodeRabbit review findings` (4 files, `+161 / -8`)
- **Remotes:** `origin` (`anirban1800d/folksonomy_api.git`), `upstream` (`openfoodfacts/folksonomy_api.git`).
- **Push status:** Locally verified via `git status -sb` (`## feat/323-property-documentation...origin/feat/323-property-documentation`) and `git log --decorate` showing both `HEAD` and `origin/feat/323-property-documentation` at `4972a27`.
- **Working tree state (before adding `DOCUMENTATION.md`):** No modified tracked files; only `.vscode/` was untracked. `DOCUMENTATION.md` is the sole file added by this documentation task and is uncommitted.

---

## 11. Implementation Summary

### A. Implemented and Tested

- Strict Pydantic v2 property documentation schema (`PropertyDocumentation`, `PropertySummary`, `KnowledgePanelConfig`, and nested models) with `extra="forbid"`, strict integer/finite-number checks, exact `Decimal` precision/duplicate detection, multi-char separator boundary validation, regex `OverflowError` handling, `wikidata_url` round-trip validation, and Unicode 15.0 emoji validation.
- PR #317-aligned `KnowledgePanel*` models with structural payload and table-row validation.
- Isolated YAML 1.2-compatible `PropertyYamlLoader` preventing global PyYAML mutation, YAML 1.1 boolean/timestamp coercion, non-string/duplicate keys, merge-key overrides, oversized files (>512 KiB), deep nesting (`RecursionError`), and unwrapped `ValueError` (including invalid `!!timestamp` scalars).
- Symlink- and traversal-safe loader (`load_properties`, `load_property`, `to_property_summary`) with Windows-safe nested colon-to-directory key mapping and deterministic sorted ordering.
- FastAPI integration (`GET /properties`, `GET /properties/{property_key}`, lifespan initialization, missing-directory empty fallback, dangling-symlink startup failure, sanitized `500`/`503` responses, OpenAPI metadata, and transaction middleware exemption limited to `/properties` and `/properties/*`).
- Comprehensive unit, loader, API, and OpenAPI tests, plus `pyyaml>=6.0.3` in `pyproject.toml` and `uv.lock`.

### B. Implemented but Not Demonstrated with Real Property YAML Data

- End-to-end loading, listing, and detail retrieval of real Open Food Facts properties (e.g., `organic`, `scoville_scale`, or colon-separated hardware properties) from a committed `<repo_root>/properties/` directory.
- Localization fallback consumption by client apps (schema enforces `"en"` fallback, but runtime language selection is left to consumers).
- Rendering Knowledge Panels or input widgets from live `/properties/{property_key}` responses.
- Standalone `KnowledgePanel*` models (validated in unit tests only; no endpoint emits them yet).

### C. Proposed or Unresolved Work

- Authoring and committing initial real YAML property definitions under `properties/`.
- Deciding whether invalid property YAML should continue aborting FastAPI startup or degrade only `/properties*` to `503`.
- Optional CI step running `load_properties()` against committed YAML definitions once `properties/` is populated.
- Optional hardening/optimization: precomputing sorted `PropertySummary` tuples at startup, deep immutability (`frozen=True` / immutable sequences) if future code consumes shared registry objects directly, relaxing the exact auto-generated OpenAPI `title` assertion in `tests/test_openapi.py`, and deciding whether whitespace-padded `multiple_separator` values should be supported.
- Re-running the full `tests/` suite after the final test added in `4972a27` (CI or local) if a single post-commit full run is desired.
