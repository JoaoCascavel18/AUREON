# Contributing to AUREON

AUREON is an early synthetic quantitative research toolkit. Contributions should improve reproducibility, numerical correctness, documentation or test coverage, not promote trading results.

- Open an issue describing the problem, assumptions, and a minimal synthetic reproducer.
- Keep changes small, document model choices and limitations, and add tests.
- Run the standard-library regression suite: `PYTHONPATH=src python -B -m unittest discover -s tests -v`.
- Never include credentials, private source code, personal information, proprietary datasets, real order endpoints or unlicensed material.
- Clearly identify synthetic fixtures and any external dependency or license. Do not copy code or data without permission.
- Do not interpret synthetic results as evidence of market profitability.

Maintainers review external contributions before merging. Do not run unreviewed external code in a maintainer's personal environment. CI uses hosted ephemeral runners and should receive no project secrets. By submitting a contribution, you confirm that you have the right to submit it under the MIT license.
