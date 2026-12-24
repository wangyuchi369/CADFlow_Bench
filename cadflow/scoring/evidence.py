"""Frozen-evidence handling shared by all unified rubric records.

Stores immutable snapshots of cited files.
Scoring definitions live in protocol.py.
"""
from contextlib import contextmanager
import hashlib,json,os,stat,struct,time,uuid
from pathlib import Path,PurePosixPath
from . import SCHEMA
from .io import write_json
EVIDENCE_KINDS={"native_measurement","image","candidate_document","delivery_inventory"}

def validate_record(*args,**kwargs):
    from .protocol import validate_record as impl
    return impl(*args,**kwargs)

def target_inventory(contract):
    from .protocol import target_inventory as impl
    return impl(contract)

def safe_child(root: Path, relative: str) -> Path:
    if not isinstance(relative, str) or not relative or "\\" in relative:
        raise ValueError("Evidence path must use a nonempty portable relative POSIX path")
    parts = PurePosixPath(relative)
    if parts.is_absolute() or any(p in ("..", ".") for p in parts.parts) or ":" in relative:
        raise ValueError("Absolute or traversal path rejected")
    root = root.resolve()
    path = root.joinpath(*parts.parts)
    if not path.resolve().is_relative_to(root) or any(p.is_symlink() for p in [path, *path.parents] if p.is_relative_to(root)):
        raise ValueError("Symlink or escaping evidence path rejected")
    return path

def evidence_receipt(root: Path, entry: dict) -> dict:
    if entry.get("kind") not in EVIDENCE_KINDS:
        raise ValueError("Unknown evidence kind")
    if not isinstance(entry.get("observation"), str) or not entry["observation"].strip():
        raise ValueError("Evidence requires a concrete observation, not only a path")
    path = safe_child(root, entry.get("path"))
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError("Evidence file missing or empty")
    data = path.read_bytes()
    actual = hashlib.sha256(data).hexdigest()
    if entry.get("sha256") not in (None, actual):
        raise ValueError("Evidence hash does not match file")
    receipt = {"path": entry["path"], "kind": entry["kind"], "observation": entry["observation"],
               "sha256": actual, "size_bytes": len(data)}
    if entry["kind"] == "image":
        if data[:8] != b"\x89PNG\r\n\x1a\n" or len(data) < 33 or data[12:16] != b"IHDR":
            raise ValueError("Image evidence must be a PNG with an IHDR")
        width, height = struct.unpack(">II", data[16:24])
        if min(width, height) < 32:
            raise ValueError("Image evidence is too small for inspection")
        receipt.update(width=width, height=height)
    return receipt

@contextmanager
def _snapshot_directory(root_fd: int, parts: tuple[str, ...], *, create: bool = False):
    """Pin every directory component instead of following a replaced symlink."""
    current = os.dup(root_fd)
    try:
        for name in parts:
            if create:
                try:
                    os.mkdir(name, dir_fd=current)
                except FileExistsError:
                    pass
            child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                            dir_fd=current)
            os.close(current)
            current = child
        yield current
    finally:
        os.close(current)

def _snapshot_read(directory_fd: int, name: str) -> bytes:
    # NONBLOCK lets fstat reject a FIFO without waiting for a writer.
    descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                         dir_fd=directory_fd)
    with os.fdopen(descriptor, "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError("Evidence snapshot requires a regular file")
        return source.read()

def _publish_snapshot(directory_fd: int, name: str, data: bytes) -> None:
    try:
        existing = _snapshot_read(directory_fd, name)
    except FileNotFoundError:
        existing = None
    if existing is not None:
        if existing != data:
            raise ValueError("Existing evidence snapshot does not match its content hash")
        return
    temporary = ".snapshot-" + uuid.uuid4().hex
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o444, dir_fd=directory_fd)
    try:
        with os.fdopen(descriptor, "wb") as target:
            target.write(data)
            target.flush()
            os.fsync(target.fileno())
        try:
            # Publish a complete new inode; never truncate or overwrite a winner.
            os.link(temporary, name, src_dir_fd=directory_fd, dst_dir_fd=directory_fd,
                    follow_symlinks=False)
        except FileExistsError:
            pass
        if _snapshot_read(directory_fd, name) != data:
            raise ValueError("Existing evidence snapshot does not match its content hash")
    finally:
        os.unlink(temporary, dir_fd=directory_fd)

