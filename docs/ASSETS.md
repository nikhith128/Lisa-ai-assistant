# Lisa — ASSETS.md

Asset provenance and production handoff. Last updated 2026-12-20 for Phase 4.

## 1. Reference images

Owner-provided identity references live in `img/`:

- `img/yangyang wuthering waves.jpg`
- `img/Yangyang【No_1】.jpg`
- `img/⋆𐙚₊ yangyang.jpg`
- `img/⋆𐙚₊ yangyang (1).jpg`
- `img/𓅪 yangyang.jpg`
- `img/𓅪 yangyang (1).jpg`

Status:

| Field | Value |
|---|---|
| Source | Owner-provided local reference set |
| License | **Unverified** |
| Production use | Reference only; do not embed in app/package |
| Canonical views | Clearest front and angled portraits from the set |

Do not assume these images are redistributable. Before any public release, the owner must confirm source/license for the reference images and for any texture derived from them. The final VRM must be an original model that matches the documented identity direction, not a copied/traced asset.

## 2. Final character asset set

| Artifact | Path | Status | Notes |
|---|---|---|---|
| VRoid base | `assets/character/lisa/source/lisa_base.vroid` | Pending | Base anime model |
| Blender refinement | `assets/character/lisa/source/lisa_refined.blend` | Pending | Face/hair/outfit/material cleanup |
| Final half-body VRM | `assets/character/lisa/export/lisa_halfbody.vrm` | Pending | VRM 1.0 preferred; VRM 0.x accepted by validator |
| Validation report | `assets/character/lisa/validation/validation.txt` | Pending | Output of `scripts/validate_vrm.ps1` |
| Preview image | `assets/character/lisa/validation/lisa_halfbody_preview.png` | Pending | Front/angled test-viewer captures |

Binary character sources are stored with Git LFS via `.gitattributes`.

## 3. Ownership of new work

| Artifact class | Ownership rule |
|---|---|
| Base mesh/refinement/textures | Created for this project by the owner or licensed contributor |
| Materials | Prefer original MToon materials; no third-party texture packs unless recorded here |
| Expressions/visemes | Custom additions must be recorded in `docs/CHARACTER_SPEC.md` |
| Generated assets | If AI-assisted, record tool/version/prompt/source in this file before commit |

## 4. Handoff checklist

Before Phase 5 integration:

- [ ] Final VRM exists at `assets/character/lisa/export/lisa_halfbody.vrm`.
- [ ] `scripts/validate_vrm.ps1 -Path assets/character/lisa/export/lisa_halfbody.vrm` passes.
- [ ] Expression names from `docs/CHARACTER_SPEC.md` are present in the VRM.
- [ ] VRM 1.0 visemes `aa`, `ih`, `ou`, `ee`, `oh` are present.
- [ ] `blink`, `blinkLeft`, and `blinkRight` are present.
- [ ] `lookAt` works in a VRM viewer.
- [ ] Half-body framing is readable at desktop companion scale.
- [ ] MToon/anime materials render correctly in a VRM viewer.
- [ ] Reference images are not embedded in the production build.
- [ ] License/source notes in this file are complete.

## 5. Validation command

```powershell
scripts/validate_vrm.ps1 -Path assets/character/lisa/export/lisa_halfbody.vrm
```

The validator checks the GLB container, VRM extension, meta, humanoid bones, expression set, visemes, blinks, `lookAt`, and MToon declaration.
