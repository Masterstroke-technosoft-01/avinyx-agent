"""Records civic cases on the CivicAIRegistry contract and compares them with the database.

The contract keeps one permanent, public record per case ID, so only the six fields it defines are sent:
never the description, photo, reporter or GPS position.
"""
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy.orm import Session
from web3 import Web3
from web3.exceptions import TimeExhausted, TransactionNotFound
from web3.middleware import ExtraDataToPOAMiddleware

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.logging import logger
from app.models.agents import AgentTask
from app.models.audit import BlockchainLedger
from app.models.cases import Case

ABI_PATH = Path(__file__).resolve().parent.parent / "blockchain" / "CivicAIRegistry.json"
RECEIPT_TIMEOUT_S = 60

# Order of `enum IssueType` in the deployed contract
ISSUE_TYPES = ["Pothole", "Garbage", "Flooding", "OpenManhole", "BurstPipe", "Fire", "TrafficJam"]
INTENT_TO_ISSUE = {
    "road_hazard_pothole": "Pothole",
    "sanitation_waste_overflow": "Garbage",
    "water_drainage_issue": "Flooding",
    "open_manhole_hazard": "OpenManhole",
    "pipeline_burst_drainage": "BurstPipe",
    "hazardous_emergency": "Fire",
    "traffic_congestion": "TrafficJam",
    "traffic_congestion_alert": "TrafficJam",
}

# Contract limits (bytes, not characters)
MAX_TEXT_BYTES = 64
MAX_LABELS = 20
MAX_LABEL_BYTES = 32

# One transaction at a time: parallel sends from the same wallet would reuse a nonce
_send_lock = threading.Lock()
# Records new cases after AI analysis without delaying the upload response
_recorder = ThreadPoolExecutor(max_workers=1, thread_name_prefix="blockchain")


class BlockchainNotConfigured(Exception):
    """The BLOCKCHAIN_* settings are missing."""


class CaseNotRecordable(Exception):
    """The contract has no valid way to represent this case."""


class BlockchainError(Exception):
    """The transaction was rejected by the network."""


def _clip(text: str, max_bytes: int) -> str:
    return text.encode("utf-8")[:max_bytes].decode("utf-8", "ignore").strip()


@lru_cache(maxsize=1)
def _client():
    key = settings.BLOCKCHAIN_PRIVATE_KEY
    if not (settings.BLOCKCHAIN_RPC_URL and settings.BLOCKCHAIN_CONTRACT_ADDRESS and key and key.get_secret_value()):
        raise BlockchainNotConfigured()
    w3 = Web3(Web3.HTTPProvider(settings.BLOCKCHAIN_RPC_URL, request_kwargs={"timeout": 20}))
    w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
    contract = w3.eth.contract(
        address=Web3.to_checksum_address(settings.BLOCKCHAIN_CONTRACT_ADDRESS),
        abi=json.loads(ABI_PATH.read_text(encoding="utf-8")),
    )
    return w3, contract, w3.eth.account.from_key(key.get_secret_value())


def _labels(db: Session, case: Case) -> List[str]:
    """Vision tags of the case; complaints without a photo use their issue as the label."""
    task = (
        db.query(AgentTask)
        .filter(AgentTask.case_id == case.id, AgentTask.agent_type == "vision_orchestrator")
        .order_by(AgentTask.created_at)
        .first()
    )
    tags = ((task.result_data if task else None) or {}).get("tags") or []
    labels = sorted({label for label in (_clip(str(t), MAX_LABEL_BYTES) for t in tags) if label})
    return labels[:MAX_LABELS] or [_clip(case.ai_intent, MAX_LABEL_BYTES)]


def build_record(db: Session, case: Case) -> Dict[str, Any]:
    """The case as the contract stores it."""
    if case.status == "duplicate":
        raise CaseNotRecordable("This is a duplicate of another case, so it is not recorded on the blockchain.")
    issue = INTENT_TO_ISSUE.get(case.ai_intent or "")
    if not issue:
        raise CaseNotRecordable("This issue type is not supported by the blockchain contract.")
    return {
        "case_id": str(case.id),
        "issue_type": issue,
        "department": _clip(case.assigned_department or "", MAX_TEXT_BYTES) or "Unassigned",
        # App severity is 1-10, the contract's scale is 0-100
        "severity_score": max(0, min(100, (case.ai_severity or 0) * 10)),
        "ward": _clip(case.ward or "", MAX_TEXT_BYTES) or "Unassigned",
        "labels": _labels(db, case),
    }


def _read_record(contract, case_id: str) -> Optional[Dict[str, Any]]:
    if not contract.functions.caseExists(case_id).call():
        return None
    cid, issue, department, severity, ward, labels = contract.functions.getCase(case_id).call()
    return {
        "case_id": cid,
        "issue_type": ISSUE_TYPES[issue],
        "department": department,
        "severity_score": severity,
        "ward": ward,
        "labels": list(labels),
    }


