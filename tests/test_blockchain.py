"""Verify-on-blockchain logic with a fake in-memory contract: no network, no real database."""
import threading
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401  (registers every table)
from app.models.agents import AgentTask
from app.models.audit import BlockchainLedger
from app.models.cases import Case
from app.models.users import User
from app.services import blockchain


@compiles(JSONB, "sqlite")
def _jsonb_on_sqlite(element, compiler, **kw):
    return "JSON"


class FakeContract:
    def __init__(self):
        self.records = {}
        self.functions = SimpleNamespace(
            caseExists=lambda cid: SimpleNamespace(call=lambda: cid in self.records),
            getCase=lambda cid: SimpleNamespace(call=lambda: self.records[cid]),
        )


@pytest.fixture
def env(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 't.db'}", connect_args={"check_same_thread": False})
    for model in (User, Case, AgentTask, BlockchainLedger):
        model.__table__.create(engine)
    contract = FakeContract()
    sends = []
    state = SimpleNamespace(mined=True, pending=False)

    def fake_send(db, case, record):
        sends.append(record)
        db.add(BlockchainLedger(case_id=case.id, transaction_hash=f"0x{len(sends)}"))
        db.commit()
        if state.mined:
            contract.records[record["case_id"]] = (
                record["case_id"], blockchain.ISSUE_TYPES.index(record["issue_type"]), record["department"],
                record["severity_score"], record["ward"], record["labels"],
            )
        state.pending = not state.mined
        return state.mined

    monkeypatch.setattr(blockchain, "_client", lambda: (None, contract, None))
    monkeypatch.setattr(blockchain, "_send", fake_send)
    monkeypatch.setattr(blockchain, "_is_pending", lambda w3, tx: state.pending)
    Session = sessionmaker(bind=engine)
    return SimpleNamespace(Session=Session, db=Session(), sends=sends, state=state)


def make_case(env, intent="road_hazard_pothole", tags=None, **kw):
    values = dict(status="in_progress", ai_severity=7, assigned_department="Roads & Infrastructure")
    case = Case(id=uuid.uuid4(), citizen_id=uuid.uuid4(), title="t", description="private", ai_intent=intent,
                **{**values, **kw})
    env.db.add(case)
    if tags is not None:
        env.db.add(AgentTask(case_id=case.id, agent_type="vision_orchestrator", status="completed",
                             result_data={"tags": tags}))
    env.db.commit()
    return case


def test_records_once_then_detects_a_change(env):
    case = make_case(env, tags=["b", "a"])
    assert blockchain.verify_case(env.db, case)["state"] == "not_recorded"
    assert not env.sends

    result = blockchain.verify_case(env.db, case, record_if_missing=True)
    assert result["state"] == "verified"
    assert result["on_chain"]["severity_score"] == 70
    assert result["on_chain"]["labels"] == ["a", "b"]
    assert result["explorer_url"].endswith("/tx/0x1")

    case.ai_severity = 3
    env.db.commit()
    result = blockchain.verify_case(env.db, case, record_if_missing=True)
    assert result["state"] == "changed"
    assert result["differences"] == [{"field": "severity_score", "on_chain": 70, "database": 30}]
    assert len(env.sends) == 1


def test_values_fit_the_contract_limits(env):
    case = make_case(env, ward="वार्ड " * 30, tags=["x" * 50] + [f"tag{i}" for i in range(30)])
    record = blockchain.build_record(env.db, case)
    assert 0 < len(record["ward"].encode()) <= 64
    assert len(record["labels"]) == 20
    assert all(0 < len(label.encode()) <= 32 for label in record["labels"])
    assert "private" not in str(record)

    empty = blockchain.build_record(env.db, make_case(env, ward=None, assigned_department=None))
    assert (empty["ward"], empty["department"]) == ("Unassigned", "Unassigned")
    assert empty["labels"] == ["road_hazard_pothole"]


@pytest.mark.parametrize("kw", [{"status": "duplicate"}, {"intent": "no_civic_hazard_detected"}, {"intent": None}])
def test_unsupported_cases_are_never_sent(env, kw):
    with pytest.raises(blockchain.CaseNotRecordable):
        blockchain.verify_case(env.db, make_case(env, **kw), record_if_missing=True)
    assert not env.sends


def test_unconfirmed_transaction_is_not_sent_twice(env):
    env.state.mined = False
    case = make_case(env)
    for _ in range(2):
        assert blockchain.verify_case(env.db, case, record_if_missing=True)["state"] == "pending"
    assert len(env.sends) == 1


def test_parallel_clicks_send_one_transaction(env):
    case_id = make_case(env).id
    states = []

    def click():
        db = env.Session()
        states.append(blockchain.verify_case(db, db.get(Case, case_id), record_if_missing=True)["state"])
        db.close()

    threads = [threading.Thread(target=click) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert states == ["verified"] * 5
    assert len(env.sends) == 1


def test_new_case_is_recorded_automatically_after_analysis(env, monkeypatch):
    monkeypatch.setattr(blockchain, "SessionLocal", env.Session)
    good, duplicate = make_case(env), make_case(env, status="duplicate")
    for case_id in (duplicate.id, uuid.uuid4(), good.id):
        blockchain.record_in_background(case_id)
    blockchain._recorder.submit(lambda: None).result(timeout=10)
    assert [record["case_id"] for record in env.sends] == [str(good.id)]


def test_blockchain_failure_does_not_stop_later_cases(env, monkeypatch):
    monkeypatch.setattr(blockchain, "SessionLocal", env.Session)
    working_send, calls = blockchain._send, []

    def fail_first(db, case, record):
        calls.append(case.id)
        if len(calls) == 1:
            raise ConnectionError("network down")
        return working_send(db, case, record)

    monkeypatch.setattr(blockchain, "_send", fail_first)
    first, second = make_case(env), make_case(env)
    blockchain.record_in_background(first.id)
    blockchain.record_in_background(second.id)
    blockchain._recorder.submit(lambda: None).result(timeout=10)
    assert [record["case_id"] for record in env.sends] == [str(second.id)]