def _freeze_evidence(root: Path, evidence: list[dict]) -> list[dict]:
    """Copy only bytes whose hash still matches the already validated receipt."""
    if not evidence:
        return []
    # Fail closed on platforms without descriptor-relative, no-follow access.
    # The default (non-freezing) protocol remains unchanged on those platforms.
    if (any(not hasattr(os, name) for name in ("O_DIRECTORY", "O_NOFOLLOW", "O_NONBLOCK"))
            or not {os.open, os.mkdir, os.link, os.unlink} <= os.supports_dir_fd):
        raise ValueError("Safe evidence freezing is unavailable on this platform")
    root = Path(root).resolve(strict=True)
    descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    frozen = []
    try:
        for receipt in evidence:
            safe_child(root, receipt["path"])
            parts = PurePosixPath(receipt["path"]).parts
            with _snapshot_directory(descriptor, parts[:-1]) as source_dir:
                data = _snapshot_read(source_dir, parts[-1])
            if (hashlib.sha256(data).hexdigest() != receipt["sha256"]
                    or len(data) != receipt["size_bytes"]):
                raise ValueError("Evidence changed after validation; refusing to freeze it")
            relative = "evidence/record_snapshots/" + receipt["sha256"]
            with _snapshot_directory(descriptor, ("evidence", "record_snapshots"), create=True) as destination:
                _publish_snapshot(destination, receipt["sha256"], data)
            # A pinned directory can be renamed while it is open. Verify the
            # path the ledger will reference, rather than only that old handle.
            with _snapshot_directory(descriptor, ("evidence", "record_snapshots")) as destination:
                if _snapshot_read(destination, receipt["sha256"]) != data:
                    raise ValueError("Published evidence snapshot path changed")
            frozen.append({**receipt, "path": relative})
    except OSError as exc:
        raise ValueError("Evidence snapshot path is unavailable or unsafe") from exc
    finally:
        os.close(descriptor)
    return frozen

def commit_record(contract: dict, record: dict, evidence_root: Path, ledger: Path, candidate_id: str,
                  *, freeze_evidence: bool = False,
                  programmatic: bool = False) -> Path:
    is_program = contract.get('evaluation_routes', {}).get(record.get('target'), {}).get('track') == 'programmatic'
    if is_program != programmatic:
        raise ValueError('Programmatic F results are owned by the fixed runner, not the agent record interface')
    if type(freeze_evidence) is not bool:
        raise ValueError("freeze_evidence must be a boolean")
    validated = validate_record(contract, record, evidence_root, candidate_id)
    ledger.mkdir(parents=True, exist_ok=True)
    identity = {"schema": SCHEMA, "task_id": contract["task_id"], "candidate_id": candidate_id,
                "contract_sha256": hashlib.sha256(json.dumps(contract, sort_keys=True, ensure_ascii=False).encode()).hexdigest()}
    identity_path = ledger / "identity.json"
    # Exclusive creation prevents cross-candidate reuse. Each event is immutable
    # and uniquely named, so parallel units never contend for one result file.
    temporary_identity = ledger / f".identity-{uuid.uuid4().hex}.json"
    write_json(temporary_identity, identity)
    try:
        try:
            os.link(temporary_identity, identity_path)
        except FileExistsError:
            if json.loads(identity_path.read_text(encoding="utf-8")) != identity:
                raise ValueError("Ledger is bound to a different contract or candidate")
    finally:
        temporary_identity.unlink(missing_ok=True)
    if freeze_evidence:
        prior = validated["evidence"]
        validated["evidence"] = _freeze_evidence(evidence_root, prior)
    validated["committed_at_ns"] = time.time_ns()
    event = ledger / "events" / f"{validated['committed_at_ns']}-{uuid.uuid4().hex}.json"
    write_json(event, validated)
    return event

def load_records(contract: dict, ledger: Path, candidate_id: str, evidence_root: Path | None = None) -> dict:
    records = {}
    if not ledger.exists():
        return records
    identity_path = ledger / "identity.json"
    if identity_path.exists():
        expected_hash = hashlib.sha256(json.dumps(contract, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        identity = json.loads(identity_path.read_text(encoding="utf-8"))
        if identity.get("candidate_id") != candidate_id or identity.get("task_id") != contract["task_id"] or identity.get("contract_sha256") != expected_hash:
            raise ValueError("Ledger identity mismatch")
    inventory = target_inventory(contract)
    for path in sorted((ledger / "events").glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        key = (record.get("kind"), record.get("target"))
        if record.get("candidate_id") != candidate_id or record.get("task_id") != contract["task_id"] or key not in inventory:
            raise ValueError("Foreign event in ledger")
        if evidence_root is not None:
            record = validate_record(contract, record, evidence_root, candidate_id)
        records[key] = record
    return records