def _ledger(db: Session, case: Case) -> Optional[BlockchainLedger]:
    return (
        db.query(BlockchainLedger)
        .filter(BlockchainLedger.case_id == case.id)
        .order_by(BlockchainLedger.created_at.desc())
        .first()
    )


def _is_pending(w3, tx_hash: str) -> bool:
    """True while a sent transaction is still waiting to be mined."""
    try:
        return w3.eth.get_transaction(tx_hash).get("blockNumber") is None
    except TransactionNotFound:
        return False


def _send(db: Session, case: Case, record: Dict[str, Any]) -> bool:
    """Send recordCase and wait for it. False if it was sent but is not mined yet."""
    w3, contract, account = _client()
    tx = contract.functions.recordCase(
        record["case_id"],
        ISSUE_TYPES.index(record["issue_type"]),
        record["department"],
        record["severity_score"],
        record["ward"],
        record["labels"],
    ).build_transaction({
        "from": account.address,
        "nonce": w3.eth.get_transaction_count(account.address, "pending"),
    })
    signed = account.sign_transaction(tx)

    # Saved before sending, so the hash is never lost if the connection drops
    entry = BlockchainLedger(case_id=case.id, transaction_hash=Web3.to_hex(signed.hash))
    db.add(entry)
    db.commit()

    w3.eth.send_raw_transaction(signed.raw_transaction)
    try:
        receipt = w3.eth.wait_for_transaction_receipt(signed.hash, timeout=RECEIPT_TIMEOUT_S)
    except TimeExhausted:
        return False
    if receipt["status"] != 1:
        db.delete(entry)
        db.commit()
        raise BlockchainError("The blockchain rejected the transaction.")
    logger.info(f"Case {case.id} recorded on blockchain: {entry.transaction_hash}")
    return True


def verify_case(db: Session, case: Case, record_if_missing: bool = False) -> Dict[str, Any]:
    """Compare a case with its on-chain record, optionally recording it first.

    state: not_recorded | pending | verified | changed (the database no longer matches the chain)
    """
    w3, contract, _ = _client()
    case_id = str(case.id)
    on_chain = _read_record(contract, case_id)
    pending = False

    if on_chain is None and record_if_missing:
        record = build_record(db, case)
        with _send_lock:
            # Another request may have recorded it while this one waited for the lock
            on_chain = _read_record(contract, case_id)
            if on_chain is None:
                previous = _ledger(db, case)
                pending = bool(previous and _is_pending(w3, previous.transaction_hash))
                if not pending:
                    pending = not _send(db, case, record)
                if not pending:
                    on_chain = _read_record(contract, case_id)
                    pending = on_chain is None  # this RPC node has not caught up yet

    entry = _ledger(db, case)
    if on_chain is None and not pending and entry:
        pending = _is_pending(w3, entry.transaction_hash)

    differences = []
    if on_chain:
        try:
            current = build_record(db, case)
        except CaseNotRecordable:
            # Marked duplicate or given an unsupported issue type after it was recorded
            differences = [{"field": "issue_type", "on_chain": on_chain["issue_type"],
                            "database": "duplicate" if case.status == "duplicate" else case.ai_intent}]
        else:
            differences = [
                {"field": f, "on_chain": on_chain[f], "database": current[f]}
                for f in current
                if on_chain[f] != current[f]
            ]

    tx_hash = entry.transaction_hash if entry and (on_chain or pending) else None
    explorer = (settings.BLOCKCHAIN_EXPLORER_URL or "").rstrip("/")
    return {
        "case_id": case_id,
        "state": ("changed" if differences else "verified") if on_chain else ("pending" if pending else "not_recorded"),
        "transaction_hash": tx_hash,
        "explorer_url": f"{explorer}/tx/{tx_hash}" if explorer and tx_hash else None,
        "on_chain": on_chain,
        "differences": differences,
    }


def _record_new_case(case_id: UUID) -> None:
    try:
        with SessionLocal() as db:
            case = db.get(Case, case_id)
            if case:
                state = verify_case(db, case, record_if_missing=True)["state"]
                logger.info(f"Blockchain recording of case {case_id}: {state}")
    except CaseNotRecordable as ex:
        logger.info(f"Case {case_id} not recorded on blockchain: {ex}")
    except BlockchainNotConfigured:
        logger.warning(f"Case {case_id} not recorded: blockchain is not configured")
    except Exception as ex:
        # The case itself is already saved; the Verify button can retry the recording
        logger.error(f"Blockchain recording failed for case {case_id}: {ex}", exc_info=True)


def record_in_background(case_id: UUID) -> None:
    """Queue a newly analysed case for recording. Never raises and never blocks the caller."""
    try:
        _recorder.submit(_record_new_case, case_id)
    except RuntimeError as ex:  # server is shutting down
        logger.error(f"Could not queue case {case_id} for the blockchain: {ex}")
