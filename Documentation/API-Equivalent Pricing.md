# API-equivalent pricing

Syntax 0.4.0 adds a local public pricing catalog and request-level estimates. It continues to execute through ChatGPT sign-in. No API key or separately billed model invocation is used for pricing or verification.

## Catalog

Settings → Connection & models → API pricing lists Standard, global USD rates per million tokens, with short and long context bands, input, cached input, cache-write and output rates. Model access and published API pricing are separate. Unrecognized identifiers are unavailable; Syntax never borrows another model's price.

The bundled source was fetched from https://developers.openai.com/api/docs/pricing.md. Refresh downloads only this public page over HTTPS (25-second timeout, 2 MiB limit, redirects restricted to the official host). It sends no library or participant content. The parser validates the Standard table's column schema, context threshold, identifiers and numeric prices before committing. Format changes or download failures retain the previous catalog. Refresh is manual; there is no undocumented pricing endpoint or scheduled scraper.

Each catalog is an immutable database record with checked timestamp, source SHA-256 and content-addressed copies of the original document and parsed rates. The library v2 pricing extension is additive and idempotent. It does not alter research tables. Normal complete library backups include the database, source assets, rate snapshots and estimates.

## Calculation

For each attempt, select the exact effective model when exposed, otherwise the requested model. Compare its total input with 272,000 tokens and apply the corresponding entire-request rate band. Requests with no published matching price or missing input/output totals have no numeric estimate.

With all input categories reported, cost in USD is:

    ((input - cached - cache_write) × input_rate
      + cached × cached_rate
      + cache_write × cache_write_rate
      + output × output_rate) / 1,000,000

A dash in the cache-write column means no separate write rate: those tokens use the ordinary input rate. Reasoning is already included in output. Zero measurements remain zero; missing measurements remain unavailable. If input-category counts are missing, calculate lower/upper bounds across possible allocations rather than assume zero. Bounds use Decimal arithmetic; saved values are unrounded decimal strings. Display totals use cents; details retain up to six decimals, with exact values in the saved JSON.

Cache-write counts come from the original content-addressed CLI event record; existing database token totals must agree with that event. No coding text is needed. Estimates include all attempts (including retries, failures and synthetic checks) with usable usage, grouped as Coding, Connection checks, Overall. Partially measured totals are labeled. Actual costs in attempts and coding manifests remain unchanged/unavailable.

## Run history and exports

A new model run freezes its catalog when queued. Later refreshes affect new runs only. Earlier runs without a binding expose “Estimate using current prices”; the user action creates a dated retrospective binding. It does not claim those prices were in effect on the original coding date. Bindings cannot be overwritten, including when no matching price exists.

During execution, a current estimate is updated atomically without duplicating the growing run history in the database. Completed, paused, blocked or cancelled runs save an immutable usage-and-price snapshot keyed by the usage hash. Reading a completed run does not reprice it. Files are under `Runs/<run ID>/Cost Estimates/<estimate ID>.json`. They contain the full pricing snapshot, basis/assumptions, per-attempt usage/source hashes, separate totals and `actual_api_charge: null`. Repeated unchanged progress does not duplicate records. Further attempts after resuming create a new saved estimate at the next stopping point, preserving prior versions. Active-run exports include a separately labeled provisional estimate.

Coding export packages include `API Cost Estimates.jsonl`, scoped to included runs and listed in the Export Manifest's SHA-256 map. It is a companion audit file, separate from the scientific export contract and actual measured costs. Settings can export the complete current price catalog as JSON. Source text, coding requests, assignments and outcomes are unchanged.

## Scope

The comparison basis is Standard API, global processing. It is not an inference about ChatGPT's internal service tier, cache billing, discounts or subscription charges. Fast, Ultrafast, Batch/Flex, regional premiums, tools and taxes are excluded. Costs are useful API-equivalent comparisons, not invoices or a promise of actual API charges. Source: https://developers.openai.com/api/docs/pricing and https://developers.openai.com/api/docs/guides/prompt-caching.
