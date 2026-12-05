# renpy-ios-base

Generic unsigned iOS base `.ipa` builder for **Ren'Py 7.8.7** (Python 2.7 branch) using GitHub Actions (`macos-15`) and `renios`.

## How it works

1. The GitHub Actions workflow in `.github/workflows/build.yml` downloads the official Ren'Py 7.8.7 SDK + `renios` support package, generates an Xcode project from `stub/`, builds an unsigned `Release-iphoneos` `.app`, and packages it as `RenPyBase-7.8.7-unsigned.ipa`.
2. Locally, you can extract a Ren'Py Android APK's `assets/x-game/` directory with `scripts/extract_and_optimize.py` and inject the `game/` directory into the base `.ipa` with `scripts/assemble_ipa.py`.
3. Install the resulting unsigned `.ipa` on iOS using Sideloadly or SideStore.
