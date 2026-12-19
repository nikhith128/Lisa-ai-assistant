# Lisa character assets

This directory holds the editable and exported Lisa avatar assets.

```text
lisa/
  source/      VRoid (.vroid) and Blender (.blend) working files
  export/      final .vrm consumed by the renderer
  validation/  validator output and viewer preview captures
```

Do not commit reference images here. They remain in `img/` and are documented in `docs/ASSETS.md`.

Build spec: `docs/CHARACTER_SPEC.md`  
Provenance: `docs/ASSETS.md`

Validate the final export from the repository root:

```powershell
scripts/validate_vrm.ps1 -Path assets/character/lisa/export/lisa_halfbody.vrm
```
