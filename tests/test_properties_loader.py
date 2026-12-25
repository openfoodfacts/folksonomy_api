"""Tests for the YAML property documentation loader."""

from __future__ import annotations

import datetime
from pathlib import Path

import pytest
import yaml

import folksonomy.utils.properties as properties_module
from folksonomy.models import PropertyDocumentation, PropertySummary
from folksonomy.utils.properties import (
    DEFAULT_PROPERTIES_DIR,
    MAX_YAML_FILE_BYTES,
    PropertyDirectoryNotFoundError,
    PropertyLoaderError,
    PropertyNotFoundError,
    PropertyYamlLoader,
    load_properties,
    load_property,
    to_property_summary,
)


def _write_yaml(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _minimal_property_yaml(key: str, *, extra_lines: str = "") -> str:
    base = (
        f"schema_version: 1\n"
        f"key: {key}\n"
        f"name:\n"
        f"  en: Example {key}\n"
        f"description:\n"
        f"  en: Synthetic test description for {key}.\n"
        f"why_contribute:\n"
        f"  en: Synthetic test rationale for {key}.\n"
        f"references:\n"
        f"  open_food_facts_wiki: https://wiki.openfoodfacts.org/Folksonomy/Property/{key}\n"
        f"value_type: boolean\n"
        f"input_widget:\n"
        f"  type: toggle\n"
        f"  variant: switch\n"
    )
    if extra_lines:
        return base + extra_lines.lstrip("\n")
    return base


def _create_symlink_or_skip(link_path: Path, target_path: Path) -> None:
    try:
        link_path.symlink_to(target_path, target_is_directory=target_path.is_dir())
    except OSError as exc:
        pytest.skip(f"Symlink creation is not permitted in this environment: {exc}")


def test_default_properties_dir_uses_root_properties_not_data():
    assert DEFAULT_PROPERTIES_DIR.name == "properties"
    assert DEFAULT_PROPERTIES_DIR.parent.name != "data"


def test_load_single_property_flat_and_nested_plus_summary(tmp_path: Path):
    props_dir = tmp_path / "properties"
    _write_yaml(props_dir / "organic_flag.yaml", _minimal_property_yaml("organic_flag"))
    _write_yaml(
        props_dir / "nutrients" / "fat.yaml",
        (
            "schema_version: 1\n"
            "key: nutrients:fat\n"
            "name:\n"
            "  en: Fat\n"
            "description:\n"
            "  en: Fat content per 100g.\n"
            "why_contribute:\n"
            "  en: Helps compare nutritional values.\n"
            "references:\n"
            "  open_food_facts_wiki: https://wiki.openfoodfacts.org/Folksonomy/Property/nutrients:fat\n"
            "value_type: decimal\n"
            "unit:\n"
            "  symbol: g\n"
            "  name:\n"
            "    en: Grams\n"
            "input_widget:\n"
            "  type: number\n"
            "  variant: input\n"
            "themes:\n"
            "  - nutrition\n"
        ),
    )

    flat = load_property("organic_flag", props_dir)
    assert isinstance(flat, PropertyDocumentation)
    assert flat.key == "organic_flag"
    assert flat.boolean_values is not None
    assert flat.boolean_values.true_value == "yes"
    assert flat.boolean_values.false_value == "no"

    nested = load_property("nutrients:fat", props_dir)
    assert nested.key == "nutrients:fat"
    assert nested.unit is not None and nested.unit.symbol == "g"

    summary = to_property_summary(nested)
    assert isinstance(summary, PropertySummary)
    assert summary.key == "nutrients:fat"
    assert summary.unit_symbol == "g"
    assert summary.themes == ["nutrition"]


def test_load_properties_recursive_yaml_yml_deterministic_order_and_non_yaml_ignored(
    tmp_path: Path,
):
    props_dir = tmp_path / "properties"
    # Non-YAML documentation files alongside YAML definitions must be ignored.
    _write_yaml(props_dir / "README.md", "# Property Documentation\n")
    _write_yaml(props_dir / "notes.txt", "ignore me\n")

    # Create in intentionally unsorted order across .yaml and .yml files.
    keys = [
        "zeta:beta",
        "alpha:second",
        "middle",
        "alpha:first",
        "nested:deep:item",
    ]
    for idx, key in enumerate(keys):
        ext = ".yml" if idx % 2 == 1 else ".yaml"
        parts = key.split(":")
        rel = Path(*parts[:-1]) / f"{parts[-1]}{ext}"
        _write_yaml(props_dir / rel, _minimal_property_yaml(key))

    loaded = load_properties(props_dir)
    assert list(loaded.keys()) == sorted(keys)
    assert load_property("alpha:second", props_dir).key == "alpha:second"
    assert load_property("nested:deep:item", props_dir).key == "nested:deep:item"


def test_yaml12_boolean_loader_does_not_coerce_yaml11_strings_or_mutate_globals():
    raw = (
        "bool_true_lower: true\n"
        "bool_true_title: True\n"
        "bool_true_upper: TRUE\n"
        "bool_true_mixed: TrUe\n"
        "bool_false_lower: false\n"
        "bool_false_title: False\n"
        "bool_false_upper: FALSE\n"
        "bool_false_mixed: FaLsE\n"
        "str_yes: yes\n"
        "str_yes_title: Yes\n"
        "str_yes_upper: YES\n"
        "str_no: no\n"
        "str_no_title: No\n"
        "str_no_upper: NO\n"
        "str_on: on\n"
        "str_on_title: On\n"
        "str_off: off\n"
        "str_off_upper: OFF\n"
        "str_y: y\n"
        "str_n: n\n"
        "explicit_null: null\n"
        "tilde_null: ~\n"
        "languages:\n"
        "  en: Example\n"
        "  no: Eksempel\n"
    )
    parsed = yaml.load(raw, Loader=PropertyYamlLoader)

    for key in (
        "bool_true_lower",
        "bool_true_title",
        "bool_true_upper",
        "bool_true_mixed",
    ):
        assert parsed[key] is True

    for key in (
        "bool_false_lower",
        "bool_false_title",
        "bool_false_upper",
        "bool_false_mixed",
    ):
        assert parsed[key] is False

    expected_strings = {
        "str_yes": "yes",
        "str_yes_title": "Yes",
        "str_yes_upper": "YES",
        "str_no": "no",
        "str_no_title": "No",
        "str_no_upper": "NO",
        "str_on": "on",
        "str_on_title": "On",
        "str_off": "off",
        "str_off_upper": "OFF",
        "str_y": "y",
        "str_n": "n",
    }
    for key, expected in expected_strings.items():
        assert isinstance(parsed[key], str)
        assert parsed[key] == expected

    assert parsed["explicit_null"] is None
    assert parsed["tilde_null"] is None
    assert parsed["languages"] == {"en": "Example", "no": "Eksempel"}

    # PyYAML's global SafeLoader tables must remain untouched.
    assert yaml.safe_load("yes") is True
    assert yaml.safe_load("no") is False
    assert yaml.safe_load("on") is True
    assert yaml.safe_load("off") is False
    assert yaml.safe_load("12:30") == 750
    assert yaml.safe_load("2026-01-01") == datetime.date(2026, 1, 1)
    assert yaml.safe_load("1e-2") == "1e-2"
    assert yaml.safe_load("a: 1\na: 2") == {"a": 2}


def test_mapping_rejects_non_string_bool_int_collisions_and_duplicate_keys():
    for colliding_or_non_str in (
        "1: a\ntrue: b\n",
        "true: a\n1: b\n",
        "0: a\nfalse: b\n",
        "false: a\n0: b\n",
        "nested:\n  en: ok\n  true: bad\n",
        "[1, 2]: a\n",
    ):
        with pytest.raises(
            yaml.constructor.ConstructorError, match="mapping keys must be strings"
        ):
            yaml.load(colliding_or_non_str, Loader=PropertyYamlLoader)

    with pytest.raises(yaml.constructor.ConstructorError, match="found duplicate key 'a'"):
        yaml.load("a: 1\na: 2\n", Loader=PropertyYamlLoader)


def test_yaml12_scalar_resolution_scientific_dates_sexagesimal_and_non_finite(
    tmp_path: Path,
):
    raw = (
        "int_zero: 0\n"
        "int_neg_zero: -0\n"
        "int_pos_zero: +0\n"
        "int_pos: +42\n"
        "int_neg: -42\n"
        "sci_neg: 1e-2\n"
        "sci_pos: 1e5\n"
        "sci_signed: -2.5E+1\n"
        "float_lead_dot: .5\n"
        "float_trail_dot: 5.\n"
        "float_pos_dot: +.5\n"
        "float_neg_dot: -.5\n"
        "float_trail_exp: 5.e2\n"
        "float_lead_exp: .5e-2\n"
        "float_underscore: 1_000.5\n"
        "bad_dot: .\n"
        "bad_plus_dot: +.\n"
        "bad_minus_dot: -.\n"
        "bad_sci_dot: 1e5.\n"
        "lead_zero_dec: 010\n"
        "lead_zero_8: 08\n"
        "octal_12: 0o10\n"
        "octal_upper_bad: 0O10\n"
        "octal_plus_bad: +0o7\n"
        "hex_12: 0x1f\n"
        "hex_upper_bad: 0X1F\n"
        "hex_neg_bad: -0x1\n"
        "yaml11_bin: 0b101\n"
        "yaml11_underscore: 1_000\n"
        "sexag_1: 1:30\n"
        "sexag_2: 12:30\n"
        "sexag_3: 1:30:00\n"
        "sexag_float: 1:30.5\n"
        "iso_date: 2026-01-01\n"
        "iso_ts: 2026-01-01T12:00:00Z\n"
        "inf_pos: .inf\n"
        "inf_neg: -.inf\n"
        "nan_val: .nan\n"
        "null_word: null\n"
        "null_tilde: ~\n"
    )
    parsed = yaml.load(raw, Loader=PropertyYamlLoader)
    for k, expected in (
        ("int_zero", 0),
        ("int_neg_zero", 0),
        ("int_pos_zero", 0),
        ("int_pos", 42),
        ("int_neg", -42),
        ("lead_zero_dec", 10),
        ("lead_zero_8", 8),
        ("octal_12", 8),
        ("hex_12", 31),
    ):
        assert parsed[k] == expected and type(parsed[k]) is int

    for k, expected in (
        ("sci_neg", 0.01),
        ("sci_pos", 100000.0),
        ("sci_signed", -25.0),
        ("float_lead_dot", 0.5),
        ("float_trail_dot", 5.0),
        ("float_pos_dot", 0.5),
        ("float_neg_dot", -0.5),
        ("float_trail_exp", 500.0),
        ("float_lead_exp", 0.005),
    ):
        assert parsed[k] == expected and type(parsed[k]) is float

    for k, expected in (
        ("float_underscore", "1_000.5"),
        ("bad_dot", "."),
        ("bad_plus_dot", "+."),
        ("bad_minus_dot", "-."),
        ("bad_sci_dot", "1e5."),
        ("octal_upper_bad", "0O10"),
        ("octal_plus_bad", "+0o7"),
        ("hex_upper_bad", "0X1F"),
        ("hex_neg_bad", "-0x1"),
        ("yaml11_bin", "0b101"),
        ("yaml11_underscore", "1_000"),
        ("sexag_1", "1:30"),
        ("sexag_2", "12:30"),
        ("sexag_3", "1:30:00"),
        ("sexag_float", "1:30.5"),
        ("iso_date", "2026-01-01"),
        ("iso_ts", "2026-01-01T12:00:00Z"),
    ):
        assert parsed[k] == expected and type(parsed[k]) is str

    assert parsed["null_word"] is None
    assert parsed["null_tilde"] is None

    # End-to-end validation: integer property keeps actual int (never float),
    # scientific notation floats and unquoted ISO dates/colon strings load cleanly.
    props_dir = tmp_path / "properties"
    _write_yaml(
        props_dir / "int_prop.yaml",
        (
            "schema_version: 1\n"
            "key: int_prop\n"
            "name:\n  en: Integer Prop\n"
            "description:\n  en: Confirms YAML integers remain Python int.\n"
            "why_contribute:\n  en: Tests strict integer preservation.\n"
            "references:\n  open_food_facts_wiki: https://wiki.openfoodfacts.org/Folksonomy/Property/int_prop\n"
            "value_type: integer\n"
            "constraints:\n  min_value: 0\n  max_value: +100\n"
            "numeric_presets:\n  - value: 10\n    label:\n      en: Ten\n"
            "display_ranges:\n  - min: 0\n    max: 50\n    label:\n      en: Low\n"
            "input_widget:\n  type: number\n  variant: chips\n  ui_min: 0\n  ui_max: 100\n  ui_step: 5\n"
        ),
    )
    _write_yaml(
        props_dir / "decimal_sci.yaml",
        (
            "schema_version: 1\n"
            "key: decimal_sci\n"
            "name:\n  en: Sci Decimal\n"
            "description:\n  en: Supports YAML 1.2 scientific notation floats.\n"
            "why_contribute:\n  en: Tests 1e-2 and 1e5 numeric presets.\n"
            "references:\n  open_food_facts_wiki: https://wiki.openfoodfacts.org/Folksonomy/Property/decimal_sci\n"
            "value_type: decimal\n"
            "constraints:\n  min_value: 0\n  max_value: 1e5\n  decimal_places: 2\n"
            "numeric_presets:\n"
            "  - value: 1e-2\n    label:\n      en: One hundredth\n"
            "  - value: 1e5\n    label:\n      en: Max bound\n"
            "input_widget:\n  type: number\n  variant: chips\n"
        ),
    )
    _write_yaml(
        props_dir / "date_str.yaml",
        (
            "schema_version: 1\n"
            "key: date_str\n"
            "name:\n  en: Unquoted Date\n"
            "description:\n  en: Keeps unquoted dates and time strings as str.\n"
            "why_contribute:\n  en: Tests YAML 1.2 string preservation.\n"
            "references:\n  open_food_facts_wiki: https://wiki.openfoodfacts.org/Folksonomy/Property/date_str\n"
            "value_type: string\n"
            "examples:\n"
            "  - value: 2026-01-01\n    description:\n      en: Unquoted ISO date\n"
            "  - value: 12:30\n    description:\n      en: Unquoted colon string\n"
            "input_widget:\n  type: text\n  variant: date\n"
        ),
    )

    loaded = load_properties(props_dir)
    int_doc = loaded["int_prop"]
    assert int_doc.constraints is not None
    assert type(int_doc.constraints.min_value) is int
    assert type(int_doc.constraints.max_value) is int and int_doc.constraints.max_value == 100
    assert type(int_doc.numeric_presets[0].value) is int
    assert type(int_doc.display_ranges[0].min) is int
    assert type(int_doc.input_widget.ui_min) is int
    assert [p.value for p in loaded["decimal_sci"].numeric_presets] == [0.01, 100000.0]
    assert [ex.value for ex in loaded["date_str"].examples] == ["2026-01-01", "12:30"]

    # Sexagesimal 1:30 must remain a string and be rejected for numeric fields (never 90).
    sexag_num_dir = tmp_path / "sexag_num"
    _write_yaml(
        sexag_num_dir / "bad_int.yaml",
        (
            "schema_version: 1\nkey: bad_int\nname:\n  en: Bad\n"
            "description:\n  en: Bad\nwhy_contribute:\n  en: Bad\n"
            "references:\n  open_food_facts_wiki: https://wiki.openfoodfacts.org/Folksonomy/Property/bad_int\n"
            "value_type: integer\n"
            "numeric_presets:\n  - value: 1:30\n    label:\n      en: Typo\n"
            "input_widget:\n  type: number\n  variant: chips\n"
        ),
    )
    with pytest.raises(PropertyLoaderError, match="Invalid property documentation schema"):
        load_properties(sexag_num_dir)

    # .inf / -.inf / .nan must still be rejected by Pydantic FiniteNumber validation.
    for non_finite in (".inf", "-.inf", ".nan"):
        nf_dir = tmp_path / f"nf_{non_finite.strip('.-')}"
        _write_yaml(
            nf_dir / "nf.yaml",
            (
                "schema_version: 1\nkey: nf\nname:\n  en: NF\n"
                "description:\n  en: NF\nwhy_contribute:\n  en: NF\n"
                "references:\n  open_food_facts_wiki: https://wiki.openfoodfacts.org/Folksonomy/Property/nf\n"
                "value_type: decimal\n"
                f"constraints:\n  max_value: {non_finite}\n"
                "input_widget:\n  type: number\n  variant: input\n"
            ),
        )
        with pytest.raises(PropertyLoaderError, match="finite"):
            load_properties(nf_dir)
        with pytest.raises(PropertyLoaderError, match="finite"):
            load_property("nf", nf_dir)


def test_yaml12_unquoted_yes_no_work_end_to_end_in_property_doc(tmp_path: Path):
    props_dir = tmp_path / "properties"
    file_path = _write_yaml(
        props_dir / "sample_bool.yaml",
        (
            "schema_version: 1\n"
            "key: sample_bool\n"
            "name:\n"
            "  en: Sample Boolean\n"
            "  no: Eksempel boolsk\n"
            "description:\n"
            "  en: Uses unquoted yes/no stored tokens.\n"
            "why_contribute:\n"
            "  en: Tests YAML 1.2 string preservation.\n"
            "references:\n"
            "  open_food_facts_wiki: https://wiki.openfoodfacts.org/Folksonomy/Property/sample_bool\n"
            "value_type: boolean\n"
            "boolean_values:\n"
            "  true_value: yes\n"
            "  false_value: no\n"
            "examples:\n"
            "  - value: yes\n"
            "    description:\n"
            "      en: Positive case.\n"
            "  - value: no\n"
            "    description:\n"
            "      en: Negative case.\n"
            "input_widget:\n"
            "  type: toggle\n"
            "  variant: switch\n"
            "  allow_custom: false\n"
        ),
    )

    doc = load_property("sample_bool", props_dir)
    assert doc.name["no"] == "Eksempel boolsk"
    assert doc.boolean_values is not None
    assert doc.boolean_values.true_value == "yes"
    assert doc.boolean_values.false_value == "no"
    assert [ex.value for ex in doc.examples] == ["yes", "no"]
    assert file_path.exists()


@pytest.mark.parametrize(
    ("filename", "content", "expected_error"),
    [
        ("empty.yaml", "", "Empty YAML document"),
        ("comments.yaml", "# only a comment\n   \n", "Empty YAML document"),
        ("null_doc.yml", "null\n", "Empty YAML document"),
        ("list_root.yaml", "- item1\n- item2\n", "YAML root must be a mapping"),
        ("scalar_root.yaml", "just a string\n", "YAML root must be a mapping"),
        ("int_root.yml", "42\n", "YAML root must be a mapping"),
        ("non_str_key.yaml", "1: value\n", "mapping keys must be strings"),
    ],
)
def test_rejects_empty_and_non_mapping_yaml_roots(
    tmp_path: Path, filename: str, content: str, expected_error: str
):
    props_dir = tmp_path / "properties"
    bad_file = _write_yaml(props_dir / filename, content)

    with pytest.raises(PropertyLoaderError, match=expected_error) as exc_info:
        load_properties(props_dir)
    assert str(bad_file) in str(exc_info.value)

    stem = Path(filename).stem
    with pytest.raises(PropertyLoaderError, match=expected_error):
        load_property(stem, props_dir)


def test_rejects_malformed_yaml_duplicate_yaml_keys_and_bad_utf8(tmp_path: Path):
    props_dir = tmp_path / "properties"
    malformed = _write_yaml(props_dir / "bad_syntax.yaml", "key: [unclosed\n")
    with pytest.raises(PropertyLoaderError, match="Malformed YAML") as exc_info:
        load_properties(props_dir)
    assert str(malformed) in str(exc_info.value)

    props_multi_doc = tmp_path / "props_multi_doc"
    multi_doc_file = _write_yaml(
        props_multi_doc / "multi.yaml",
        _minimal_property_yaml("multi") + "---\nother: value\n",
    )
    with pytest.raises(PropertyLoaderError, match="Malformed YAML") as multi_exc:
        load_properties(props_multi_doc)
    assert str(multi_doc_file) in str(multi_exc.value)

    props_dup_yaml_key = tmp_path / "props_dup_key"
    dup_key_file = _write_yaml(
        props_dup_yaml_key / "dup_field.yaml",
        _minimal_property_yaml("dup_field") + "key: dup_field\n",
    )
    with pytest.raises(PropertyLoaderError, match="duplicate key") as dup_exc:
        load_properties(props_dup_yaml_key)
    assert str(dup_key_file) in str(dup_exc.value)

    props_bad_utf8 = tmp_path / "props_bad_utf8"
    props_bad_utf8.mkdir(parents=True)
    bad_bytes_file = props_bad_utf8 / "bad_bytes.yaml"
    bad_bytes_file.write_bytes(b"\xff\xfe\x00key: bad_bytes\n")
    with pytest.raises(PropertyLoaderError, match="Failed to read") as utf8_exc:
        load_properties(props_bad_utf8)
    assert str(bad_bytes_file) in str(utf8_exc.value)


def test_rejects_invalid_pydantic_schema_fields(tmp_path: Path):
    props_dir = tmp_path / "properties"
    bad_file = _write_yaml(
        props_dir / "bad_schema.yaml",
        _minimal_property_yaml(
            "bad_schema",
            extra_lines="unexpected_unknown_field: nope\n",
        ),
    )

    with pytest.raises(
        PropertyLoaderError, match="Invalid property documentation schema"
    ) as exc_info:
        load_properties(props_dir)
    assert str(bad_file) in str(exc_info.value)

    with pytest.raises(PropertyLoaderError, match="Invalid property documentation schema"):
        load_property("bad_schema", props_dir)


def test_rejects_path_key_and_declared_key_mismatch(tmp_path: Path):
    props_dir = tmp_path / "properties"
    bad_file = _write_yaml(
        props_dir / "nutrients" / "fat.yaml",
        _minimal_property_yaml("nutrients:sugar"),
    )

    with pytest.raises(PropertyLoaderError, match="Property key mismatch") as exc_info:
        load_properties(props_dir)
    assert str(bad_file) in str(exc_info.value)

    with pytest.raises(PropertyLoaderError, match="Property key mismatch"):
        load_property("nutrients:fat", props_dir)


def test_rejects_invalid_derived_keys_and_windows_reserved_segments(tmp_path: Path):
    props_bad_name = tmp_path / "props_bad_name"
    _write_yaml(props_bad_name / "foo.bar.yaml", _minimal_property_yaml("foo"))
    with pytest.raises(PropertyLoaderError, match="Invalid property key"):
        load_properties(props_bad_name)

    props_upper = tmp_path / "props_upper"
    _write_yaml(props_upper / "Color.yaml", _minimal_property_yaml("color"))
    with pytest.raises(PropertyLoaderError, match="Invalid property key"):
        load_properties(props_upper)
    # Must match exact filename case even on case-insensitive Windows filesystems.
    with pytest.raises(PropertyNotFoundError):
        load_property("color", props_upper)

    props_reserved = tmp_path / "props_reserved"
    _write_yaml(props_reserved / "sub" / "con.yaml", _minimal_property_yaml("sub:con"))
    with pytest.raises(PropertyLoaderError, match="reserved on Windows"):
        load_properties(props_reserved)

    # On POSIX filesystems ':' is legal in filenames, but must be rejected for portability.
    try:
        colon_file = _write_yaml(
            tmp_path / "props_colon" / "a:b.yaml", _minimal_property_yaml("a:b")
        )
    except OSError:
        colon_file = None
    if colon_file is not None:
        with pytest.raises(PropertyLoaderError, match="cannot contain ':'"):
            load_properties(tmp_path / "props_colon")


def test_rejects_duplicate_files_for_same_key_across_yaml_and_yml(tmp_path: Path):
    props_dir = tmp_path / "properties"
    yaml_file = _write_yaml(
        props_dir / "nutrients" / "fat.yaml", _minimal_property_yaml("nutrients:fat")
    )
    yml_file = _write_yaml(
        props_dir / "nutrients" / "fat.yml", _minimal_property_yaml("nutrients:fat")
    )

    with pytest.raises(PropertyLoaderError, match="Duplicate files") as all_exc:
        load_properties(props_dir)
    assert str(yaml_file) in str(all_exc.value)
    assert str(yml_file) in str(all_exc.value)

    with pytest.raises(PropertyLoaderError, match="Duplicate files") as single_exc:
        load_property("nutrients:fat", props_dir)
    assert str(yaml_file) in str(single_exc.value)
    assert str(yml_file) in str(single_exc.value)


def test_missing_directory_and_missing_property_raise_explicit_errors(tmp_path: Path):
    missing_dir = tmp_path / "does_not_exist"
    with pytest.raises(PropertyDirectoryNotFoundError, match="does not exist"):
        load_properties(missing_dir)
    with pytest.raises(FileNotFoundError):
        load_property("organic_flag", missing_dir)

    not_a_dir = _write_yaml(tmp_path / "not_a_dir.yaml", "key: x\n")
    with pytest.raises(PropertyDirectoryNotFoundError, match="not a directory"):
        load_properties(not_a_dir)
    with pytest.raises(PropertyDirectoryNotFoundError, match="not a directory"):
        load_property("x", not_a_dir)

    empty_dir = tmp_path / "empty_props"
    empty_dir.mkdir()
    assert load_properties(empty_dir) == {}
    with pytest.raises(PropertyNotFoundError, match="unknown:prop"):
        load_property("unknown:prop", empty_dir)


@pytest.mark.parametrize(
    "bad_key",
    [
        "../secret",
        "..\\secret",
        "nutrients:..:secret",
        "../nutrients:fat",
        "/etc/passwd",
        "nutrients/fat",
        "nutrients\\fat",
        "C:\\temp\\secret",
        "secret\x00.yaml",
        "",
        "   ",
        "con",
        "nutrients:aux:fat",
    ],
)
def test_rejects_directory_traversal_and_invalid_lookup_keys(
    tmp_path: Path, bad_key: str
):
    props_dir = tmp_path / "properties"
    _write_yaml(props_dir / "organic.yaml", _minimal_property_yaml("organic"))
    _write_yaml(tmp_path / "secret.yaml", _minimal_property_yaml("secret"))

    with pytest.raises(PropertyLoaderError):
        load_property(bad_key, props_dir)


def test_rejects_file_and_directory_symlinks_escaping_properties_dir(tmp_path: Path):
    outside_dir = tmp_path / "outside"
    outside_file = _write_yaml(
        outside_dir / "secret.yaml", _minimal_property_yaml("secret")
    )

    # 1. File symlink pointing outside properties directory
    props_file_link = tmp_path / "props_file_link"
    props_file_link.mkdir()
    _create_symlink_or_skip(props_file_link / "secret.yaml", outside_file)

    with pytest.raises(PropertyLoaderError, match="escapes properties directory"):
        load_properties(props_file_link)
    with pytest.raises(PropertyLoaderError, match="escapes properties directory"):
        load_property("secret", props_file_link)

    # 2. Directory symlink pointing outside properties directory
    props_dir_link = tmp_path / "props_dir_link"
    props_dir_link.mkdir()
    _create_symlink_or_skip(props_dir_link / "nested", outside_dir)

    with pytest.raises(PropertyLoaderError, match="escapes properties directory"):
        load_properties(props_dir_link)
    with pytest.raises(PropertyLoaderError, match="escapes properties directory"):
        load_property("nested:secret", props_dir_link)

    # 3. Broken symlink inside properties directory
    props_broken = tmp_path / "props_broken"
    props_broken.mkdir()
    _create_symlink_or_skip(props_broken / "dangling.yaml", outside_dir / "missing.yaml")

    with pytest.raises(PropertyLoaderError, match="Cannot resolve path"):
        load_properties(props_broken)
    with pytest.raises(PropertyLoaderError, match="Cannot resolve path"):
        load_property("dangling", props_broken)


def test_rejects_internal_symlinks_regardless_of_directory_ordering(tmp_path: Path):
    # 1. Self-referential directory cycle inside properties directory must fail explicitly.
    props_cycle = tmp_path / "props_cycle"
    sub = props_cycle / "sub"
    _write_yaml(sub / "item.yaml", _minimal_property_yaml("sub:item"))
    _create_symlink_or_skip(sub / "loop", props_cycle)
    with pytest.raises(PropertyLoaderError, match="Symlinks are not allowed"):
        load_properties(props_cycle)
    with pytest.raises(PropertyLoaderError, match="Symlinks are not allowed"):
        load_property("sub:loop:sub:item", props_cycle)

    # 2. Internal file symlink must be rejected by both bulk and single loaders.
    props_file_alias = tmp_path / "props_file_alias"
    real_sub = props_file_alias / "sub"
    _write_yaml(real_sub / "item.yaml", _minimal_property_yaml("sub:item"))
    _create_symlink_or_skip(props_file_alias / "alias.yaml", real_sub / "item.yaml")
    with pytest.raises(PropertyLoaderError, match="Symlinks are not allowed"):
        load_properties(props_file_alias)
    with pytest.raises(PropertyLoaderError, match="Symlinks are not allowed"):
        load_property("alias", props_file_alias)

    # 3. Internal directory symlinks must never be silently skipped regardless of name order.
    for real_name, link_name in (("z_real", "a_link"), ("a_real", "z_link")):
        root_dir = tmp_path / f"order_{link_name}"
        _write_yaml(
            root_dir / real_name / "item.yaml",
            _minimal_property_yaml(f"{real_name}:item"),
        )
        _create_symlink_or_skip(root_dir / link_name, root_dir / real_name)

        with pytest.raises(PropertyLoaderError, match="Symlinks are not allowed"):
            load_properties(root_dir)
        with pytest.raises(PropertyLoaderError, match="Symlinks are not allowed"):
            load_property(f"{link_name}:item", root_dir)
        # Direct lookup of the non-symlink path still succeeds cleanly.
        assert load_property(f"{real_name}:item", root_dir).key == f"{real_name}:item"


def test_handles_utf8_bom_merge_keys_and_cyclic_list_aliases(tmp_path: Path):
    # 1. UTF-8 BOM-prefixed YAML file loads cleanly.
    props_bom = tmp_path / "props_bom"
    props_bom.mkdir()
    bom_file = props_bom / "bom_prop.yaml"
    bom_file.write_bytes(b"\xef\xbb\xbf" + _minimal_property_yaml("bom_prop").encode("utf-8"))
    assert load_properties(props_bom)["bom_prop"].key == "bom_prop"
    assert load_property("bom_prop", props_bom).key == "bom_prop"

    # 2. Cyclic list aliases are rejected cleanly without RecursionError.
    props_cyclic = tmp_path / "props_cyclic"
    cyclic_file = _write_yaml(
        props_cyclic / "cyclic.yaml",
        _minimal_property_yaml("cyclic", extra_lines="themes: &loop\n  - *loop\n"),
    )
    with pytest.raises(PropertyLoaderError, match="Invalid property documentation schema") as cyc_exc:
        load_properties(props_cyclic)
    assert str(cyclic_file) in str(cyc_exc.value)
    with pytest.raises(PropertyLoaderError, match="Invalid property documentation schema"):
        load_property("cyclic", props_cyclic)

    # 3. YAML merge key (<<): non-overlapping merge succeeds; overriding inherited key fails.
    merge_ok = yaml.load(
        "base: &b\n  fr: Exemple\nname:\n  <<: *b\n  en: Example\n",
        Loader=PropertyYamlLoader,
    )
    assert merge_ok["name"] == {"fr": "Exemple", "en": "Example"}

    with pytest.raises(yaml.constructor.ConstructorError, match="found duplicate key 'fr'"):
        yaml.load(
            "base: &b\n  fr: Base\nname:\n  <<: *b\n  fr: Override\n",
            Loader=PropertyYamlLoader,
        )


def test_to_property_summary_for_boolean_enum_string_and_copy_independence(
    tmp_path: Path,
):
    props_dir = tmp_path / "properties"
    _write_yaml(
        props_dir / "flag_prop.yaml",
        _minimal_property_yaml("flag_prop", extra_lines="themes:\n  - quality\n"),
    )
    _write_yaml(
        props_dir / "enum_prop.yaml",
        (
            "schema_version: 1\nkey: enum_prop\nname:\n  en: Enum Prop\n"
            "description:\n  en: Enum desc\nwhy_contribute:\n  en: Why\n"
            "icon: off:tag\n"
            "image_url: https://static.openfoodfacts.org/images/tag.png\n"
            "references:\n  open_food_facts_wiki: https://wiki.openfoodfacts.org/Folksonomy/Property/enum_prop\n"
            "value_type: enum\n"
            "permitted_values:\n  - value: a\n    label:\n      en: Option A\n"
            "input_widget:\n  type: select\n  variant: dropdown\n"
            "applicability:\n  projects:\n    - openfoodfacts\n    - openbeautyfacts\n"
            "  categories:\n    - en:spices\n"
            "themes:\n  - taste\n"
        ),
    )
    _write_yaml(
        props_dir / "text_prop.yaml",
        (
            "schema_version: 1\nkey: text_prop\nname:\n  en: Text Prop\n"
            "description:\n  en: Text desc\nwhy_contribute:\n  en: Why\n"
            "references:\n  open_food_facts_wiki: https://wiki.openfoodfacts.org/Folksonomy/Property/text_prop\n"
            "value_type: string\n"
            "input_widget:\n  type: text\n  variant: input\n"
        ),
    )

    docs = load_properties(props_dir)
    bool_sum = to_property_summary(docs["flag_prop"])
    enum_sum = to_property_summary(docs["enum_prop"])
    str_sum = to_property_summary(docs["text_prop"])

    assert bool_sum.unit_symbol is None
    assert bool_sum.projects == ["openfoodfacts"]
    assert enum_sum.unit_symbol is None
    assert enum_sum.icon == "off:tag"
    assert str(enum_sum.image_url) == "https://static.openfoodfacts.org/images/tag.png"
    assert enum_sum.categories == ["en:spices"]
    assert str_sum.unit_symbol is None

    # Mutating returned summary lists must not mutate the source PropertyDocumentation.
    enum_sum.projects.append("openpetfoodfacts")
    enum_sum.categories.append("en:beverages")
    enum_sum.themes.append("mutated")
    assert docs["enum_prop"].applicability.projects == ["openfoodfacts", "openbeautyfacts"]
    assert docs["enum_prop"].applicability.categories == ["en:spices"]
    assert docs["enum_prop"].themes == ["taste"]


def test_filename_policy_uppercase_extensions_and_whitespace_names(tmp_path: Path):
    # Intended policy: .yaml/.yml extensions are recognized case-insensitively,
    # exact stem/directory case is enforced, and whitespace in filenames is rejected.
    props_upper_ext = tmp_path / "props_upper_ext"
    _write_yaml(props_upper_ext / "upper_a.YAML", _minimal_property_yaml("upper_a"))
    _write_yaml(props_upper_ext / "upper_b.YML", _minimal_property_yaml("upper_b"))
    loaded = load_properties(props_upper_ext)
    assert list(loaded.keys()) == ["upper_a", "upper_b"]
    assert load_property("upper_a", props_upper_ext).key == "upper_a"
    assert load_property("upper_b", props_upper_ext).key == "upper_b"

    # Mixed .yaml and .YML for same key still fails duplicate check cleanly.
    props_dup_ext = tmp_path / "props_dup_ext"
    _write_yaml(props_dup_ext / "dup.yaml", _minimal_property_yaml("dup"))
    _write_yaml(props_dup_ext / "dup.YML", _minimal_property_yaml("dup"))
    with pytest.raises(PropertyLoaderError, match="Duplicate files"):
        load_properties(props_dup_ext)
    with pytest.raises(PropertyLoaderError, match="Duplicate files"):
        load_property("dup", props_dup_ext)

    # Leading/trailing spaces in filename or directory segment must fail both loaders.
    for rel in (" spaced.yaml", "trailing .yaml", " dir/item.yaml"):
        ws_dir = tmp_path / f"ws_{rel.strip().replace('/', '_')}"
        _write_yaml(ws_dir / rel, _minimal_property_yaml("spaced"))
        with pytest.raises(PropertyLoaderError, match="Invalid property key"):
            load_properties(ws_dir)
    with pytest.raises(PropertyLoaderError):
        load_property(" spaced", tmp_path / "props_upper_ext")


def test_explicit_yaml_tags_bool_int_float_and_underscore_rejection(tmp_path: Path):
    # Valid explicit YAML 1.2 tags work.
    assert yaml.load("v: !!bool true\n", Loader=PropertyYamlLoader) == {"v": True}
    assert yaml.load("v: !!bool FALSE\n", Loader=PropertyYamlLoader) == {"v": False}
    assert yaml.load("v: !!int 010\n", Loader=PropertyYamlLoader) == {"v": 10}
    res_f = yaml.load("v: !!float 42\n", Loader=PropertyYamlLoader)
    assert res_f == {"v": 42.0} and type(res_f["v"]) is float

    # Explicit non-1.2 booleans, malformed !!int / !!float, and underscore numeric tags raise ConstructorError.
    for bad_tag_yaml in (
        "v: !!bool yes\n",
        "v: !!bool no\n",
        "v: !!bool on\n",
        "v: !!bool bogus\n",
        "v: !!int not_int\n",
        "v: !!int 1_000\n",
        "v: !!int 1:30\n",
        "v: !!float not_float\n",
        "v: !!float 1_000.5\n",
        "v: !!float inf\n",
    ):
        with pytest.raises(yaml.constructor.ConstructorError):
            yaml.load(bad_tag_yaml, Loader=PropertyYamlLoader)

    # Stock SafeLoader explicit !!bool yes must remain unaffected.
    assert yaml.safe_load("v: !!bool yes\n") == {"v": True}

    # Loader converts all explicit tag ConstructorErrors into PropertyLoaderError with source_path.
    for name, snippet in (
        ("bad_int", "schema_version: !!int not_int\n"),
        ("under_int", "schema_version: !!int 1_000\n"),
        ("bad_float", "v: !!float not_float\n"),
        ("under_float", "v: !!float 1_000.5\n"),
        ("bad_bool", "v: !!bool yes\n"),
    ):
        props_dir = tmp_path / f"tag_{name}"
        bad_file = _write_yaml(
            props_dir / f"{name}.yaml",
            snippet + _minimal_property_yaml(name).replace("schema_version: 1\n", ""),
        )
        with pytest.raises(PropertyLoaderError, match="Malformed YAML") as all_exc:
            load_properties(props_dir)
        assert str(bad_file) in str(all_exc.value)
        assert all_exc.value.source_path == bad_file

        with pytest.raises(PropertyLoaderError, match="Malformed YAML") as one_exc:
            load_property(name, props_dir)
        assert str(bad_file) in str(one_exc.value)


def test_deeply_nested_yaml_and_file_size_limit_raise_property_loader_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # 1. Deep nesting (both block mapping and flow sequence) raises PropertyLoaderError, never RecursionError.
    block_deep = "".join(("  " * i) + "k:\n" for i in range(600)) + ("  " * 600) + "1\n"
    flow_deep = ("[" * 600) + "1" + ("]" * 600) + "\n"
    for idx, deep_content in enumerate((block_deep, flow_deep)):
        props_dir = tmp_path / f"deep_{idx}"
        deep_file = _write_yaml(props_dir / "deep.yaml", deep_content)
        with pytest.raises(PropertyLoaderError, match="recursion depth") as exc_info:
            load_properties(props_dir)
        assert str(deep_file) in str(exc_info.value)
        assert exc_info.value.source_path == deep_file

        with pytest.raises(PropertyLoaderError, match="recursion depth"):
            load_property("deep", props_dir)

    # 2. Oversized file exceeds MAX_YAML_FILE_BYTES before loading.
    props_size = tmp_path / "props_size"
    big_file = _write_yaml(props_size / "big.yaml", _minimal_property_yaml("big"))
    small_limit = len(big_file.read_bytes()) - 1
    monkeypatch.setattr(properties_module, "MAX_YAML_FILE_BYTES", small_limit)

    with pytest.raises(PropertyLoaderError, match="exceeds maximum allowed size") as size_exc:
        load_properties(props_size)
    assert str(big_file) in str(size_exc.value)
    assert size_exc.value.source_path == big_file

    with pytest.raises(PropertyLoaderError, match="exceeds maximum allowed size"):
        load_property("big", props_size)

    # Sanity check default cap is intact outside monkeypatch (512 KiB).
    assert MAX_YAML_FILE_BYTES == 512 * 1024


def test_default_properties_dir_none_behavior_for_both_loaders(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    missing_default = tmp_path / "missing_default_properties"
    monkeypatch.setattr(properties_module, "DEFAULT_PROPERTIES_DIR", missing_default)

    with pytest.raises(PropertyDirectoryNotFoundError, match="does not exist"):
        load_properties()
    with pytest.raises(PropertyDirectoryNotFoundError, match="does not exist"):
        load_property("organic")

    valid_default = tmp_path / "default_properties"
    _write_yaml(valid_default / "organic.yaml", _minimal_property_yaml("organic"))
    monkeypatch.setattr(properties_module, "DEFAULT_PROPERTIES_DIR", valid_default)

    assert list(load_properties().keys()) == ["organic"]
    assert load_property("organic").key == "organic"


def test_yaml_scalar_value_error_wrapped_with_source_and_cause(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    props_dir = tmp_path / "props_value_error"
    bad_file = _write_yaml(props_dir / "bad_scalar.yaml", _minimal_property_yaml("bad_scalar"))
    original_error = ValueError("scalar conversion failed")

    def _raise_value_error(_stream, Loader=None):  # noqa: N803
        raise original_error

    monkeypatch.setattr(yaml, "load", _raise_value_error)

    with pytest.raises(PropertyLoaderError, match="Malformed YAML scalar value") as all_exc:
        load_properties(props_dir)
    assert str(bad_file) in str(all_exc.value)
    assert all_exc.value.source_path == bad_file
    assert all_exc.value.__cause__ is original_error

    with pytest.raises(PropertyLoaderError, match="Malformed YAML scalar value") as one_exc:
        load_property("bad_scalar", props_dir)
    assert str(bad_file) in str(one_exc.value)
    assert one_exc.value.source_path == bad_file
    assert one_exc.value.__cause__ is original_error


def test_invalid_yaml_timestamp_scalar_wrapped_in_property_loader_error(tmp_path: Path):
    props_dir = tmp_path / "props_bad_timestamp"
    content = _minimal_property_yaml("bad_timestamp").replace(
        "description:\n  en: Synthetic test description for bad_timestamp.\n",
        "description: !!timestamp 2026-02-30\n",
    )
    bad_file = _write_yaml(props_dir / "bad_timestamp.yaml", content)

    with pytest.raises(PropertyLoaderError, match="Malformed YAML scalar value") as exc_info:
        load_properties(props_dir)
    assert exc_info.value.source_path == bad_file
    assert str(bad_file) in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, ValueError)
    assert "day is out of range for month" in str(exc_info.value.__cause__)
