"""YAML-based documentation loader for Folksonomy properties."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from ..models import (
    PropertyDocumentation,
    PropertySummary,
    _validate_property_key,
)

DEFAULT_PROPERTIES_DIR = Path(__file__).resolve().parent.parent.parent / "properties"
SUPPORTED_YAML_EXTENSIONS = frozenset({".yaml", ".yml"})
MAX_YAML_FILE_BYTES = 512 * 1024  # 512 KiB safety cap for Git-managed property docs
_YAML12_BOOL_PATTERN = re.compile(r"^(?:true|false)$", re.IGNORECASE)
_YAML12_INT_PATTERN = re.compile(r"^(?:[-+]?[0-9]+|0o[0-7]+|0x[0-9a-fA-F]+)$")
_EXPLICIT_INT_AS_FLOAT_PATTERN = re.compile(r"^[-+]?[0-9]+$")
_YAML12_FLOAT_PATTERN = re.compile(
    r"^(?:"
    r"[-+]?(?:\.[0-9]+|[0-9]+\.[0-9]*)(?:[eE][-+]?[0-9]+)?"
    r"|[-+]?[0-9]+[eE][-+]?[0-9]+"
    r"|[-+]?\.(?:inf|Inf|INF)"
    r"|\.(?:nan|NaN|NAN)"
    r")$"
)
_REPLACED_YAML11_TAGS = frozenset(
    {
        "tag:yaml.org,2002:bool",
        "tag:yaml.org,2002:int",
        "tag:yaml.org,2002:float",
        "tag:yaml.org,2002:timestamp",
    }
)


class PropertyLoaderError(ValueError):
    """Raised when property YAML discovery, parsing, or validation fails."""

    def __init__(self, message: str, *, source_path: Path | None = None) -> None:
        self.source_path = source_path
        super().__init__(message)


class PropertyDirectoryNotFoundError(PropertyLoaderError, FileNotFoundError):
    """Raised when the configured properties directory is missing or not a directory."""


class PropertyNotFoundError(PropertyLoaderError, FileNotFoundError):
    """Raised when a requested property key has no corresponding YAML file."""


class PropertyYamlLoader(yaml.SafeLoader):
    """Safe YAML loader implementing YAML 1.2 scalar resolution without global mutation."""


# Copy SafeLoader resolver buckets deeply so global PyYAML tables remain untouched.
PropertyYamlLoader.yaml_implicit_resolvers = {
    first_char: [
        (tag, regexp)
        for tag, regexp in resolvers
        if tag not in _REPLACED_YAML11_TAGS
    ]
    for first_char, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
PropertyYamlLoader.add_implicit_resolver(
    "tag:yaml.org,2002:bool",
    _YAML12_BOOL_PATTERN,
    ["t", "T", "f", "F"],
)
PropertyYamlLoader.add_implicit_resolver(
    "tag:yaml.org,2002:int",
    _YAML12_INT_PATTERN,
    ["-", "+", *list("0123456789")],
)
PropertyYamlLoader.add_implicit_resolver(
    "tag:yaml.org,2002:float",
    _YAML12_FLOAT_PATTERN,
    ["-", "+", ".", *list("0123456789")],
)


def _construct_yaml12_bool(loader: PropertyYamlLoader, node: yaml.ScalarNode) -> bool:
    """Construct YAML 1.2 booleans only (true/false, case-insensitive)."""
    value = loader.construct_scalar(node)
    lowered = value.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    raise yaml.constructor.ConstructorError(
        None,
        None,
        f"expected a YAML 1.2 boolean ('true' or 'false'), found {value!r}",
        node.start_mark,
    )


def _construct_yaml12_int(loader: PropertyYamlLoader, node: yaml.ScalarNode) -> int:
    """Construct YAML 1.2 Core Schema integers (decimal, 0o octal, 0x hex)."""
    value = loader.construct_scalar(node)
    if not _YAML12_INT_PATTERN.fullmatch(value):
        raise yaml.constructor.ConstructorError(
            None,
            None,
            f"expected a YAML 1.2 integer, found {value!r}",
            node.start_mark,
        )
    try:
        if value.startswith("0x"):
            return int(value[2:], 16)
        if value.startswith("0o"):
            return int(value[2:], 8)
        return int(value, 10)
    except ValueError as exc:
        raise yaml.constructor.ConstructorError(
            None,
            None,
            f"invalid YAML 1.2 integer {value!r}: {exc}",
            node.start_mark,
        ) from exc


def _construct_yaml12_float(loader: PropertyYamlLoader, node: yaml.ScalarNode) -> float:
    """Construct YAML 1.2 Core Schema floats including scientific notation."""
    value = loader.construct_scalar(node)
    if not (
        _YAML12_FLOAT_PATTERN.fullmatch(value)
        or _EXPLICIT_INT_AS_FLOAT_PATTERN.fullmatch(value)
    ):
        raise yaml.constructor.ConstructorError(
            None,
            None,
            f"expected a YAML 1.2 float, found {value!r}",
            node.start_mark,
        )
    lowered = value.lower()
    if lowered in (".inf", "+.inf"):
        return float("inf")
    if lowered == "-.inf":
        return float("-inf")
    if lowered == ".nan":
        return float("nan")
    try:
        return float(lowered)
    except ValueError as exc:
        raise yaml.constructor.ConstructorError(
            None,
            None,
            f"invalid YAML 1.2 float {value!r}: {exc}",
            node.start_mark,
        ) from exc


def _construct_unique_mapping(
    loader: PropertyYamlLoader,
    node: yaml.MappingNode,
    deep: bool = False,
) -> dict[str, Any]:
    """Construct a YAML mapping with unique string-only keys.

    Merge-key (``<<``) overrides are intentionally rejected as duplicates so
    inherited keys cannot be silently shadowed.
    """
    if not isinstance(node, yaml.MappingNode):
        raise yaml.constructor.ConstructorError(
            None,
            None,
            f"expected a mapping node, but found {node.id}",
            node.start_mark,
        )
    loader.flatten_mapping(node)
    mapping: dict[str, Any] = {}
    seen_keys: set[str] = set()
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if not isinstance(key, str):
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"mapping keys must be strings, found {type(key).__name__} ({key!r})",
                key_node.start_mark,
            )
        if key in seen_keys:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"found duplicate key {key!r}",
                key_node.start_mark,
            )
        seen_keys.add(key)
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


PropertyYamlLoader.add_constructor("tag:yaml.org,2002:bool", _construct_yaml12_bool)
PropertyYamlLoader.add_constructor("tag:yaml.org,2002:int", _construct_yaml12_int)
PropertyYamlLoader.add_constructor("tag:yaml.org,2002:float", _construct_yaml12_float)
PropertyYamlLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


def _resolve_properties_dir(properties_dir: Path | str | None) -> Path:
    """Validate and resolve the root properties documentation directory."""
    target = (
        DEFAULT_PROPERTIES_DIR if properties_dir is None else Path(properties_dir)
    )
    if not target.exists():
        raise PropertyDirectoryNotFoundError(
            f"Properties directory does not exist: {target}",
            source_path=target,
        )
    if not target.is_dir():
        raise PropertyDirectoryNotFoundError(
            f"Properties path is not a directory: {target}",
            source_path=target,
        )
    return target.resolve(strict=True)


def _ensure_within_directory(path: Path, root: Path) -> Path:
    """Resolve a path strictly and reject broken symlinks or directory escapes."""
    try:
        resolved = path.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise PropertyLoaderError(
            f"Cannot resolve path inside properties directory: {path} ({exc})",
            source_path=path,
        ) from exc
    if not resolved.is_relative_to(root):
        raise PropertyLoaderError(
            f"Path escapes properties directory {root}: {path} -> {resolved}",
            source_path=path,
        )
    return resolved


def _validate_entry_path(entry: Path, root: Path) -> Path:
    """Resolve an entry strictly and reject broken, escaping, or internal symlinks."""
    resolved = _ensure_within_directory(entry, root)
    if entry.is_symlink():
        raise PropertyLoaderError(
            f"Symlinks are not allowed inside properties directory {root}: {entry}",
            source_path=entry,
        )
    return resolved


def validate_property_key(key: str) -> str:
    """Validate a canonical colon-separated property key and block path traversal."""
    if not isinstance(key, str) or not key:
        raise PropertyLoaderError("Property key must be a non-empty string")
    if any(ch in key for ch in ("/", "\\", "\x00")) or ".." in key:
        raise PropertyLoaderError(
            f"Property key contains forbidden path traversal characters: {key!r}"
        )
    try:
        return _validate_property_key(key)
    except ValueError as exc:
        raise PropertyLoaderError(
            f"Invalid property key {key!r}: {exc}"
        ) from exc


def derive_property_key(file_path: Path, properties_dir: Path) -> str:
    """Derive and validate the canonical property key from a YAML file's path."""
    rel_path = file_path.relative_to(properties_dir)
    rel_no_ext = rel_path.with_suffix("")
    parts = rel_no_ext.parts
    if not parts:
        raise PropertyLoaderError(
            f"Cannot derive property key from path {file_path}",
            source_path=file_path,
        )
    for part in parts:
        if ":" in part:
            raise PropertyLoaderError(
                f"Property path segment {part!r} cannot contain ':' in {file_path}",
                source_path=file_path,
            )
    derived_key = ":".join(parts)
    try:
        return _validate_property_key(derived_key)
    except ValueError as exc:
        raise PropertyLoaderError(
            f"Invalid property key {derived_key!r} derived from path {file_path}: {exc}",
            source_path=file_path,
        ) from exc


