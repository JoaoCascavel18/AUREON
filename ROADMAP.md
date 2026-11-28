# AUREON research roadmap

This is a proposed technical roadmap, not a release schedule or a claim that the work is complete.

## Baseline: v0.1.0-alpha.1

The public alpha contains synthetic reference implementations A01–A10, 108 unit tests and seven executable examples. CI passed on four Python versions. The release is not production-ready.

## Next milestone: stronger synthetic reproducibility

- [ ] Integrate the A08 alternative execution model with A05 chronological evaluation and A06 synthetic replay, using explicit engine identifiers and matched baseline assumptions.
- [ ] Extend A07 metrics to exact-rational A08 outputs with bounded numeric conversions.
- [ ] Add independent execution fixtures and adversarial tests for partial exits, residual positions and fee/capacity changes.
- [ ] Extend A09 reports to include holdout, walk-forward and receipt-audit outputs.
- [ ] Improve input/resource bounds and prefix replay performance without changing accounting semantics.
- [ ] Expand packaging checks and verify release artifacts in CI.

## Later: evidence quality and research methodology

- [ ] Define immutable data manifests, source provenance and modeled versus actual availability.
- [ ] Design independently preserved preregistration anchors and restart-safe journals.
- [ ] Add session calendars, unit conventions and missing-data policies.
- [ ] Evaluate statistical robustness, selection bias and sensitivity to modeling choices.
- [ ] Consider legally redistributable public-market datasets only after documented review of data rights, provenance and timing.

## Contribution entry points

Small reproducible tests, independent arithmetic verification, documentation, report accessibility and resource-boundary checks are appropriate first contributions. Discuss larger architectural changes before implementation.

No real-fund execution, exchange credentials, investment recommendations or claims of profitability are planned for this synthetic research milestone.
