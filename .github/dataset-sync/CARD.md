# Token launches on Solana, Base and BNB Smart Chain

This dataset accompanies *A five-layer data resource for token launches across three blockchain ecosystems*.
Start with `registry` for the 367,373 successful launches from 8 through 14 October 2026 UTC.
The study covers Pump.fun on Solana (330,061), Clanker on Base (1,535) and Four.meme V2 on BNB Smart Chain (35,777).
Each chain has one platform, so their separate effects cannot be identified from this comparison alone.

## Read one table at a time

[Table names, row counts and SHA-256 checksums](tables.csv) cover 46 configurations.
Each has one split named `train`, containing the full table. This label carries no statistical meaning.

```python
from datasets import load_dataset

launches = load_dataset(
    "global-nomad-nexus/web3ai4io-threechain-launches",
    "registry", split="train", streaming=True,
)
print(next(iter(launches))["token_id"])
```

| Data | How to use it |
| --- | --- |
| Launches and metadata (6 tables) | Join on `token_id`. The `creation_events` alias reads the same files as `registry`. Count launches only once. |
| Polymarket (9 tables) | The 28 mappings describe chains, platforms or economic events. One token can have many matches. Prices refer to buckets ending strictly before creation within 24 hours. |
| Market and network activity (15 tables) | Match by chain, asset and completed time interval. The second-level candles track SOL, ETH and BNB. A single Base pool supplies the pool series. |
| News (3 tables), rules (5) and shared economic conditions (8) | Keep publication dates, rule documentation dates and economic reference periods separate. The news records contain selected facts without sentiment scores. |

Only 4,668 Solana tokens had scheduled metadata collection. The 18,672 checkpoints include 16,736 observed JSON responses, 1,924 request failures and 12 parse or evidence failures.
Use `metadata_coverage` to distinguish these states. T0 can occur after creation.
The historical archive has four transactions with unresolved signatures and lacks raw response bodies.
Token-level trading histories, transfers and holder balances require separate collection.

## Reproducibility

The [P3 v6 manifest](pilots/shilin_v2/metadata/tables.json) lists the 15 selected tables from the
[registry release](https://github.com/Global-Nomad-Nexus/Web3AI4IO-SD-Template/tree/shilin_v2/pilots/shilin_v2).
Each gzip CSV shard contains a header. For a full-table checksum, decompress in shard order and skip the repeated headers after the first shard.
Read address and identifier columns as strings to preserve case, precision and leading zeros.
See the [registry dictionary](pilots/shilin_v2/metadata/data_dictionary.csv).

The [ecosystem manifest](ecosystem-context/metadata/manifest.json) identifies 25 CSVs and six Parquet tables.
The [dictionary](ecosystem-context/metadata/fields.csv), [methods](ecosystem-context/metadata/METHODS.md)
and [reconstruction instructions](https://github.com/Global-Nomad-Nexus/Web3AI4IO-SD-Template/tree/shilin_v2/ecosystem-context/reproduce) document the inputs.
Pin the dataset revision and cite the specific tables used. The two historical Pump.fun rule windows overlap the master table and are excluded from this count.

## Rights and attribution

Each source retains its own terms. The authors claim no blanket data license.
Consult the [registry rights statement](pilots/shilin_v2/DATA_RIGHTS.md), [provider register](pilots/shilin_v2/source/2026-10-27/registry_polymarket/p4/configs/source_rights.csv),
[ecosystem source notices](ecosystem-context/metadata/SOURCES.md) and [attribution inventory](ecosystem-context/metadata/inventory.csv).
Some third-party permissions still require review. Check these conditions before redistribution and do not infer personal identities from wallet addresses.

Credit Binance Vision for consolidated candles, UTC conversions, returns and rolling measures under CC BY-NC-SA 4.0.
The Base pool valuation also incorporates Binance prices. Credit Coin Metrics under CC BY-NC 4.0 and inherited terms, and CoinSpectrum and growthepie under CC BY 4.0.
Credit SonarX and BNB Chain for the respective AWS Public Blockchain Data records. Source: CoinMarketCap (https://coinmarketcap.com).
Keep original citations for Raydium, platform documentation, news, BLS and U.S. Treasury observations.

The Effective Federal Funds Rate (EFFR) is subject to the Terms of Use posted at
newyorkfed.org. The New York Fed is not responsible for publication of the EFFR by
the NatureSD research team, does not endorse any particular republication, and has
no liability for your use.
