# Lisa — CHARACTER_SPEC.md

Production model sheet for the Phase 4 VRM asset. This is the build checklist for VRoid/Blender work; `docs/Design.md` remains the visual design source, and `docs/ASSETS.md` tracks provenance.

## 1. Identity contract

| Trait | Locked direction |
|---|---|
| Face | Soft, delicate anime facial structure; gentle jaw/chin; calm intelligent expression |
| Eyes | Large expressive grey-brown eyes; clean highlights; readable gaze |
| Hair | Dark navy/black layered hair; short-to-medium; front bangs framing face; slight side volume |
| Skin | Soft anime-style shading; smooth natural tones; not hyper-realistic |
| Outfit | Elegant black outfit with subtle neckline/detail; refined, not flashy |
| Beauty mark | Subtle mark beneath the eye; keep placement consistent across views |
| Presence | Calm, gentle, intelligent, approachable, slightly premium/futuristic |

Do not change eye color family, hair color family, outfit class, or beauty mark without owner approval. Do not sexualize the design or turn it into a chibi/mascot variant.

## 2. Framing and rig

- **Presentation:** half-body companion framing (head, shoulders, upper torso, partial arms/hands as available).
- **Neutral pose:** relaxed shoulders, forward-facing, slight head tilt available.
- **Required humanoid bones:** `hips`, `spine`, `chest`, `neck`, `head`, `leftUpperArm`, `rightUpperArm`.
- **Also required for later phases:** left/right eye bones and jaw or equivalent mouth rig.
- **lookAt:** must work in a VRM viewer using bone or expression mode.
- **Format:** VRM 1.0 preferred. VRM 0.x is acceptable only if conversion is documented.

## 3. Expression set

Canonical names are defined in `web/src/features/avatar/expressionMap.ts`.

| Lisa name | VRM preset/alias | Use |
|---|---|---|
| `neutral` | `neutral` | Default/rest |
| `happy` | `joy` or custom `happy` | Friendly/success; soft smile |
| `sad` | `sorrow` or custom `sad` | Gentle empathy only |
| `relaxed` | `fun` or custom `relaxed` | Calm reassurance |
| `surprised` | `surprised` | Brief, rare reaction |
| `thinking` | custom `thinking` | Subtle brow + gaze shift |
| `speaking` | custom `speaking` | Behavioral speaking state |

Required supporting expressions:

- Blink: `blink`, `blinkLeft`, `blinkRight`
- Visemes: `aa`, `ih`, `ou`, `ee`, `oh`

VRM 0.x aliases map as `uu → ou` and `oo → oh`; VRM 1.0 preset names are authoritative. Blink presets are `blink`, `blinkLeft`, and `blinkRight`.

## 4. Materials and performance budget

| Item | Target |
|---|---|
| Shading | MToon/anime-friendly materials, stable in `three-vrm` |
| Textures | ≤ 2K preferred |
| Triangles | ≤ 70k target for the half-body model |
| Local load | < 3 s from disk on target laptop |
| Runtime | ≥ 30 FPS on RTX 3050 4 GB with capped DPR |
| Transparency | Avoid stacked transparent hair layers that break sorting |

Keep hair, eyes, outline, and face materials simple enough for real-time rendering. Blendshape cleanup in Blender should preserve crisp anime silhouettes at desktop scale.

## 5. Export settings

1. Save the editable source as `assets/character/lisa/source/lisa_refined.blend`.
2. Save the VRoid base as `assets/character/lisa/source/lisa_base.vroid`.
3. Export to `assets/character/lisa/export/lisa_halfbody.vrm`.
4. Use VRM 1.0 (`VRMC_vrm`) if the exporter supports it.
5. Include `meta.name`, `meta.authors`, and `meta.licenseUrl`.
6. Include `VRMC_materials_mtoon` for anime materials.
7. Verify `lookAt`, expressions, and visemes in a VRM viewer before commit.

## 6. Validation

Run:

```powershell
scripts/validate_vrm.ps1 -Path assets/character/lisa/export/lisa_halfbody.vrm
```

The script runs `lisa.assets.vrm`, which checks the GLB container, VRM extension, meta, required bones, expressions, visemes, blinks, `lookAt`, and MToon declaration. Save the output to `assets/character/lisa/validation/validation.txt`.

Manual viewer checks:

- [ ] Front and 45° views match the identity contract.
- [ ] Beauty mark remains subtle and correctly placed.
- [ ] All expressions interpolate cleanly; no mesh explosion or texture tearing.
- [ ] Visemes open the mouth cleanly and close fully at rest.
- [ ] `blink`, `blinkLeft`, and `blinkRight` close the eyes fully.
- [ ] `lookAt` follows without eye popping.
- [ ] Half-body framing reads clearly at desktop companion size.

## 7. Phase 5 handoff

Phase 5 consumes:

```text
assets/character/lisa/export/lisa_halfbody.vrm
web/src/features/avatar/expressionMap.ts
docs/CHARACTER_SPEC.md
```

The renderer should not rebuild character identity from scratch; it loads the validated VRM and maps Lisa expression/viseme names to the VRM's actual expression keys.
