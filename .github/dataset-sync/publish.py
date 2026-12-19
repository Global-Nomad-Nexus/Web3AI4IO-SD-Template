"""Publish a validated staging directory in a single, non-destructive Hub commit."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path

from huggingface_hub import HfApi, CommitOperationAdd

TARGET = "global-nomad-nexus/web3ai4io-threechain-launches"
SOURCE = "Global-Nomad-Nexus/Web3AI4IO-SD-Template"
RECEIPT = "github-snapshot.json"


def digests(path):
    size = path.stat().st_size
    git = hashlib.sha1(f"blob {size}\0".encode())
    sha = hashlib.sha256()
    with path.open("rb") as fp:
        for block in iter(lambda: fp.read(1024 * 1024), b""):
            git.update(block)
            sha.update(block)
    return {"bytes": size, "sha256": sha.hexdigest(), "blob": git.hexdigest()}


def matches(entry, expected):
    if entry is None or entry.size != expected["bytes"]:
        return False
    if entry.lfs is not None:
        return entry.lfs.sha256 == expected["sha256"]
    return entry.blob_id == expected["blob"]


def inventory(path):
    result = {}
    for file in sorted(path.rglob("*")):
        name = file.relative_to(path).as_posix()
        if file.is_symlink() or any(p.startswith(".") for p in Path(name).parts):
            raise ValueError(f"Unexpected file {name}")
        if file.is_file():
            result[name] = digests(file)
    if "README.md" not in result or len(result) < 3 or RECEIPT in result:
        raise ValueError("Invalid staging directory")
    return result


def tree(api, rev):
    return {f.path: f for f in api.list_repo_tree(
        TARGET, revision=rev, repo_type="dataset", recursive=True) if hasattr(f, "blob_id")}


def publish(api, stage, revision, write):
    if not re.fullmatch("[a-f0-9]{40}", revision):
        raise ValueError("Expected a full Git commit ID")
    current = inventory(stage)
    head = api.dataset_info(TARGET).sha
    remote = tree(api, head)
    previous = {}
    if RECEIPT in remote:
        record = json.loads(Path(api.hf_hub_download(
            TARGET, RECEIPT, repo_type="dataset", revision=head)).read_text())
        if record["source"] != SOURCE or record["dataset"] != TARGET:
            raise ValueError("This snapshot belongs to a different repository")
        previous = record["files"]
    removed = previous.keys() - current.keys()
    if removed:
        raise ValueError(f"Refusing to drop previously published files: {sorted(removed)}")
    changed = []
    for name, expected in current.items():
        entry = remote.get(name)
        if matches(entry, expected):
            continue
        if entry and (name not in previous or not matches(entry, previous[name])):
            raise ValueError(f"File edited outside this workflow: {name}")
        changed.append(name)
    print(f"{TARGET} at {head}: {len(current)} staged files, {len(changed)} updates")
    if not changed and current == previous:
        print("Verified all files. No new commit needed.")
        return
    if not write:
        print("Dry run. No writes.")
        return
    receipt = {"source": SOURCE, "revision": revision, "dataset": TARGET, "files": current}
    data = (json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode()
    ops = [CommitOperationAdd(path_in_repo=k, path_or_fileobj=stage / k) for k in changed]
    ops.append(CommitOperationAdd(path_in_repo=RECEIPT, path_or_fileobj=data))
    info = api.create_commit(repo_id=TARGET, repo_type="dataset", operations=ops,
                             commit_message=f"Sync {SOURCE} at {revision[:12]}", parent_commit=head)
    verified = tree(api, info.oid)
    errors = [k for k, v in current.items() if not matches(verified.get(k), v)]
    receipt_file = api.hf_hub_download(TARGET, RECEIPT, repo_type="dataset", revision=info.oid)
    if errors or Path(receipt_file).read_bytes() != data:
        raise ValueError(f"Hub verification failed: {errors}")
    print(f"Verified {len(current)} files and the receipt at {info.commit_url}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    if os.getenv("GITHUB_ACTIONS") == "true":
        if (os.environ["GITHUB_REPOSITORY"] != SOURCE or os.environ["GITHUB_REF"] != "refs/heads/main"
                or os.environ["HF_OIDC_RESOURCE"] != "datasets/" + TARGET):
            raise SystemExit("Invalid publication context")
    publish(HfApi(token=True), args.stage, args.revision, args.publish)
