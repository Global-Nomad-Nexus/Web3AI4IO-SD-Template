"""Prepare only the three-chain release. Uses the standard library and a local checkout."""
import argparse
import csv
import gzip
import hashlib
import json
import re
import shutil
from pathlib import Path

CORE = "pilots/shilin_v2"
ECO = "ecosystem-context"
RIGHTS = "source/2026-10-27/registry_polymarket/p4/configs/source_rights.csv"
CORE_TABLES = """registry creation_events token_id_crosswalk token_metadata_status
metadata_observations metadata_coverage pm_candidate_catalogue pm_markets pm_outcomes
pm_activity pm_prices pm_mapping token_expectations_at_creation pm_match_status context_daily""".split()

# A change to the publication scope needs review even if upstream adds files.
ECO_FILES = """
base/layer2/aws_network_second.parquet
base/layer2/chain_metrics.csv
base/layer2/eth_usdc_binance_hourly.csv
base/layer2/eth_usdc_market_second.parquet
base/layer2/uniswap_v2_weth_usdc_pool_second.parquet
base/layer3/news_facts.csv
base/layer4/mechanism-facts.csv
base/layer4/version_timeline.csv
bsc/layer2/aws_network_second.parquet
bsc/layer2/bnb_usdc_binance_hourly.csv
bsc/layer2/bnb_usdc_market_second.parquet
bsc/layer2/bnb_usdc_price_metrics_hourly.csv
bsc/layer3/news_facts.csv
bsc/layer4/four_meme_mechanisms.csv
bsc/layer4/four_meme_timeline.csv
shared/layer5/binance_spot_daily.csv
shared/layer5/bls_initial_release.csv
shared/layer5/coinmetrics_assets_daily.csv
shared/layer5/coinspectrum_assets.csv
shared/layer5/coinspectrum_global.csv
shared/layer5/crypto_global.csv
shared/layer5/macro_observations.csv
shared/layer5/treasury_10y.csv
solana/layer2/raydium_pool_liquidity_daily.csv
solana/layer2/rpc_hourly_sample_selection.csv
solana/layer2/rpc_transaction_count_sample_blocks.csv
solana/layer2/rpc_transaction_counts_hourly.csv
solana/layer2/sol_usdt_binance_hourly.csv
solana/layer2/sol_usdt_market_second.parquet
solana/layer3/news_facts.csv
solana/layer4/mechanism-facts.csv
""".split()


def check(ok, message):
    if not ok:
        raise ValueError(message)


