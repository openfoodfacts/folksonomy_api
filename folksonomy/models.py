import math
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal, Optional, TypeVar

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    HttpUrl,
    StrictFloat,
    StrictInt,
    ValidationInfo,
    computed_field,
    field_validator,
    model_validator,
)

re_barcode = re.compile(r"[0-9]{1,24}")
re_key = re.compile(r"[a-z0-9_-]+(\:[a-z0-9_-]+)*")


def strip_and_check(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("value cannot be empty")
    return v


class User(BaseModel):
    user_id: Optional[str]


class ProductTag(BaseModel):
    product: str
    k: str
    v: str
    owner: str = ""
    version: int = 1
    editor: Optional[str] = None
    last_edit: Optional[datetime] = None
    comment: Optional[str] = ""

    @field_validator("product")
    def product_check(cls, v):
        if not v:
            raise ValueError("barcode cannot be empty")
        if not re.fullmatch(re_barcode, v):
            raise ValueError("barcode should contain only digits from 0-9")
        return v

    @field_validator("k")
    def key_check(cls, v):
        if not v:
            raise ValueError("k cannot be empty")
        # strip the key
        v = strip_and_check(v)
        if not re.fullmatch(re_key, v):
            raise ValueError("k must be alpha-numeric [a-z0-9_-:]")
        return v

    @field_validator("v")
    def value_check(cls, v):
        if not v:
            raise ValueError("v cannot be empty")
        # strip values
        v = strip_and_check(v)
        return v

    @field_validator("version")
    def version_check(cls, version):
        if version < 1:
            raise ValueError("version must be greater or equal to 1")
        return version


class ProductStats(BaseModel):
    product: str
    keys: int
    editors: int
    last_edit: datetime


class ProductList(BaseModel):
    product: str
    k: str
    v: str


class HelloResponse(BaseModel):
    message: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str


class KeyStats(BaseModel):
    k: str
    count: int
    values: int


class ValueCount(BaseModel):
    v: str
    product_count: int


class PingResponse(BaseModel):
    ping: str


class PropertyRenameRequest(BaseModel):
    old_property: str
    new_property: str

    @model_validator(mode="after")
    def check_not_same(self):
        if self.old_property == self.new_property:
            raise ValueError("old_property and new_property should not be the same.")
        return self

    @field_validator("old_property", "new_property")
    def property_check(cls, v):
        if not v:
            raise ValueError("property cannot be empty")
        # strip the property
        v = strip_and_check(v)
        if not re.fullmatch(re_key, v):
            raise ValueError("property must be alpha-numeric [a-z0-9_-:]")
        return v


class PropertyClashCheckRequest(BaseModel):
    old_property: str
    new_property: str

    @model_validator(mode="after")
    def check_not_same(self):
        if self.old_property == self.new_property:
            raise ValueError("old_property and new_property should not be the same.")
        return self

    @field_validator("old_property", "new_property")
    def property_check(cls, v):
        v = strip_and_check(v)
        if not re.fullmatch(re_key, v):
            raise ValueError("property must be alpha-numeric [a-z0-9_-:]")
        return v


class PropertyDeleteRequest(BaseModel):
    property: str

    @field_validator("property")
    def property_check(cls, v):
        v = strip_and_check(v)
        if not re.fullmatch(re_key, v):
            raise ValueError("property must be alpha-numeric [a-z0-9_-:]")
        return v


class ValueRenameRequest(BaseModel):
    property: str
    old_value: str
    new_value: str

    @field_validator("property")
    def property_check(cls, v):
        v = strip_and_check(v)
        if not re.fullmatch(re_key, v):
            raise ValueError("property must be alpha-numeric [a-z0-9_-:]")
        return v

    @field_validator("new_value")
    def new_value_check(cls, v):
        v = strip_and_check(v)
        return v


class ValueDeleteRequest(BaseModel):
    property: str
    value: str

    @field_validator("property")
    def property_check(cls, v):
        v = strip_and_check(v)
        if not re.fullmatch(re_key, v):
            raise ValueError("property must be alpha-numeric [a-z0-9_-:]")
        return v

    @field_validator("value")
    def value_check(cls, v):
        v = strip_and_check(v)
        return v


class PropertyClashCheck(BaseModel):
    products_with_both: int
    products_with_old_only: int
    products_with_new_only: int
    conflicting_products: list


# Property documentation schema constants and helpers
RE_LANG_CODE = re.compile(r"^[a-z]{2,3}(?:-[a-z0-9]{2,8})*$")
RE_OFF_TAXONOMY_TAG = re.compile(r"^[a-z]{2,3}(?:-[a-z0-9]+)*:[a-z0-9][a-z0-9._-]*$")
RE_WIKIDATA_PID = re.compile(r"^P[1-9][0-9]*$")
RE_INTEGER_VALUE = re.compile(r"^(?:0|-?[1-9][0-9]*)$")
RE_DECIMAL_VALUE = re.compile(r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$")
MAX_ICON_ID_LENGTH = 100
RE_ICON_ID = re.compile(
    r"^[a-z0-9](?:[a-z0-9_-]*[a-z0-9])?:[a-z0-9](?:[a-z0-9._-]*[a-z0-9])?$"
)
RE_KEYCAP_EMOJI = re.compile(r"^[0-9#*]\ufe0f?\u20e3$")
RE_FLAG_EMOJI = re.compile(r"^[\U0001F1E6-\U0001F1FF]{2}$")
RE_SUBDIVISION_FLAG = re.compile(
    r"^\U0001F3F4[\U000E0030-\U000E0039\U000E0061-\U000E007A]{2,28}\U000E007F$"
)
# Curated Unicode 15.0 UTS #51 Emoji=Yes base table (keeps validation dependency-free
# and runtime-independent across Python 3.11+ without relying on stdlib unicodedata
# versions). Unicode 16.0+ additions and RGI ZWJ restrictions are out of scope.
_EMOJI_BASE_RANGES: tuple[tuple[int, int], ...] = (
    (0x231A, 0x231B),
    (0x2328, 0x2328),
    (0x23CF, 0x23CF),
    (0x23E9, 0x23F3),
    (0x23F8, 0x23FA),
    (0x25AA, 0x25AB),
    (0x25B6, 0x25B6),
    (0x25C0, 0x25C0),
    (0x25FD, 0x25FE),
    (0x2600, 0x2604),
    (0x260E, 0x260E),
    (0x2611, 0x2611),
    (0x2614, 0x2615),
    (0x2618, 0x2618),
    (0x261D, 0x261D),
    (0x2620, 0x2620),
    (0x2622, 0x2623),
    (0x2626, 0x2626),
    (0x262A, 0x262A),
    (0x262E, 0x262F),
    (0x2638, 0x263A),
    (0x2640, 0x2640),
    (0x2642, 0x2642),
    (0x2648, 0x2653),
    (0x265F, 0x2660),
    (0x2663, 0x2663),
    (0x2665, 0x2666),
    (0x2668, 0x2668),
    (0x267B, 0x267B),
    (0x267E, 0x267F),
    (0x2692, 0x2697),
    (0x2699, 0x2699),
    (0x269B, 0x269C),
    (0x26A0, 0x26A1),
    (0x26A7, 0x26A7),
    (0x26AA, 0x26AB),
    (0x26B0, 0x26B1),
    (0x26BD, 0x26BE),
    (0x26C4, 0x26C5),
    (0x26C8, 0x26C8),
    (0x26CE, 0x26CF),
    (0x26D1, 0x26D1),
    (0x26D3, 0x26D4),
    (0x26E9, 0x26EA),
    (0x26F0, 0x26F5),
    (0x26F7, 0x26FA),
    (0x26FD, 0x26FD),
    (0x2702, 0x2702),
    (0x2705, 0x2705),
    (0x2708, 0x270D),
    (0x270F, 0x270F),
    (0x2712, 0x2712),
    (0x2714, 0x2714),
    (0x2716, 0x2716),
    (0x271D, 0x271D),
    (0x2721, 0x2721),
    (0x2728, 0x2728),
    (0x2733, 0x2734),
    (0x2744, 0x2744),
    (0x2747, 0x2747),
    (0x274C, 0x274C),
    (0x274E, 0x274E),
    (0x2753, 0x2755),
    (0x2757, 0x2757),
    (0x2763, 0x2764),
    (0x2795, 0x2797),
    (0x27A1, 0x27A1),
    (0x27B0, 0x27B0),
    (0x27BF, 0x27BF),
    (0x2B05, 0x2B07),
    (0x2B1B, 0x2B1C),
    (0x2B50, 0x2B50),
    (0x2B55, 0x2B55),
    (0x1F004, 0x1F004),
    (0x1F0CF, 0x1F0CF),
    (0x1F170, 0x1F171),
    (0x1F17E, 0x1F17F),
    (0x1F18E, 0x1F18E),
    (0x1F191, 0x1F19A),
    (0x1F201, 0x1F202),
    (0x1F21A, 0x1F21A),
    (0x1F22F, 0x1F22F),
    (0x1F232, 0x1F23A),
    (0x1F250, 0x1F251),
    (0x1F300, 0x1F321),
    (0x1F324, 0x1F393),
    (0x1F396, 0x1F397),
    (0x1F399, 0x1F39B),
    (0x1F39E, 0x1F3F0),
    (0x1F3F3, 0x1F3F5),
    (0x1F3F7, 0x1F3FA),
    (0x1F400, 0x1F53D),
    (0x1F549, 0x1F54E),
    (0x1F550, 0x1F567),
    (0x1F56F, 0x1F570),
    (0x1F573, 0x1F57A),
    (0x1F587, 0x1F587),
    (0x1F58A, 0x1F58D),
    (0x1F590, 0x1F590),
    (0x1F595, 0x1F596),
    (0x1F5A4, 0x1F5A5),
    (0x1F5A8, 0x1F5A8),
    (0x1F5B1, 0x1F5B2),
    (0x1F5BC, 0x1F5BC),
    (0x1F5C2, 0x1F5C4),
    (0x1F5D1, 0x1F5D3),
    (0x1F5DC, 0x1F5DE),
    (0x1F5E1, 0x1F5E1),
    (0x1F5E3, 0x1F5E3),
    (0x1F5E8, 0x1F5E8),
    (0x1F5EF, 0x1F5EF),
    (0x1F5F3, 0x1F5F3),
    (0x1F5FA, 0x1F64F),
    (0x1F680, 0x1F6C5),
    (0x1F6CB, 0x1F6D2),
    (0x1F6D5, 0x1F6D7),
    (0x1F6DC, 0x1F6E5),
    (0x1F6E9, 0x1F6E9),
    (0x1F6EB, 0x1F6EC),
    (0x1F6F0, 0x1F6F0),
    (0x1F6F3, 0x1F6FC),
    (0x1F7E0, 0x1F7EB),
    (0x1F7F0, 0x1F7F0),
    (0x1F90C, 0x1F9FF),
    (0x1FA70, 0x1FA7C),
    (0x1FA80, 0x1FA88),
    (0x1FA90, 0x1FABD),
    (0x1FABF, 0x1FAC5),
    (0x1FACE, 0x1FADB),
    (0x1FAE0, 0x1FAE8),
    (0x1FAF0, 0x1FAF8),
)
# Text-default Unicode emojis requiring explicit U+FE0F emoji presentation selector
_TEXT_DEFAULT_EMOJI_RANGES: tuple[tuple[int, int], ...] = (
    (0x00A9, 0x00A9),
    (0x00AE, 0x00AE),
    (0x203C, 0x203C),
    (0x2049, 0x2049),
    (0x2122, 0x2122),
    (0x2139, 0x2139),
    (0x2194, 0x2199),
    (0x21A9, 0x21AA),
    (0x24C2, 0x24C2),
    (0x25FB, 0x25FC),
    (0x2934, 0x2935),
    (0x3030, 0x3030),
    (0x303D, 0x303D),
    (0x3297, 0x3297),
    (0x3299, 0x3299),
)
# Unicode 15.0 Emoji_Modifier_Base ranges eligible for Fitzpatrick skin-tone modifiers
_EMOJI_MODIFIER_BASE_RANGES: tuple[tuple[int, int], ...] = (
    (0x261D, 0x261D),
    (0x26F9, 0x26F9),
    (0x270A, 0x270D),
    (0x1F385, 0x1F385),
    (0x1F3C2, 0x1F3C4),
    (0x1F3C7, 0x1F3C7),
    (0x1F3CA, 0x1F3CC),
    (0x1F442, 0x1F443),
    (0x1F446, 0x1F450),
    (0x1F466, 0x1F469),
    (0x1F46B, 0x1F46E),
    (0x1F470, 0x1F478),
    (0x1F47C, 0x1F47C),
    (0x1F481, 0x1F483),
    (0x1F485, 0x1F487),
    (0x1F48F, 0x1F48F),
    (0x1F491, 0x1F491),
    (0x1F4AA, 0x1F4AA),
    (0x1F574, 0x1F575),
    (0x1F57A, 0x1F57A),
    (0x1F590, 0x1F590),
    (0x1F595, 0x1F596),
    (0x1F645, 0x1F647),
    (0x1F64B, 0x1F64F),
    (0x1F6A3, 0x1F6A3),
    (0x1F6B4, 0x1F6B6),
    (0x1F6C0, 0x1F6C0),
    (0x1F6CC, 0x1F6CC),
    (0x1F90C, 0x1F90C),
    (0x1F90F, 0x1F90F),
    (0x1F918, 0x1F91F),
    (0x1F926, 0x1F926),
    (0x1F930, 0x1F939),
    (0x1F93D, 0x1F93E),
    (0x1F977, 0x1F977),
    (0x1F9B5, 0x1F9B6),
    (0x1F9B8, 0x1F9B9),
    (0x1F9BB, 0x1F9BB),
    (0x1F9CD, 0x1F9CF),
    (0x1F9D1, 0x1F9DD),
    (0x1FAC3, 0x1FAC5),
    (0x1FAF0, 0x1FAF8),
)
ProjectName = Literal[
    "openfoodfacts",
    "openbeautyfacts",
    "openpetfoodfacts",
    "openproductsfacts",
]
WINDOWS_RESERVED_NAMES = {
    "con",
    "prn",
    "aux",
    "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}

WIDGET_MATRIX: dict[str, dict[str, set[str]]] = {
    "boolean": {
        "toggle": {"switch", "radio"},
        "select": {"radio", "dropdown"},
    },
    "enum": {
        "select": {"dropdown", "radio", "chips", "image_cards"},
        "multiselect": {"checkbox", "chips", "image_cards"},
    },
    "integer": {
        "number": {"input", "stepper", "chips"},
        "slider": {"linear", "logarithmic"},
    },
    "decimal": {
        "number": {"input", "stepper", "chips"},
        "slider": {"linear", "logarithmic"},
    },
    "string": {
        "text": {"input", "textarea", "url", "date", "color", "autocomplete"},
    },
}


def _reject_bool_before(value: object) -> object:
    """Prevent Pydantic lax coercion of bool (True/False) into int/float."""
    if isinstance(value, bool):
        raise ValueError("numeric value cannot be a boolean")
    return value


def _require_strict_int_before(value: object) -> object:
    """Reject booleans, floats, and strings before Literal integer validation."""
    if not _is_strict_int(value):
        raise ValueError("value must be an integer")
    return value


def _require_finite_after(value: int | float) -> int | float:
    """Reject NaN and +/- infinity."""
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(
            "numeric value must be finite (NaN and infinity are not allowed)"
        )
    return value


def _is_strict_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _fits_decimal_places(value: int | float | Decimal, decimal_places: int) -> bool:
    """Check effective fractional digits using Decimal.as_tuple() without rounding."""
    try:
        d = value if isinstance(value, Decimal) else Decimal(str(value))
        if not d.is_finite():
            return False
    except InvalidOperation:
        return False
    if d.is_zero():
        return True
    _sign, digits, exponent = d.as_tuple()
    if not isinstance(exponent, int):
        return False
    if exponent >= 0:
        return True
    frac_places = -exponent
    # Strip trailing zeros only within the fractional part (independent of Decimal context).
    for digit in reversed(digits):
        if frac_places == 0 or digit != 0:
            break
        frac_places -= 1
    return frac_places <= decimal_places


def _in_ranges(cp: int, ranges: tuple[tuple[int, int], ...]) -> bool:
    return any(lo <= cp <= hi for lo, hi in ranges)


def _is_emoji_base(cp: int) -> bool:
    """Check whether cp is in the curated Unicode 15.0 Emoji=Yes base ranges."""
    return _in_ranges(cp, _EMOJI_BASE_RANGES)


def _is_emoji_segment(segment: str) -> bool:
    """Validate one emoji element (base plus at most one FE0F selector or skin tone)."""
    if not segment or len(segment) > 2:
        return False
    base = segment[0]
    cp = ord(base)
    if len(segment) == 1:
        return _is_emoji_base(cp)
    modifier = segment[1]
    if modifier == "\ufe0f":
        return _is_emoji_base(cp) or _in_ranges(cp, _TEXT_DEFAULT_EMOJI_RANGES)
    if 0x1F3FB <= ord(modifier) <= 0x1F3FF:
        return _is_emoji_base(cp) and _in_ranges(cp, _EMOJI_MODIFIER_BASE_RANGES)
    return False


def _is_emoji_token(value: str) -> bool:
    """Return True when value is a single valid Unicode emoji sequence (UTS #51)."""
    if not value or any(ch.isspace() for ch in value):
        return False
    if (
        RE_KEYCAP_EMOJI.fullmatch(value)
        or RE_FLAG_EMOJI.fullmatch(value)
        or RE_SUBDIVISION_FLAG.fullmatch(value)
    ):
        return True
    segments = value.split("\u200d")
    if not (1 <= len(segments) <= 8):
        return False
    return all(_is_emoji_segment(segment) for segment in segments)


def _validate_icon_value(value: str | None) -> str | None:
    """Validate standardized icon identifiers (e.g. 'off:ram-8gb') or emoji tokens."""
    if value is None:
        return None
    if (
        len(value) <= MAX_ICON_ID_LENGTH and RE_ICON_ID.fullmatch(value)
    ) or _is_emoji_token(value):
        return value
    raise ValueError(
        "icon must be a standardized identifier (e.g. 'off:ram-8gb') or emoji"
    )


def _validate_property_key(value: str) -> str:
    """Validate property key syntax against re_key and Windows reserved names."""
    if not re.fullmatch(re_key, value):
        raise ValueError("key must match [a-z0-9_-]+(:[a-z0-9_-]+)*")
    for segment in value.split(":"):
        if segment in WINDOWS_RESERVED_NAMES:
            raise ValueError(f"key segment {segment!r} is reserved on Windows")
    return value


_ItemT = TypeVar("_ItemT", bound=str)


def _validate_unique_items(items: list[_ItemT], field_name: str) -> list[_ItemT]:
    """Reject duplicate entries in a list while preserving original order."""
    if len(items) != len(set(items)):
        raise ValueError(f"duplicate entries are not allowed in {field_name}")
    return items


def _validate_taxonomy_tags(tags: list[str], field_name: str) -> list[str]:
    """Validate Open Food Facts '<lang>:<slug>' taxonomy tags without duplicates."""
    for tag in tags:
        if not RE_OFF_TAXONOMY_TAG.fullmatch(tag):
            raise ValueError(
                f"taxonomy tag must match '<lang>:<slug>' (e.g. 'en:spices'), got {tag!r}"
            )
    return _validate_unique_items(tags, field_name)


def _validate_themes(themes: list[str]) -> list[str]:
    """Reject empty or duplicate theme identifiers."""
    cleaned: list[str] = []
    for theme in themes:
        stripped = theme.strip()
        if not stripped:
            raise ValueError("themes cannot contain empty entries")
        cleaned.append(stripped)
    return _validate_unique_items(cleaned, "themes")


def validate_localized_text(value: dict[str, str]) -> dict[str, str]:
    """Validate a language->text map and require a non-empty English ('en') fallback."""
    if not value:
        raise ValueError("localized text mapping cannot be empty")
    cleaned: dict[str, str] = {}
    for lang, text in value.items():
        if not RE_LANG_CODE.fullmatch(lang):
            raise ValueError(f"invalid language code: {lang!r}")
        stripped = text.strip()
        if not stripped:
            raise ValueError(f"empty text for language {lang!r}")
        cleaned[lang] = stripped
    if "en" not in cleaned:
        raise ValueError("English ('en') translation is required as fallback")
    return cleaned


StrictIntField = Annotated[StrictInt, BeforeValidator(_reject_bool_before)]

FiniteNumber = Annotated[
    StrictInt | StrictFloat,
    BeforeValidator(_reject_bool_before),
    AfterValidator(_require_finite_after),
]

LocalizedText = Annotated[dict[str, str], AfterValidator(validate_localized_text)]


class StrictSchemaModel(BaseModel):
    """Base model forbidding unknown YAML fields and trimming string whitespace."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class VisualRef(StrictSchemaModel):
    """Standardized icon identifier (or emoji) plus optional hosted image URL."""

    icon: str | None = None
    image_url: HttpUrl | None = None

    @field_validator("icon")
    @classmethod
    def check_icon(cls, v: str | None) -> str | None:
        return _validate_icon_value(v)


class UnitSpec(StrictSchemaModel):
    """Measurement unit symbol and localized display names."""

    symbol: str = Field(min_length=1, max_length=20)
    name: LocalizedText


class PropertyReferences(StrictSchemaModel):
    """External documentation links for a property."""

    open_food_facts_wiki: HttpUrl
    wikidata_property: str | None = None

    @model_validator(mode="before")
    @classmethod
    def accept_matching_wikidata_url_roundtrip(cls, data: object) -> object:
        """Allow model_dump() round-trips while rejecting mismatched wikidata_url values."""
        if isinstance(data, dict) and "wikidata_url" in data:
            cleaned = dict(data)
            supplied_url = cleaned.pop("wikidata_url")
            raw_pid = cleaned.get("wikidata_property")
            pid = raw_pid.strip() if isinstance(raw_pid, str) else raw_pid
            if pid is None:
                expected_url = None
            elif isinstance(pid, str):
                expected_url = f"https://www.wikidata.org/wiki/Property:{pid}"
            else:
                return data
            normalized_supplied = (
                supplied_url.strip() if isinstance(supplied_url, str) else supplied_url
            )
            if normalized_supplied != expected_url:
                raise ValueError(
                    "wikidata_url is computed from wikidata_property and cannot be overridden"
                )
            return cleaned
        return data

    @field_validator("wikidata_property")
    @classmethod
    def check_wikidata_id(cls, v: str | None) -> str | None:
        if v is not None and not RE_WIKIDATA_PID.fullmatch(v):
            raise ValueError(
                "wikidata_property must match ^P[1-9][0-9]*$ (e.g. 'P2658')"
            )
        return v

    @computed_field
    @property
    def wikidata_url(self) -> str | None:
        if self.wikidata_property is None:
            return None
        return f"https://www.wikidata.org/wiki/Property:{self.wikidata_property}"


class BooleanValuesSpec(StrictSchemaModel):
    """Explicit stored values and display metadata for boolean properties."""

    true_value: str = Field(default="yes", min_length=1)
    false_value: str = Field(default="no", min_length=1)
    true_label: LocalizedText = Field(default_factory=lambda: {"en": "Yes"})
    false_label: LocalizedText = Field(default_factory=lambda: {"en": "No"})
    true_icon: str | None = "✅"
    false_icon: str | None = "❌"

    @field_validator("true_icon", "false_icon")
    @classmethod
    def check_icons(cls, v: str | None) -> str | None:
        return _validate_icon_value(v)

    @model_validator(mode="after")
    def check_distinct(self):
        if self.true_value == self.false_value:
            raise ValueError("true_value and false_value must be distinct")
        return self


class PermittedValue(VisualRef):
    """Closed enum option representing an actual stored string value."""

    value: str = Field(min_length=1)
    label: LocalizedText
    description: LocalizedText | None = None


class NumericPreset(VisualRef):
    """Typed quick-pick numeric value for integer/decimal properties."""

    value: FiniteNumber
    label: LocalizedText


class DisplayRange(VisualRef):
    """Non-stored reference band for numeric visual scales using half-open [min, max)."""

    min: FiniteNumber | None = None
    max: FiniteNumber | None = None
    label: LocalizedText

    @model_validator(mode="after")
    def check_range(self):
        if self.min is None and self.max is None:
            raise ValueError("display_range requires at least one of 'min' or 'max'")
        if self.min is not None and self.max is not None and self.min >= self.max:
            raise ValueError("display_range.min must be < display_range.max")
        return self


class PropertyExample(StrictSchemaModel):
    """Example stored property value and localized usage explanation."""

    value: str = Field(min_length=1)
    description: LocalizedText


class ValueConstraints(StrictSchemaModel):
    """Authoritative data validation rules (separate from UI widget bounds)."""

    min_value: FiniteNumber | None = None
    max_value: FiniteNumber | None = None
    decimal_places: StrictIntField | None = Field(default=None, ge=0, le=10)
    min_length: StrictIntField | None = Field(default=None, ge=0)
    max_length: StrictIntField | None = Field(default=None, ge=1)
    pattern: str | None = Field(default=None, max_length=500)

    @field_validator("pattern")
    @classmethod
    def check_regex(cls, v: str | None) -> str | None:
        if v is not None:
            try:
                re.compile(v)
            except (re.error, OverflowError) as exc:
                raise ValueError(f"invalid regex pattern: {exc}") from exc
        return v

    @model_validator(mode="after")
    def check_bounds(self):
        if (
            self.min_value is not None
            and self.max_value is not None
            and self.min_value > self.max_value
        ):
            raise ValueError("constraints.min_value must be <= constraints.max_value")
        if (
            self.min_length is not None
            and self.max_length is not None
            and self.min_length > self.max_length
        ):
            raise ValueError("constraints.min_length must be <= constraints.max_length")
        return self


class InputWidgetConfig(StrictSchemaModel):
    """UI-only widget hints; ui_min/ui_max never act as data validation limits."""

    type: Literal["toggle", "text", "number", "slider", "select", "multiselect"]
    variant: str
    ui_min: FiniteNumber | None = None
    ui_max: FiniteNumber | None = None
    ui_step: FiniteNumber | None = None
    allow_custom: bool = False
    helper_text: LocalizedText | None = None
    placeholder: LocalizedText | None = None

    @model_validator(mode="after")
    def check_ui_bounds(self):
        has_ui_bounds = any(
            x is not None for x in (self.ui_min, self.ui_max, self.ui_step)
        )
        if has_ui_bounds and self.type not in ("number", "slider"):
            raise ValueError(
                "ui_min/ui_max/ui_step are only valid for 'number' or 'slider' widgets"
            )
        if self.ui_min is not None and self.ui_max is not None and self.ui_min >= self.ui_max:
            raise ValueError("input_widget.ui_min must be < input_widget.ui_max")
        if self.ui_step is not None and self.ui_step <= 0:
            raise ValueError("input_widget.ui_step must be > 0")
        if self.type == "slider":
            if self.ui_min is None or self.ui_max is None:
                raise ValueError("slider widget requires both 'ui_min' and 'ui_max'")
            if self.variant == "logarithmic" and self.ui_min <= 0:
                raise ValueError("logarithmic slider requires ui_min > 0")
            if self.variant == "logarithmic" and self.ui_step is not None:
                raise ValueError("logarithmic slider cannot define a fixed linear ui_step")
        return self


class ApplicabilitySpec(StrictSchemaModel):
    """Open Food Facts project and taxonomy tag applicability rules."""

    projects: list[ProjectName] = Field(
        default_factory=lambda: ["openfoodfacts"], min_length=1
    )
    categories: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    match_mode: Literal["any", "all"] = "any"
    exclude_categories: list[str] = Field(default_factory=list)

    @field_validator("projects")
    @classmethod
    def check_projects(cls, projects: list[ProjectName]) -> list[ProjectName]:
        return _validate_unique_items(projects, "projects")

    @field_validator("categories", "tags", "exclude_categories")
    @classmethod
    def check_off_tags(cls, tags: list[str], info: ValidationInfo) -> list[str]:
        return _validate_taxonomy_tags(tags, info.field_name or "tags")

    @model_validator(mode="after")
    def check_no_category_overlap(self):
        overlap = set(self.categories) & set(self.exclude_categories)
        if overlap:
            raise ValueError(
                f"categories and exclude_categories cannot overlap: {', '.join(sorted(overlap))}"
            )
        return self


class KnowledgePanelConfig(StrictSchemaModel):
    """Knowledge Panel presentation hints for a documented property."""

    level: Literal["info", "encouragement", "warning", "alert"] = "info"
    display_type: Literal[
        "text", "badge", "value_with_icon", "value_with_scale", "list_with_icons"
    ] = "value_with_icon"
    show_unit: bool = True
    show_wiki_link: bool = True
    show_wikidata_link: bool = True


class PropertyDocumentation(VisualRef):
    """Complete YAML documentation schema for a folksonomy property."""

    schema_version: Annotated[
        Literal[1], BeforeValidator(_require_strict_int_before)
    ] = 1
    key: str
    name: LocalizedText
    description: LocalizedText
    why_contribute: LocalizedText
    instructions: LocalizedText | None = None
    references: PropertyReferences
    value_type: Literal["boolean", "string", "integer", "decimal", "enum"]
    allow_multiple: bool = False
    multiple_separator: str | None = Field(default=None, min_length=1, max_length=5)
    unit: UnitSpec | None = None
    constraints: ValueConstraints | None = None
    boolean_values: BooleanValuesSpec | None = None
    permitted_values: list[PermittedValue] = Field(default_factory=list)
    numeric_presets: list[NumericPreset] = Field(default_factory=list)
    display_ranges: list[DisplayRange] = Field(default_factory=list)
    examples: list[PropertyExample] = Field(default_factory=list)
    input_widget: InputWidgetConfig
    applicability: ApplicabilitySpec = Field(default_factory=ApplicabilitySpec)
    themes: list[str] = Field(default_factory=list)
    knowledge_panel: KnowledgePanelConfig = Field(default_factory=KnowledgePanelConfig)

    @field_validator("key")
    @classmethod
    def check_key(cls, v: str) -> str:
        return _validate_property_key(v)

    @field_validator("themes")
    @classmethod
    def check_themes(cls, themes: list[str]) -> list[str]:
        return _validate_themes(themes)

    @model_validator(mode="after")
    def validate_consistency(self):
        self._validate_widget_matrix()
        self._validate_multiple_config()

        if self.value_type == "boolean":
            self._validate_boolean_config()
        elif self.boolean_values is not None:
            raise ValueError("boolean_values is only valid when value_type == 'boolean'")
        elif self.value_type == "enum":
            self._validate_enum_config()
        elif self.value_type in ("integer", "decimal"):
            self._validate_numeric_config()
        elif self.value_type == "string":
            self._validate_string_config()

        self._validate_examples()
        return self

    def _validate_widget_matrix(self) -> None:
        allowed_widgets = WIDGET_MATRIX[self.value_type]
        if self.input_widget.type not in allowed_widgets:
            raise ValueError(
                f"widget type {self.input_widget.type!r} is invalid for value_type {self.value_type!r}"
            )
        if self.input_widget.variant not in allowed_widgets[self.input_widget.type]:
            raise ValueError(
                f"widget variant {self.input_widget.variant!r} is invalid for widget type {self.input_widget.type!r}"
            )

    def _validate_multiple_config(self) -> None:
        if self.allow_multiple:
            if self.value_type != "enum":
                raise ValueError(
                    f"allow_multiple=true is only supported for 'enum', not {self.value_type!r}"
                )
        elif self.multiple_separator is not None:
            raise ValueError("multiple_separator can only be set when allow_multiple=true")

    def _validate_boolean_config(self) -> None:
        if self.boolean_values is None:
            self.boolean_values = BooleanValuesSpec()
        if (
            self.unit
            or self.constraints
            or self.permitted_values
            or self.numeric_presets
            or self.display_ranges
        ):
            raise ValueError(
                "boolean properties only support 'boolean_values', not unit/constraints/enums/numeric fields"
            )
        if self.input_widget.allow_custom:
            raise ValueError("boolean properties cannot set allow_custom=true")

    def _validate_enum_config(self) -> None:
        if not self.permitted_values:
            raise ValueError("enum properties require non-empty permitted_values")
        if self.unit or self.constraints or self.numeric_presets or self.display_ranges:
            raise ValueError(
                "enum properties cannot define unit, constraints, numeric_presets, or display_ranges"
            )
        if self.input_widget.allow_custom:
            raise ValueError("enum properties cannot set allow_custom=true")
        values = [pv.value for pv in self.permitted_values]
        if len(values) != len(set(values)):
            raise ValueError("duplicate values in permitted_values")
        if self.allow_multiple:
            if self.input_widget.type != "multiselect":
                raise ValueError(
                    "enum with allow_multiple=true requires input_widget.type='multiselect'"
                )
            separator = (
                self.multiple_separator if self.multiple_separator is not None else ","
            )
            self.multiple_separator = separator
            for val in values:
                if separator in val:
                    raise ValueError(
                        f"permitted_value {val!r} cannot contain multiple_separator {separator!r}"
                    )
                if len(separator) > 1 and (
                    any(
                        val.endswith(separator[:idx])
                        for idx in range(1, len(separator))
                    )
                    or any(
                        val.startswith(separator[idx:])
                        for idx in range(1, len(separator))
                    )
                ):
                    raise ValueError(
                        f"permitted_value {val!r} cannot overlap boundary with multiple_separator {separator!r}"
                    )
        elif self.input_widget.type != "select":
            raise ValueError(
                "enum with allow_multiple=false requires input_widget.type='select'"
            )

    def _validate_numeric_config(self) -> None:
        if self.permitted_values:
            raise ValueError(
                f"{self.value_type} uses numeric_presets/display_ranges, not permitted_values"
            )
        if self.constraints and any(
            x is not None
            for x in (
                self.constraints.min_length,
                self.constraints.max_length,
                self.constraints.pattern,
            )
        ):
            raise ValueError(
                f"{self.value_type} properties cannot define string constraints (min_length/max_length/pattern)"
            )
        if (
            self.input_widget.type == "number"
            and self.input_widget.variant == "chips"
            and not self.numeric_presets
        ):
            raise ValueError(
                "number widget with variant='chips' requires non-empty numeric_presets"
            )

        if self.value_type == "integer":
            self._validate_integer_fields()

        preset_vals = [p.value for p in self.numeric_presets]
        if len(preset_vals) != len(set(preset_vals)):
            raise ValueError("duplicate values in numeric_presets")

        self._validate_numeric_bounds()
        self._validate_display_ranges()

    def _validate_integer_fields(self) -> None:
        if self.constraints:
            if self.constraints.decimal_places is not None:
                raise ValueError("decimal_places is only applicable to 'decimal' properties")
            for name, bound in (
                ("min_value", self.constraints.min_value),
                ("max_value", self.constraints.max_value),
            ):
                if bound is not None and not _is_strict_int(bound):
                    raise ValueError(f"integer property constraints.{name} must be an integer")
        for preset in self.numeric_presets:
            if not _is_strict_int(preset.value):
                raise ValueError(
                    f"integer property numeric_preset {preset.value!r} must be an integer"
                )
        for dr in self.display_ranges:
            for name, bound in (("min", dr.min), ("max", dr.max)):
                if bound is not None and not _is_strict_int(bound):
                    raise ValueError(
                        f"integer property display_range.{name} must be an integer"
                    )
        for name, bound in (
            ("ui_min", self.input_widget.ui_min),
            ("ui_max", self.input_widget.ui_max),
            ("ui_step", self.input_widget.ui_step),
        ):
            if bound is not None and not _is_strict_int(bound):
                raise ValueError(f"integer property input_widget.{name} must be an integer")

    def _validate_numeric_bounds(self) -> None:
        if not self.constraints:
            return
        for p in self.numeric_presets:
            if self.constraints.min_value is not None and p.value < self.constraints.min_value:
                raise ValueError(
                    f"numeric_preset {p.value} is below constraints.min_value"
                )
            if self.constraints.max_value is not None and p.value > self.constraints.max_value:
                raise ValueError(
                    f"numeric_preset {p.value} exceeds constraints.max_value"
                )
            if (
                self.value_type == "decimal"
                and self.constraints.decimal_places is not None
                and not _fits_decimal_places(p.value, self.constraints.decimal_places)
            ):
                raise ValueError(
                    f"numeric_preset {p.value} exceeds constraints.decimal_places={self.constraints.decimal_places}"
                )
        if (
            self.input_widget.ui_min is not None
            and self.constraints.min_value is not None
            and self.input_widget.ui_min < self.constraints.min_value
        ):
            raise ValueError("input_widget.ui_min cannot be less than constraints.min_value")
        if (
            self.input_widget.ui_max is not None
            and self.constraints.max_value is not None
            and self.input_widget.ui_max > self.constraints.max_value
        ):
            raise ValueError("input_widget.ui_max cannot exceed constraints.max_value")
        if (
            self.input_widget.ui_max is not None
            and self.constraints.min_value is not None
            and self.input_widget.ui_max < self.constraints.min_value
        ):
            raise ValueError("input_widget.ui_max cannot be less than constraints.min_value")
        if (
            self.input_widget.ui_min is not None
            and self.constraints.max_value is not None
            and self.input_widget.ui_min > self.constraints.max_value
        ):
            raise ValueError("input_widget.ui_min cannot exceed constraints.max_value")

    def _validate_display_ranges(self) -> None:
        if not self.display_ranges:
            return
        total = len(self.display_ranges)
        prev_max: int | float | None = None
        for idx, dr in enumerate(self.display_ranges):
            if idx > 0 and dr.min is None:
                raise ValueError(
                    "only the first display_range may omit 'min' (unbounded lower tail)"
                )
            if idx < total - 1 and dr.max is None:
                raise ValueError(
                    "only the last display_range may omit 'max' (unbounded upper tail)"
                )

            if self.constraints:
                if self.constraints.min_value is not None:
                    if dr.min is not None and dr.min < self.constraints.min_value:
                        raise ValueError("display_range.min cannot be below constraints.min_value")
                    if dr.max is not None and dr.max <= self.constraints.min_value:
                        raise ValueError("display_range.max must be above constraints.min_value")
                if self.constraints.max_value is not None:
                    if dr.max is not None and dr.max > self.constraints.max_value:
                        raise ValueError("display_range.max cannot exceed constraints.max_value")
                    if dr.min is not None and dr.min >= self.constraints.max_value:
                        raise ValueError("display_range.min must be below constraints.max_value")

            if prev_max is not None and dr.min is not None and dr.min < prev_max:
                raise ValueError(
                    f"display_ranges must be strictly ordered and non-overlapping: "
                    f"range[{idx}].min ({dr.min}) < range[{idx - 1}].max ({prev_max})"
                )
            prev_max = dr.max

    def _validate_string_config(self) -> None:
        if (
            self.unit
            or self.permitted_values
            or self.numeric_presets
            or self.display_ranges
        ):
            raise ValueError(
                "string properties cannot define unit, permitted_values, numeric_presets, or display_ranges"
            )
        if self.constraints and any(
            x is not None
            for x in (
                self.constraints.min_value,
                self.constraints.max_value,
                self.constraints.decimal_places,
            )
        ):
            raise ValueError(
                "string properties cannot define numeric constraints (min_value/max_value/decimal_places)"
            )

    def _validate_examples(self) -> None:
        if not self.examples:
            return
        if self.value_type == "boolean":
            self._validate_boolean_examples()
        elif self.value_type == "enum":
            self._validate_enum_examples()
        elif self.value_type == "integer":
            self._validate_integer_examples()
        elif self.value_type == "decimal":
            self._validate_decimal_examples()
        elif self.value_type == "string":
            self._validate_string_examples()

    def _validate_boolean_examples(self) -> None:
        bv = (
            self.boolean_values
            if self.boolean_values is not None
            else BooleanValuesSpec()
        )
        allowed = {bv.true_value, bv.false_value}
        seen: set[str] = set()
        for ex in self.examples:
            if ex.value not in allowed:
                raise ValueError(
                    f"boolean example {ex.value!r} must match true_value or false_value ({sorted(allowed)})"
                )
            if ex.value in seen:
                raise ValueError(f"duplicate example value: {ex.value!r}")
            seen.add(ex.value)

    def _validate_enum_examples(self) -> None:
        allowed = {pv.value for pv in self.permitted_values}
        if not self.allow_multiple:
            seen_single: set[str] = set()
            for ex in self.examples:
                if ex.value not in allowed:
                    raise ValueError(
                        f"enum example {ex.value!r} is not in permitted_values"
                    )
                if ex.value in seen_single:
                    raise ValueError(f"duplicate example value: {ex.value!r}")
                seen_single.add(ex.value)
            return

        separator = self.multiple_separator or ","
        seen_multi: set[tuple[str, ...]] = set()
        for ex in self.examples:
            parts = ex.value.split(separator)
            for part in parts:
                if part not in allowed:
                    raise ValueError(
                        f"enum example {ex.value!r} contains value {part!r} not in permitted_values"
                    )
            if len(parts) != len(set(parts)):
                raise ValueError(
                    f"enum example {ex.value!r} contains duplicate selections"
                )
            selection_key = tuple(sorted(parts))
            if selection_key in seen_multi:
                raise ValueError(f"duplicate example value: {ex.value!r}")
            seen_multi.add(selection_key)

    def _validate_integer_examples(self) -> None:
        seen: set[int] = set()
        for ex in self.examples:
            if not RE_INTEGER_VALUE.fullmatch(ex.value):
                raise ValueError(
                    f"integer example {ex.value!r} must be a valid integer string"
                )
            num = int(ex.value)
            if self.constraints:
                if (
                    self.constraints.min_value is not None
                    and num < self.constraints.min_value
                ):
                    raise ValueError(
                        f"integer example {ex.value!r} is below constraints.min_value"
                    )
                if (
                    self.constraints.max_value is not None
                    and num > self.constraints.max_value
                ):
                    raise ValueError(
                        f"integer example {ex.value!r} exceeds constraints.max_value"
                    )
            if num in seen:
                raise ValueError(f"duplicate example value: {ex.value!r}")
            seen.add(num)

    def _validate_decimal_examples(self) -> None:
        seen: set[Decimal] = set()
        for ex in self.examples:
            if not RE_DECIMAL_VALUE.fullmatch(ex.value):
                raise ValueError(
                    f"decimal example {ex.value!r} must be a valid decimal string"
                )
            dec = Decimal(ex.value)
            if dec == 0 and ex.value.startswith("-"):
                raise ValueError(
                    f"decimal example {ex.value!r} cannot use negative zero"
                )
            if self.constraints:
                if self.constraints.min_value is not None and dec < Decimal(
                    str(self.constraints.min_value)
                ):
                    raise ValueError(
                        f"decimal example {ex.value!r} is below constraints.min_value"
                    )
                if self.constraints.max_value is not None and dec > Decimal(
                    str(self.constraints.max_value)
                ):
                    raise ValueError(
                        f"decimal example {ex.value!r} exceeds constraints.max_value"
                    )
                if (
                    self.constraints.decimal_places is not None
                    and not _fits_decimal_places(dec, self.constraints.decimal_places)
                ):
                    raise ValueError(
                        f"decimal example {ex.value!r} exceeds constraints.decimal_places={self.constraints.decimal_places}"
                    )
            if dec in seen:
                raise ValueError(f"duplicate example value: {ex.value!r}")
            seen.add(dec)

    def _validate_string_examples(self) -> None:
        compiled = (
            re.compile(self.constraints.pattern)
            if self.constraints and self.constraints.pattern is not None
            else None
        )
        seen: set[str] = set()
        for ex in self.examples:
            if self.constraints:
                if (
                    self.constraints.min_length is not None
                    and len(ex.value) < self.constraints.min_length
                ):
                    raise ValueError(
                        f"string example {ex.value!r} is shorter than constraints.min_length"
                    )
                if (
                    self.constraints.max_length is not None
                    and len(ex.value) > self.constraints.max_length
                ):
                    raise ValueError(
                        f"string example {ex.value!r} exceeds constraints.max_length"
                    )
                if compiled is not None and compiled.search(ex.value) is None:
                    raise ValueError(
                        f"string example {ex.value!r} does not match constraints.pattern"
                    )
            if ex.value in seen:
                raise ValueError(f"duplicate example value: {ex.value!r}")
            seen.add(ex.value)


class PropertySummary(VisualRef):
    """Lightweight documented-property summary for listing and search endpoints."""

    key: str
    name: LocalizedText
    description: LocalizedText
    value_type: Literal["boolean", "string", "integer", "decimal", "enum"]
    unit_symbol: str | None = Field(default=None, min_length=1, max_length=20)
    projects: list[ProjectName] = Field(min_length=1)
    categories: list[str]
    themes: list[str]

    @field_validator("key")
    @classmethod
    def check_key(cls, v: str) -> str:
        return _validate_property_key(v)

    @field_validator("projects")
    @classmethod
    def check_projects(cls, projects: list[ProjectName]) -> list[ProjectName]:
        return _validate_unique_items(projects, "projects")

    @field_validator("categories")
    @classmethod
    def check_categories(cls, categories: list[str]) -> list[str]:
        return _validate_taxonomy_tags(categories, "categories")

    @field_validator("themes")
    @classmethod
    def check_themes(cls, themes: list[str]) -> list[str]:
        return _validate_themes(themes)

    @model_validator(mode="after")
    def check_unit_symbol_type(self):
        if self.unit_symbol is not None and self.value_type not in (
            "integer",
            "decimal",
        ):
            raise ValueError(
                "unit_symbol is only applicable to 'integer' and 'decimal' properties"
            )
        return self


# Knowledge Panel models (aligned with PR #317)
class KnowledgePanelTableColumn(BaseModel):
    text: str
    type: str = "text"


class KnowledgePanelTableValue(BaseModel):
    text: str
    type: str = "text"


class KnowledgePanelTableRow(BaseModel):
    values: list[KnowledgePanelTableValue]


class KnowledgePanelTableElement(BaseModel):
    id: str
    columns: list[KnowledgePanelTableColumn]
    rows: list[KnowledgePanelTableRow]

    @model_validator(mode="after")
    def check_row_lengths(self):
        expected = len(self.columns)
        for idx, row in enumerate(self.rows):
            if len(row.values) != expected:
                raise ValueError(
                    f"table row {idx} has {len(row.values)} values, expected {expected}"
                )
        return self


class KnowledgePanelTextElement(BaseModel):
    html: str
    source_text: Optional[str] = None
    source_url: Optional[str] = None


class KnowledgePanelElement(BaseModel):
    element_type: str
    text_element: Optional[KnowledgePanelTextElement] = None
    table_element: Optional[KnowledgePanelTableElement] = None

    @model_validator(mode="after")
    def check_element_payload(self):
        if not self.element_type.strip():
            raise ValueError("element_type cannot be empty")
        if self.element_type == "text":
            if self.text_element is None or self.table_element is not None:
                raise ValueError(
                    "element_type='text' requires text_element and forbids table_element"
                )
        elif self.element_type == "table":
            if self.table_element is None or self.text_element is not None:
                raise ValueError(
                    "element_type='table' requires table_element and forbids text_element"
                )
        elif self.text_element is not None or self.table_element is not None:
            raise ValueError(
                f"element_type={self.element_type!r} cannot attach text_element or table_element"
            )
        return self


class KnowledgePanelTitleElement(BaseModel):
    title: str
    type: str = "h1"
    icon_url: Optional[str] = None


class KnowledgePanel(BaseModel):
    panel_id: str
    title_element: KnowledgePanelTitleElement
    elements: list[KnowledgePanelElement]
    topics: Optional[list[str]] = None
    level: Optional[str] = None
    size: Optional[str] = None
