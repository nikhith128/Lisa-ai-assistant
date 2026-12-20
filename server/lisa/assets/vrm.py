from __future__ import annotations

import argparse
import json
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

GLB_MAGIC = 0x46546C67
GLB_VERSION = 2
JSON_CHUNK = b"JSON"

# Native expressions must be present in the VRM export.
REQUIRED_EXPRESSIONS: dict[str, tuple[str, ...]] = {
    "neutral": ("neutral",),
    "happy": ("happy", "joy"),
    "sad": ("sad", "sorrow"),
    "relaxed": ("relaxed", "fun"),
    "surprised": ("surprised",),
}

# These can be synthesized by the app when missing (bone/viseme fallbacks).
FALLBACK_EXPRESSIONS: dict[str, tuple[str, ...]] = {
    "thinking": ("thinking",),
    "speaking": ("speaking",),
}

REQUIRED_VISEMES: tuple[str, ...] = ("aa", "ih", "ou", "ee", "oh")
REQUIRED_BLINKS: tuple[str, ...] = ("blink", "blinkLeft", "blinkRight")
REQUIRED_HUMAN_BONES: tuple[str, ...] = (
    "hips",
    "spine",
    "chest",
    "neck",
    "head",
    "leftupperarm",
    "rightupperarm",
)


@dataclass(slots=True)
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    expressions: list[str] = field(default_factory=list)
    fallbacks: list[str] = field(default_factory=list)
    vrm_version: str | None = None

    @property
    def ok(self) -> bool:
        return not self.errors


def _collect_names(value: Any) -> set[str]:
    names: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            names.add(str(key).lower())
            if isinstance(item, dict):
                name = item.get("name")
                if name:
                    names.add(str(name).lower())
    elif isinstance(value, list):
        for item in value:
            if not isinstance(item, dict):
                continue
            for key in ("presetName", "name", "bone"):
                name = item.get(key)
                if name:
                    names.add(str(name).lower())
    return names


def _expression_names(gltf: dict[str, Any], ext: dict[str, Any], version: str) -> set[str]:
    if version == "1.0":
        expressions = ext.get("expressions", {})
        if not isinstance(expressions, dict):
            return set()
        names = _collect_names(expressions.get("preset", {}))
        names |= _collect_names(expressions.get("custom", {}))
        return names

    blend_shapes = gltf.get("blendShapeMaster", {})
    if not isinstance(blend_shapes, dict):
        return set()
    return _collect_names(blend_shapes.get("blendShapeGroups", []))


def _human_bone_names(ext: dict[str, Any], version: str) -> set[str]:
    humanoid = ext.get("humanoid", {})
    if not isinstance(humanoid, dict):
        return set()

    bones = humanoid.get("humanBones", {})
    if version == "1.0":
        return _collect_names(bones)
    return _collect_names(bones)