def file_at(root, relative):
    path = root
    for segment in relative.split("/"):
        check(re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*", segment), relative)
        path /= segment
        check(not path.is_symlink(), f"Symlink forbidden: {relative}")
    check(path.is_file() and path.stat().st_size > 0, f"Missing or empty: {relative}")
    return path


def stage(source, output, relative, record=None):
    src = file_at(source, relative)
    dst = output / relative
    dst.parent.mkdir(parents=True, exist_ok=True)
    with src.open("rb") as inp, dst.open("xb") as out:
        shutil.copyfileobj(inp, out, length=1024 * 1024)
    if record:
        if "bytes" in record:
            check(dst.stat().st_size == record["bytes"], f"Size mismatch: {relative}")
        with dst.open("rb") as inp:
            digest = hashlib.file_digest(inp, "sha256").hexdigest()
        check(digest == record["sha256"], f"SHA-256 mismatch: {relative}")
    return dst


def verify_csv(path, columns, rows, opener=open):
    with opener(path, "rt", encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        check(next(reader) == columns, f"Header mismatch: {path}")
        check(sum(1 for _ in reader) == rows, f"Row count mismatch: {path}")


def stage_core(source, output, table):
    digest = hashlib.sha256()
    total = count = 0
    header = None
    paths = []
    for i, part in enumerate(table["parts"], 1):
        path = f"data/{table['id']}/part-{i:04}.csv.gz"
        check(part["path"] == path, f"Unexpected shard name or order: {path}")
        paths.append(f"{CORE}/{path}")
        dst = stage(source, output, paths[-1], part)
        # Hash the byte-exact CSV with just one header. Never split multiline records.
        with gzip.open(dst, "rb") as stream:
            current = stream.read(table["header_bytes"])
            if header is None:
                header = current
                digest.update(header)
                total += len(header)
            check(header == current, f"Header differs: {path}")
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                total += len(chunk)
                check(total <= table["bytes"], f"Unexpected expansion: {path}")
                digest.update(chunk)
        verify_csv(dst, table["columns"], part["rows"], gzip.open)
        count += part["rows"]
    check(paths and total == table["bytes"] and count == table["rows"]
          and digest.hexdigest() == table["sha256"], f"CSV integrity failure: {table['id']}")
    return paths


def prepare(source, output, revision):
    check(re.fullmatch("[0-9a-f]{40}", revision), "Expected the full source commit ID")
    check(not source.is_symlink() and source.is_dir(), "Expected a source directory")
    check(not output.is_symlink(), "Output must not be a symlink")
    output.mkdir(parents=True, exist_ok=True)
    check(not any(output.iterdir()), "Output must be empty")
    csv.field_size_limit(32 * 1024 * 1024)

    manifest = f"{CORE}/metadata/tables.json"
    core = json.loads(file_at(source, manifest).read_text(encoding="utf-8"))
    core["tables"] = [t for t in core["tables"] if t["id"].startswith("p3_v6/")]
    tables = {t["id"].split("/", 1)[1]: t for t in core["tables"]}
    check(len(core["tables"]) == len(CORE_TABLES) and set(tables) == set(CORE_TABLES),
          "Expected the 15 declared P3 v6 tables")
    alias = tables["creation_events"]
    check(alias.get("alias_of") == "p3_v6/registry" and "parts" not in alias
          and all(alias[k] == tables["registry"][k] for k in ("bytes", "rows", "columns", "sha256")),
          "Creation events must be an exact alias of registry")

    for name in [f"{CORE}/DATA_RIGHTS.md", f"{CORE}/{RIGHTS}", f"{CORE}/metadata/data_dictionary.csv",
                 *[f"{ECO}/metadata/{n}" for n in ("fields.csv", "inventory.csv", "SOURCES.md",
                                                    "METHODS.md", "reproduction.csv")]]:
        stage(source, output, name)
    (output / manifest).write_text(json.dumps(core, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    configs, index = [], []
    for name in CORE_TABLES:
        t = tables[name]
        if name == "creation_events":
            paths = configs[0]["data_files"]
        else:
            check("alias_of" not in t, f"Unexpected alias: {name}")
            paths = stage_core(source, output, t)
        configs.append({"config_name": name, "data_files": paths})
        index.append((name, t["rows"], len(paths), t["sha256"]))
    configs[0]["default"] = True

    eco_path = stage(source, output, f"{ECO}/metadata/manifest.json")
    records = json.loads(eco_path.read_text(encoding="utf-8"))
    check(sorted(t["path"] for t in records) == ECO_FILES, "Unexpected ecosystem table inventory")
    for t in sorted(records, key=lambda entry: entry["path"]):
        relative = f"{ECO}/data/{t['path']}"
        dst = stage(source, output, relative, t)
        if dst.suffix == ".csv":
            verify_csv(dst, t["columns"], t["rows"])
        else:
            with dst.open("rb") as inp:
                check(inp.read(4) == b"PAR1", relative)
                inp.seek(-4, 2)
                check(inp.read() == b"PAR1", relative)
        name = t["path"].rsplit(".", 1)[0].replace("/", "_").replace("-", "_")
        configs.append({"config_name": name, "data_files": [relative]})
        index.append((name, t["rows"], 1, t["sha256"]))

    with (output / "tables.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["config", "rows", "files", "table_sha256"])
        writer.writerows(index)
    card = file_at(Path(__file__).parent, "CARD.md").read_text(encoding="utf-8")
    header = ["---", "pretty_name: Three-chain token launches and ecosystem context",
              "license: other", "license_name: source-specific", "license_link: https://huggingface.co/datasets/global-nomad-nexus/web3ai4io-threechain-launches/blob/main/RIGHTS.md",
              "tags: [blockchain, solana, base, bsc, token-launches, polymarket]", "configs:"]
    for config in configs:
        header.append(f"- config_name: {config['config_name']}")
        if config.get("default"):
            header.append("  default: true")
        header.append("  data_files:")
        header.append("  - split: train")
        header.append("    path:")
        header.extend(f"    - {path}" for path in config["data_files"])
    rights = card.split("## Rights and attribution\n", 1)[1]
    (output / "RIGHTS.md").write_text("# Rights and attribution\n" + rights, encoding="utf-8")
    (output / "README.md").write_text("\n".join(header) + "\n---\n\n" + card, encoding="utf-8")
    print(f"Verified {len(configs)} logical tables at {revision}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    prepare(**vars(parser.parse_args()))
