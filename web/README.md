# React + TypeScript + Vite

This template provides a minimal setup to get React working in Vite with HMR and some Oxlint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the Oxlint configuration

If you are developing a production application, we recommend enabling type-aware lint rules by installing `tsrs` and editing `.oxlintrc.json`:

```json
{
  "$schema": "./node_modules/oxlint/configuration_schema.json",
  "plugins": ["react", "typescript", "oxc"],
  "options": {
    "typeAware": true
  },
  "rules": {
    "react/rules-of-hooks": "error",
    "react/only-export-components": ["warn", { "allowConstantExport": true }]
  }
}
```

See the [Oxlint rules documentation](https://oxc.rs/docs/guide/usage/linter/rules) for the full list of rules and categories.

## Lisa avatar (Phase 5)

The 3D stage loads `web/public/avatar/lisa_halfbody.vrm`. Copy the VRM exported by the Phase 4 pipeline (`assets/character/lisa/export/lisa_halfbody.vrm`) into that directory before running `npm run dev`. Until the file is present, the app shows a placeholder and reports `avatar missing` in the status bar.

For a renderer smoke test before the real export exists, run `python scripts/make_temp_vrm.py` from the repository root. It writes a tiny placeholder VRM to the same path with the minimum VRM 1.0 humanoid rig, expression presets, and simple meshes. The generated file is git-ignored and must be replaced by the real Lisa VRM before release.