def parse_glb(data: bytes, report: ValidationReport) -> dict[str, Any] | None:
    if len(data) < 12:
        report.errors.append("File is too short to be a GLB container.")
        return None

    magic, version, declared_length = struct.unpack_from("<III", data, 0)
    if magic != GLB_MAGIC:
        report.errors.append("Missing GLB magic header; expected a .vrm/.glb file.")
        return None
    if version != GLB_VERSION:
        report.errors.append(f"Unsupported GLB version: {version}.")
        return None
    if declared_length != len(data):
        report.errors.append(
            f"GLB length mismatch: header says {declared_length}, file has {len(data)} bytes."
        )
        return None

    offset = 12
    while offset + 8 <= len(data):
        chunk_length, chunk_type = struct.unpack_from("<I4s", data, offset)
        offset += 8
        if offset + chunk_length > len(data):
            report.errors.append("GLB chunk extends past the end of the file.")
            return None
        chunk = data[offset : offset + chunk_length]
        offset += chunk_length

        if chunk_type != JSON_CHUNK:
            continue

        try:
            gltf = json.loads(chunk.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            report.errors.append(f"GLB JSON chunk is invalid: {exc}")
            return None
        if not isinstance(gltf, dict):
            report.errors.append("GLB JSON chunk is not an object.")
            return None
        return gltf

    report.errors.append("GLB JSON chunk was not found.")
    return None


def validate_vrm(data: bytes) -> ValidationReport:
    report = ValidationReport()
    gltf = parse_glb(data, report)
    if gltf is None:
        return report

    asset = gltf.get("asset", {})
    if not isinstance(asset, dict) or not str(asset.get("version", "")).startswith("2"):
        report.errors.append("Expected glTF asset version 2.0.")

    extensions_used = gltf.get("extensionsUsed", [])
    if not isinstance(extensions_used, list):
        extensions_used = []

    if "VRMC_vrm" in extensions_used:
        report.vrm_version = "1.0"
    elif "VRM" in extensions_used:
        report.vrm_version = "0.x"
    else:
        report.errors.append("No VRM extension declared in extensionsUsed.")
        return report

    extensions = gltf.get("extensions", {})
    if not isinstance(extensions, dict):
        extensions = {}
    ext = extensions.get("VRMC_vrm") if report.vrm_version == "1.0" else extensions.get("VRM")
    if not isinstance(ext, dict):
        report.errors.append(f"VRM extension object is missing or invalid for VRM {report.vrm_version}.")
        return report

    meta = ext.get("meta", {})
    if not isinstance(meta, dict):
        meta = {}
    if not meta.get("name"):
        report.errors.append("VRM meta.name is required.")
    authors = meta.get("authors") or meta.get("author")
    if not authors:
        report.errors.append("VRM meta.authors/meta.author is required.")
    if not meta.get("licenseUrl"):
        report.warnings.append("VRM meta.licenseUrl is missing; document the license before release.")

    expression_names = _expression_names(gltf, ext, report.vrm_version or "")
    report.expressions = sorted(expression_names)

    for canonical, aliases in REQUIRED_EXPRESSIONS.items():
        if not expression_names.intersection(aliases):
            expected = ", ".join(aliases)
            report.errors.append(
                f"Missing expression '{canonical}' (expected one of: {expected})."
            )

    for canonical, aliases in FALLBACK_EXPRESSIONS.items():
        if not expression_names.intersection(aliases):
            expected = ", ".join(aliases)
            report.fallbacks.append(canonical)
            report.warnings.append(
                f"Expression '{canonical}' missing in VRM ({expected}); "
                "application-level fallback will be used."
            )

    for viseme in REQUIRED_VISEMES:
        if viseme not in expression_names:
            report.errors.append(f"Missing viseme expression '{viseme}'.")

    for blink in REQUIRED_BLINKS:
        if blink.lower() not in expression_names:
            report.errors.append(f"Missing blink expression '{blink}'.")

    human_bones = _human_bone_names(ext, report.vrm_version or "")
    for bone in REQUIRED_HUMAN_BONES:
        if bone not in human_bones:
            report.errors.append(f"Missing humanoid bone '{bone}'.")

    if report.vrm_version == "1.0":
        look_at = ext.get("lookAt")
        if not isinstance(look_at, dict) or not look_at.get("type"):
            report.errors.append("VRM lookAt configuration is missing or invalid.")
    else:
        if not ext.get("firstPerson"):
            report.errors.append("VRM 0.x firstPerson/lookAt configuration is missing.")

    if "VRMC_materials_mtoon" not in extensions_used and "VRM_USE_GLTFSHADER" not in extensions_used:
        report.warnings.append("No MToon extension declared; anime shading may not render as intended.")

    return report


def validate_vrm_file(path: str | Path) -> ValidationReport:
    return validate_vrm(Path(path).read_bytes())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a Lisa VRM avatar file.")
    parser.add_argument("path", help="Path to the .vrm file")
    args = parser.parse_args(argv)

    try:
        report = validate_vrm_file(args.path)
    except OSError as exc:
        print(f"Could not read {args.path}: {exc}")
        return 1

    if report.vrm_version:
        print(f"VRM version: {report.vrm_version}")
    if report.expressions:
        print(f"Expressions found: {', '.join(report.expressions)}")
    if report.fallbacks:
        print(f"Fallback expressions (app-level): {', '.join(report.fallbacks)}")

    for warning in report.warnings:
        print(f"WARNING: {warning}")
    for error in report.errors:
        print(f"ERROR: {error}")

    if report.ok:
        suffix = " with application-level fallbacks" if report.fallbacks else ""
        print(f"VRM validation passed{suffix}.")
        return 0
    print(f"VRM validation failed with {len(report.errors)} error(s).")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
