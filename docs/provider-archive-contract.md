# A14.2 — Offline provider CSV profiles (2026-11-29)

Provider references reviewed:
- Binance Vision format: https://github.com/binance/binance-public-data/blob/master/README.md
- Binance dataset terms: https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md
- Kraken downloadable OHLCVT: https://support.kraken.com/articles/360047124832-downloadable-historical-ohlcvt-open-high-low-close-volume-trades-data
- Kraken EEA terms: https://www.kraken.com/legal/eea-terms
- Alpha Vantage daily documentation: https://www.alphavantage.co/documentation/
- Alpha Vantage terms: https://www.alphavantage.co/terms_of_service/

The Binance dataset terms state CC BY-NC-SA 4.0 unless otherwise designated; the code license is distinct. Kraken makes OHLCVT files available, but this review does not establish redistribution permission. Alpha Vantage offers daily raw prices through a keyed API; its personal-use license does not establish public redistribution permission. Full daily history requires premium access. None of these references is a grant of rights by AUREON. No provider data was downloaded or redistributed. Only original invented fixtures are included. Users must review applicable current terms and document authorization before acquisition/use. Do not copy data into an MIT-licensed repository by default.

Profiles: Binance spot headerless 12-column CSV, explicit millisecond era before 2025-01-01 UTC and microsecond era thereafter, inclusive close checked and converted to exclusive close. Fixed aligned intervals only; no weekly/monthly bars or mixed eras. Kraken headerless seven-column OHLCVT, assumed epoch seconds; only supported fixed intervals, missing traded intervals rejected rather than filled. Alpha Vantage raw daily CSV profile assumes timestamp,open,high,low,close,volume header; preserves strictly increasing or decreasing session dates, including weekends/holidays as gaps without interpreting them. No session opening or closing times inferred, no corporate-action adjustments or point-in-time revision history. The profiles are tested on invented records, not validated against downloaded provider responses.

The exact input CSV bytes, canonical manifest and caller-held digest are separate preservation objects. The manifest binds profile, declared metadata, normalized OHLCV and raw SHA-256. Extra provider columns are retained only in original bytes, not in normalized OHLCV. No ZIP extraction or slicing large provider files is implemented; archive chunks are limited to 2,048 rows, 2 MB raw and 16 KiB manifest. A chunk is not an authenticated complete provider file. No provider checksum or authenticated transport claim. All publication and actual availability remain unknown, and the archive exposes no financial CandleSeries. No network, credentials, real orders or financial admission. The module cannot detect forged provider labels or independently establish usage rights.

Validation: local regression and fixed manifest vectors on invented fixtures. The attempted read-only model review timed out without findings; external review remains pending.