def _collect_property_files(root: Path) -> list[tuple[str, Path]]:
    """Recursively collect ``(derived_key, file_path)`` pairs in deterministic order."""
    discovered: list[tuple[str, Path]] = []
    seen_keys: dict[str, Path] = {}
    seen_dirs: set[Path] = {root}
    stack: list[Path] = [root]

    while stack:
        current_dir = stack.pop()
        entries = sorted(current_dir.iterdir(), key=lambda p: p.name)
        subdirs: list[Path] = []
        for entry in entries:
            resolved = _validate_entry_path(entry, root)
            if resolved.is_dir():
                if resolved not in seen_dirs:
                    seen_dirs.add(resolved)
                    subdirs.append(entry)
                continue
            if not resolved.is_file():
                continue
            if entry.suffix.lower() not in SUPPORTED_YAML_EXTENSIONS:
                continue

            derived_key = derive_property_key(entry, root)
            if derived_key in seen_keys:
                existing = seen_keys[derived_key]
                raise PropertyLoaderError(
                    f"Duplicate files represent property key {derived_key!r}: "
                    f"{existing} and {entry}",
                    source_path=entry,
                )
            seen_keys[derived_key] = entry
            discovered.append((derived_key, entry))

        stack.extend(reversed(subdirs))

    discovered.sort(key=lambda item: item[0])
    return discovered


