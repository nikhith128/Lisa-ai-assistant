import json
import struct

from lisa.assets.vrm import main, validate_vrm


def build_glb(gltf: dict) -> bytes:
    payload = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    padded = payload + b" " * ((4 - len(payload) % 4) % 4)
    length = 12 + 8 + len(padded)
    header = struct.pack("<III", 0x46546C67, 2, length)
    chunk_header = struct.pack("<I4s", len(padded), b"JSON")
    return header + chunk_header + padded


def valid_gltf() -> dict:
    expressions = {
        "neutral": {},
        "joy": {},
        "sorrow": {},
        "fun": {},
        "surprised": {},
        "blink": {},
        "blinkLeft": {},
        "blinkRight": {},
        "aa": {},
        "ih": {},
        "ou": {},
        "ee": {},
        "oh": {},
        "thinking": {},
        "speaking": {},
    }
    return {
        "asset": {"version": "2.0"},
        "extensionsUsed": ["VRMC_vrm", "VRMC_materials_mtoon"],
        "extensions": {
            "VRMC_vrm": {
                "meta": {
                    "name": "Lisa",
                    "authors": ["Lisa Project"],
                    "licenseUrl": "https://example.invalid/lisa-license",
                },
                "humanoid": {
                    "humanBones": {
                        "hips": {},
                        "spine": {},
                        "chest": {},
                        "neck": {},
                        "head": {},
                        "leftUpperArm": {},
                        "rightUpperArm": {},
                    }
                },
                "lookAt": {"type": "bone"},
                "expressions": {"preset": expressions, "custom": {}},
            }
        },
    }


def test_valid_vrm_passes() -> None:
    report = validate_vrm(build_glb(valid_gltf()))

    assert report.ok
    assert report.vrm_version == "1.0"
    assert "happy" not in report.expressions
    assert "joy" in report.expressions
    assert report.errors == []


def test_missing_native_expression_and_bones_are_reported() -> None:
    gltf = valid_gltf()
    expressions = gltf["extensions"]["VRMC_vrm"]["expressions"]["preset"]
    del expressions["joy"]
    del expressions["aa"]
    del gltf["extensions"]["VRMC_vrm"]["humanoid"]["humanBones"]["head"]

    report = validate_vrm(build_glb(gltf))

    assert not report.ok
    assert any("Missing expression 'happy'" in error for error in report.errors)
    assert any("Missing viseme expression 'aa'" in error for error in report.errors)
    assert any("Missing humanoid bone 'head'" in error for error in report.errors)


def test_missing_fallback_expressions_are_warnings() -> None:
    gltf = valid_gltf()
    expressions = gltf["extensions"]["VRMC_vrm"]["expressions"]["preset"]
    del expressions["thinking"]
    del expressions["speaking"]

    report = validate_vrm(build_glb(gltf))

    assert report.ok
    assert report.fallbacks == ["thinking", "speaking"]
    assert any("application-level fallback" in warning for warning in report.warnings)
    assert not any("Missing expression 'thinking'" in error for error in report.errors)
    assert not any("Missing expression 'speaking'" in error for error in report.errors)


def test_non_vrm_gltf_is_rejected() -> None:
    gltf = {"asset": {"version": "2.0"}, "extensionsUsed": []}

    report = validate_vrm(build_glb(gltf))

    assert not report.ok
    assert any("No VRM extension" in error for error in report.errors)


def test_invalid_glb_is_rejected() -> None:
    report = validate_vrm(b"not a glb")

    assert not report.ok
    assert report.vrm_version is None


def test_cli_returns_success_and_failure(tmp_path, capsys) -> None:
    valid = tmp_path / "valid.vrm"
    invalid = tmp_path / "invalid.vrm"
    valid.write_bytes(build_glb(valid_gltf()))
    invalid.write_bytes(b"bad")

    assert main([str(valid)]) == 0
    assert "VRM validation passed" in capsys.readouterr().out

    assert main([str(invalid)]) == 1
    assert "VRM validation failed" in capsys.readouterr().out
