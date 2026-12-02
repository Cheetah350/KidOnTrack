# Third-party notices

KidOnTrack project code is licensed under AGPL-3.0-only (see LICENSE). This does not change the licenses of independently licensed components, assets, fonts, libraries or tools.

- Font Awesome Free icons: CC BY 4.0; fonts: SIL OFL 1.1; code: MIT. See [retained upstream notice](kidontrack/static/icons/LICENSE.txt).
- Python dependencies: see requirements.txt and requirements-validated.txt for the dependency inventory. Retain the exact installed distribution metadata and license texts in distribution packages.
- Browser OCR/PDF dependencies: see scripts/ocr/package-lock.json; scripts/vendor-ocr.sh retains upstream license files with the generated resources. Verify all redistributed OCR model and PDF assets against their upstream terms.
- Android Gradle dependencies, Apple SDK/frameworks, Windows .NET and WebView2 components: see the native project files. Follow applicable upstream redistribution terms; preserve third-party notices and avoid claiming AGPL ownership of those components.
- Optional external data: observe provider-specific data licenses and attribution (e.g. OpenHolidays and Open-Meteo). No third-party data service is required for the local core.

This inventory is not a completed dependency license compliance audit. Before releasing binaries, verify the resolved dependency licenses, all redistribution rights, notices, build instructions and the Corresponding Source for the exact release, including changes to copyleft dependencies where required. Do not distribute unsigned or unvalidated artifacts as a final release.