def _load_yaml_mapping(file_path: Path) -> dict[str, Any]:
    """Read and parse a single YAML file, ensuring a non-empty string-keyed mapping."""
    try:
        file_size = file_path.stat().st_size
    except OSError as exc:
        raise PropertyLoaderError(
            f"Failed to read property YAML file {file_path}: {exc}",
            source_path=file_path,
        ) from exc

    if file_size > MAX_YAML_FILE_BYTES:
        raise PropertyLoaderError(
            f"Property YAML file exceeds maximum allowed size ({MAX_YAML_FILE_BYTES} bytes): {file_path}",
            source_path=file_path,
        )

    try:
        content = file_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise PropertyLoaderError(
            f"Failed to read property YAML file {file_path}: {exc}",
            source_path=file_path,
        ) from exc

    try:
        loaded = yaml.load(content, Loader=PropertyYamlLoader)
    except yaml.YAMLError as exc:
        raise PropertyLoaderError(
            f"Malformed YAML in {file_path}: {exc}",
            source_path=file_path,
        ) from exc
    except RecursionError as exc:
        raise PropertyLoaderError(
            f"Deeply nested YAML exceeds safe recursion depth in {file_path}",
            source_path=file_path,
        ) from exc
    except ValueError as exc:
        raise PropertyLoaderError(
            f"Malformed YAML scalar value in {file_path}: {exc}",
            source_path=file_path,
        ) from exc

    if loaded is None:
        raise PropertyLoaderError(
            f"Empty YAML document in {file_path}",
            source_path=file_path,
        )
    if not isinstance(loaded, dict):
        raise PropertyLoaderError(
            f"YAML root must be a mapping in {file_path}, got {type(loaded).__name__}",
            source_path=file_path,
        )
    if not all(isinstance(k, str) for k in loaded):
        raise PropertyLoaderError(
            f"YAML root mapping keys must be strings in {file_path}",
            source_path=file_path,
        )
    return loaded


