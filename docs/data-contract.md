# A02 — Candle data contract (prototype)

Each record identifies an observation interval using timezone-aware opening and exclusive closing timestamps. Inputs are normalized to UTC. The expected interval is explicit and positive. The series must be ordered and contiguous; duplicate, missing, overlapping and out-of-order bars are rejected without imputation. This contract is suitable for regularly sampled, uninterrupted series; session calendars are not yet modeled.

OHLC prices must be finite and positive, low must not exceed open/close, high must not be below open/close, and volume must be finite and nonnegative. Values use decimal strings, integers or Decimal; floats and booleans are rejected. The volume unit and adjustment conventions are not yet modeled.

Instrument and source labels are mandatory. These are descriptive metadata, not authenticated provenance. Future work: retrieval manifests, content hashes, provider timestamps, publication/arrival timestamps, exchange calendars, and immutable input snapshots.

No real data is downloaded. The synthetic tests do not establish availability at decision time, empirical performance or source authenticity. This validator is not yet integrated with the financial engine.

The current prototype additionally requires opening times on the UTC epoch grid, and shares the engine numeric domain: plain decimal strings, integers or Decimal; 28 significant digits, exponent within ±28 and nonzero adjusted magnitude within ±24. A source label alone does not authenticate provenance.
