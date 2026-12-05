# Vendored third-party files

Everything the site needs is in this repository, so it works offline. No CDN.

## three.js 0.170.0 (MIT) — `vendor/three/`

- Source: npm registry tarball `https://registry.npmjs.org/three/-/three-0.170.0.tgz`
- `dist.integrity` from `https://registry.npmjs.org/three/0.170.0`, verified against the downloaded tarball (sha512, base64):
  `sha512-FQK+LEpYc0fBD+J8g6oSEyyNzjp+Q7Ks1C568WWaoMRLW+TkNNWmenWeGgJjV105Gd+p/2ql1ZcjYvNiPZBhuQ==`
- Licence: MIT, `vendor/three/LICENSE` (copied from the package).
- Copied unchanged, only these files:
  - `build/three.module.js`
  - `examples/jsm/postprocessing/`: `EffectComposer.js`, `RenderPass.js`, `UnrealBloomPass.js`, `OutputPass.js`, `ShaderPass.js`, `MaskPass.js`, `Pass.js`
  - `examples/jsm/shaders/`: `CopyShader.js`, `LuminosityHighPassShader.js`, `OutputShader.js`
- Resolved through the import map in `index.html` (`three`, `three/addons/`).

## Fonts (SIL Open Font License 1.1) — `fonts/`

| Font | npm package (version) | sha512 of the tarball (= `dist.integrity`) | Files |
|---|---|---|---|
| Newsreader (Production Type) | `@fontsource-variable/newsreader` 5.3.0 | `sha512-rrzYi43qMpbzwuFtf9OkWH8sxAPVPcQQQEwXpPtwaKYeJ8yVg5aLs5kawmo1f2Q1t1M38TLmEKCkGVDsYwgdFw==` | `newsreader-latin-opsz-{normal,italic}.woff2`, `newsreader-latin-ext-opsz-{normal,italic}.woff2` (variable: wght 200–800, opsz) |
| IBM Plex Mono (IBM) | `@fontsource/ibm-plex-mono` 5.3.0 | `sha512-eTgnZjZEGk1QtD3ZstF+Vclo2HLAni8YMy34/DxllwZvyz1lR/1RF/xTiAquOBO7MvqBx8D2Ig2WCPMVfdZu7Q==` | `ibm-plex-mono-latin-{300,400,500}-normal.woff2`, `ibm-plex-mono-latin-ext-{300,400,500}-normal.woff2` |

Licence texts: `fonts/OFL-Newsreader.txt`, `fonts/OFL-IBM-Plex-Mono.txt`. Latin and Latin Extended subsets (the
latter for Slovak č ď ľ ĺ ň ŕ š ť ž), split by `unicode-range` in `css/fonts.css` exactly as fontsource does, so the
browser downloads the extended file only when such a character is on the page. Symbols outside both (☉, ≈) fall back
to a system font. All files come unchanged from the two verified tarballs above.