def _load_property_file(file_path: Path, expected_key: str) -> PropertyDocumentation:
    """Parse and validate one YAML property definition against its path-derived key."""
    raw_data = _load_yaml_mapping(file_path)

    raw_key = raw_data.get("key")
    if isinstance(raw_key, str) and raw_key != expected_key:
        raise PropertyLoaderError(
            f"Property key mismatch in {file_path}: declared key {raw_key!r} "
            f"does not match path-derived key {expected_key!r}",
            source_path=file_path,
        )

    try:
        doc = PropertyDocumentation.model_validate(raw_data)
    except (ValidationError, RecursionError) as exc:
        raise PropertyLoaderError(
            f"Invalid property documentation schema in {file_path}: {exc}",
            source_path=file_path,
        ) from exc

    if doc.key != expected_key:
        raise PropertyLoaderError(
            f"Property key mismatch in {file_path}: declared key {doc.key!r} "
            f"does not match path-derived key {expected_key!r}",
            source_path=file_path,
        )
    return doc


def load_properties(
    properties_dir: Path | str | None = None,
) -> dict[str, PropertyDocumentation]:
    """Load and validate all YAML property definitions under ``properties_dir``."""
    root = _resolve_properties_dir(properties_dir)
    result: dict[str, PropertyDocumentation] = {}
    seen_doc_keys: dict[str, Path] = {}

    for expected_key, file_path in _collect_property_files(root):
        doc = _load_property_file(file_path, expected_key)
        if doc.key in seen_doc_keys:
            first_path = seen_doc_keys[doc.key]
            raise PropertyLoaderError(
                f"Duplicate property key {doc.key!r} found in {first_path} and {file_path}",
                source_path=file_path,
            )
        seen_doc_keys[doc.key] = file_path
        result[doc.key] = doc

    return result


def load_property(
    key: str,
    properties_dir: Path | str | None = None,
) -> PropertyDocumentation:
    """Load and validate a single documented property by canonical key."""
    validated_key = validate_property_key(key)
    root = _resolve_properties_dir(properties_dir)
    segments = validated_key.split(":")

    current = root
    for dir_segment in segments[:-1]:
        entries = {entry.name: entry for entry in current.iterdir()}
        match = entries.get(dir_segment)
        if match is None:
            raise PropertyNotFoundError(
                f"Property documentation for key {validated_key!r} not found in {root}",
                source_path=current / dir_segment,
            )
        resolved_dir = _validate_entry_path(match, root)
        if not resolved_dir.is_dir():
            raise PropertyNotFoundError(
                f"Property documentation for key {validated_key!r} not found in {root}",
                source_path=match,
            )
        current = match

    leaf = segments[-1]
    matches: list[Path] = []
    for entry in sorted(current.iterdir(), key=lambda p: p.name):
        if entry.suffix.lower() not in SUPPORTED_YAML_EXTENSIONS:
            continue
        stem = entry.name[: -len(entry.suffix)]
        if stem != leaf:
            continue
        resolved_entry = _validate_entry_path(entry, root)
        if resolved_entry.is_file():
            matches.append(entry)

    if not matches:
        raise PropertyNotFoundError(
            f"Property documentation for key {validated_key!r} not found in {root}",
            source_path=current / f"{leaf}.yaml",
        )
    if len(matches) > 1:
        raise PropertyLoaderError(
            f"Duplicate files represent property key {validated_key!r}: "
            f"{matches[0]} and {matches[1]}",
            source_path=matches[1],
        )

    expected_key = derive_property_key(matches[0], root)
    return _load_property_file(matches[0], expected_key)


def to_property_summary(doc: PropertyDocumentation) -> PropertySummary:
    """Build a validated ``PropertySummary`` from a ``PropertyDocumentation`` instance."""
    return PropertySummary(
        key=doc.key,
        name=doc.name,
        description=doc.description,
        icon=doc.icon,
        image_url=doc.image_url,
        value_type=doc.value_type,
        unit_symbol=doc.unit.symbol if doc.unit is not None else None,
        projects=doc.applicability.projects,
        categories=doc.applicability.categories,
        themes=doc.themes,
    )
