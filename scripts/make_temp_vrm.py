"""Generate a tiny temporary VRM for renderer smoke tests.

This is NOT the real Lisa avatar. It is a self-contained GLB with the minimum
VRM 1.0 humanoid bone map and expression presets required by three-vrm, plus a
few primitive meshes so the stage has something visible to render.
"""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[1] / "web/public/avatar/lisa_halfbody.vrm"

BIN: bytearray = bytearray()
BUFFER_VIEWS: list[dict] = []
ACCESSORS: list[dict] = []
MESHES: list[dict] = []
NODES: list[dict] = []
MATERIALS: list[dict] = []


def _pad4(data: bytearray) -> None:
    while len(data) % 4:
        data.append(0)


def add_attribute(values: list[float], components: int) -> int:
    _pad4(BIN)
    offset = len(BIN)
    BIN.extend(struct.pack(f"<{len(values)}f", *values))
    view = len(BUFFER_VIEWS)
    BUFFER_VIEWS.append(
        {"buffer": 0, "byteOffset": offset, "byteLength": len(values) * 4, "target": 34962}
    )
    accessor = len(ACCESSORS)
    entry = {
        "bufferView": view,
        "componentType": 5126,
        "count": len(values) // components,
        "type": {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4"}[components],
    }
    if components == 3:
        entry["min"] = [min(values[i::3]) for i in range(3)]
        entry["max"] = [max(values[i::3]) for i in range(3)]
    ACCESSORS.append(entry)
    return accessor


def add_indices(indices: list[int]) -> int:
    _pad4(BIN)
    offset = len(BIN)
    BIN.extend(struct.pack(f"<{len(indices)}H", *indices))
    view = len(BUFFER_VIEWS)
    BUFFER_VIEWS.append(
        {"buffer": 0, "byteOffset": offset, "byteLength": len(indices) * 2, "target": 34963}
    )
    accessor = len(ACCESSORS)
    ACCESSORS.append(
        {
            "bufferView": view,
            "componentType": 5123,
            "count": len(indices),
            "type": "SCALAR",
            "min": [min(indices)],
            "max": [max(indices)],
        }
    )
    return accessor


def add_material(name: str, color: list[float]) -> int:
    MATERIALS.append(
        {
            "name": name,
            "pbrMetallicRoughness": {
                "baseColorFactor": color,
                "metallicFactor": 0.0,
                "roughnessFactor": 0.75,
            },
            "doubleSided": True,
        }
    )
    return len(MATERIALS) - 1


def sphere(radius: float, center: tuple[float, float, float], segments: int = 16, rings: int = 12):
    positions: list[float] = []
    normals: list[float] = []
    indices: list[int] = []
    for iy in range(rings + 1):
        theta = math.pi * iy / rings
        for ix in range(segments + 1):
            phi = 2 * math.pi * ix / segments
            nx, ny, nz = math.sin(theta) * math.cos(phi), math.cos(theta), math.sin(theta) * math.sin(phi)
            positions.extend([center[0] + radius * nx, center[1] + radius * ny, center[2] + radius * nz])
            normals.extend([nx, ny, nz])
    for iy in range(rings):
        for ix in range(segments):
            a = iy * (segments + 1) + ix
            b = a + segments + 1
            indices.extend([a, b, a + 1, b, b + 1, a + 1])
    return positions, normals, indices


def cylinder(radius_top: float, radius_bottom: float, height: float, center_y: float, segments: int = 16):
    positions: list[float] = []
    normals: list[float] = []
    indices: list[int] = []
    half = height / 2
    for iy, radius in enumerate((radius_bottom, radius_top)):
        y = center_y - half if iy == 0 else center_y + half
        for ix in range(segments + 1):
            phi = 2 * math.pi * ix / segments
            nx, nz = math.cos(phi), math.sin(phi)
            positions.extend([radius * nx, y, radius * nz])
            normals.extend([nx, 0.0, nz])
    for ix in range(segments):
        a = ix
        b = segments + 1 + ix
        indices.extend([a, b, a + 1, b, b + 1, a + 1])
    top_center = len(positions) // 3
    positions.extend([0.0, center_y + half, 0.0])
    normals.extend([0.0, 1.0, 0.0])
    bottom_center = len(positions) // 3
    positions.extend([0.0, center_y - half, 0.0])
    normals.extend([0.0, -1.0, 0.0])
    for ix in range(segments):
        indices.extend([top_center, segments + 1 + ix, segments + 2 + ix])
        indices.extend([bottom_center, ix + 1, ix])
    return positions, normals, indices


def add_mesh(name: str, geometry, material: int) -> int:
    positions, normals, indices = geometry
    pos_accessor = add_attribute(positions, 3)
    norm_accessor = add_attribute(normals, 3)
    idx_accessor = add_indices(indices)
    MESHES.append(
        {
            "name": name,
            "primitives": [
                {
                    "attributes": {"POSITION": pos_accessor, "NORMAL": norm_accessor},
                    "indices": idx_accessor,
                    "material": material,
                }
            ],
        }
    )
    return len(MESHES) - 1


skin_material = add_material("TempSkin", [0.95, 0.82, 0.74, 1.0])
body_material = add_material("TempBody", [0.24, 0.62, 0.64, 1.0])
hair_material = add_material("TempHair", [0.13, 0.15, 0.22, 1.0])
eye_material = add_material("TempEye", [0.08, 0.12, 0.18, 1.0])

body_mesh = add_mesh("TempTorso", cylinder(0.18, 0.13, 0.46, 0.0), body_material)
head_mesh = add_mesh("TempHead", sphere(0.16, (0.0, 0.0, 0.0)), skin_material)
hair_mesh = add_mesh("TempHair", sphere(0.175, (0.0, 0.025, -0.035)), hair_material)
eye_l_mesh = add_mesh("TempEyeL", sphere(0.022, (0.0, 0.0, 0.0), 10, 8), eye_material)
eye_r_mesh = add_mesh("TempEyeR", sphere(0.022, (0.0, 0.0, 0.0), 10, 8), eye_material)


def bone(name: str, translation: list[float], children: list[int] | None = None) -> int:
    node: dict = {"name": name, "translation": translation}
    if children:
        node["children"] = children
    NODES.append(node)
    return len(NODES) - 1


def prop(name: str, translation: list[float], mesh: int) -> int:
    NODES.append({"name": name, "translation": translation, "mesh": mesh})
    return len(NODES) - 1


hips = bone("hips", [0.0, 0.9, 0.0], [1, 3, 6])
spine = bone("spine", [0.0, 0.15, 0.0], [2])
head = bone("head", [0.0, 0.4, 0.0])
left_upper_leg = bone("leftUpperLeg", [-0.1, -0.05, 0.0], [4])
left_lower_leg = bone("leftLowerLeg", [0.0, -0.4, 0.0], [5])
left_foot = bone("leftFoot", [0.0, -0.37, 0.0])
right_upper_leg = bone("rightUpperLeg", [0.1, -0.05, 0.0], [7])
right_lower_leg = bone("rightLowerLeg", [0.0, -0.4, 0.0], [8])
right_foot = bone("rightFoot", [0.0, -0.37, 0.0])
left_upper_arm = bone("leftUpperArm", [-0.25, 1.3, 0.0], [10])
left_lower_arm = bone("leftLowerArm", [-0.2, -0.2, 0.0], [11])
left_hand = bone("leftHand", [-0.15, -0.15, 0.0])
right_upper_arm = bone("rightUpperArm", [0.25, 1.3, 0.0], [13])
right_lower_arm = bone("rightLowerArm", [0.2, -0.2, 0.0], [14])
right_hand = bone("rightHand", [0.15, -0.15, 0.0])

torso_node = prop("TempTorsoNode", [0.0, 0.175, 0.0], body_mesh)
head_node = prop("TempHeadNode", [0.0, 0.0, 0.0], head_mesh)
hair_node = prop("TempHairNode", [0.0, 0.0, 0.0], hair_mesh)
eye_l_node = prop("TempEyeLNode", [-0.06, 0.02, 0.15], eye_l_mesh)
eye_r_node = prop("TempEyeRNode", [0.06, 0.02, 0.15], eye_r_mesh)

NODES[hips]["children"].append(torso_node)
NODES[head]["children"] = [head_node, hair_node, eye_l_node, eye_r_node]

human_bones = {
    "hips": hips,
    "spine": spine,
    "head": head,
    "leftUpperLeg": left_upper_leg,
    "leftLowerLeg": left_lower_leg,
    "leftFoot": left_foot,
    "rightUpperLeg": right_upper_leg,
    "rightLowerLeg": right_lower_leg,
    "rightFoot": right_foot,
    "leftUpperArm": left_upper_arm,
    "leftLowerArm": left_lower_arm,
    "leftHand": left_hand,
    "rightUpperArm": right_upper_arm,
    "rightLowerArm": right_lower_arm,
    "rightHand": right_hand,
}

presets = {
    name: {"morphTargetBinds": []}
    for name in (
        "neutral",
        "happy",
        "sad",
        "relaxed",
        "surprised",
        "blink",
        "aa",
        "ih",
        "ou",
        "ee",
        "oh",
    )
}
customs = {
    name: {"name": name, "morphTargetBinds": []}
    for name in ("speaking", "thinking")
}

vrm_extension = {
    "specVersion": "1.0",
    "meta": {
        "name": "Lisa Temporary Test Avatar",
        "version": "0.0.1-temp",
        "authors": ["Lisa project"],
        "licenseUrl": "https://vrm.dev/licenses/1.0/",
        "avatarPermission": "onlyAuthor",
        "commercialUsage": "personalNonProfit",
        "creditNotation": "unnecessary",
        "modification": "prohibited",
        "allowRedistribution": False,
        "allowExcessivelyViolentUsage": False,
        "allowExcessivelySexualUsage": False,
        "allowPoliticalOrReligiousUsage": False,
        "allowAntisocialOrHateUsage": False,
    },
    "humanoid": {"humanBones": {name: {"node": index} for name, index in human_bones.items()}},
    "expressions": {"preset": presets, "custom": customs},
}

gltf = {
    "asset": {"version": "2.0", "generator": "Lisa temporary VRM generator"},
    "extensionsUsed": ["VRMC_vrm"],
    "extensions": {"VRMC_vrm": vrm_extension},
    "scene": 0,
    "scenes": [{"nodes": [hips, left_upper_arm, right_upper_arm]}],
    "nodes": NODES,
    "meshes": MESHES,
    "materials": MATERIALS,
    "accessors": ACCESSORS,
    "bufferViews": BUFFER_VIEWS,
    "buffers": [{"byteLength": len(BIN)}],
}

json_chunk = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
json_chunk += b" " * ((4 - len(json_chunk) % 4) % 4)
bin_chunk = bytes(BIN)
bin_chunk += b"\x00" * ((4 - len(bin_chunk) % 4) % 4)

total_length = 12 + 8 + len(json_chunk) + 8 + len(bin_chunk)
glb = struct.pack("<4sII", b"glTF", 2, total_length)
glb += struct.pack("<I4s", len(json_chunk), b"JSON") + json_chunk
glb += struct.pack("<I4s", len(bin_chunk), b"BIN\x00") + bin_chunk

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
OUTPUT.write_bytes(glb)
print(f"wrote {OUTPUT} ({len(glb)} bytes)")
