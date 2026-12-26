"""Tests for OCPP 2.0.1 connector reservations and their WS/auth/transaction enforcement."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

import backend.ocpp_reservation as reservation_module
from backend.control_core import ControlCoreState
from backend.main import app
from backend.ocpp_reservation import ReservationStore, get_reservation_store
from backend.ocpp_ws import process_ocpp_frame

BASE_TS = 1_800_000_000.0  # 2027-01-15T08:00:00Z


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _future_iso(hours: float = 1.0) -> str:
    return _iso(time.time() + hours * 3600.0)


def _payload(
    reservation_id: int = 1,
    token: str = "RFID-1",
    connector_id: int = 1,
    expiry: str | None = None,
    legacy: bool = False,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "reservationId": reservation_id,
        "connectorId": connector_id,
        "expiryDateTime": expiry if expiry is not None else _future_iso(),
    }
    if legacy:
        data["idTag"] = token
        data["expiryDate"] = data.pop("expiryDateTime")
    else:
        data["idToken"] = {"idToken": token, "type": "ISO14443"}
    return data


def _ws(core: ControlCoreState, evse_id: str, uid: str, action: str, payload: Any) -> list[Any]:
    raw = process_ocpp_frame(evse_id, json.dumps([2, uid, action, payload]), core)
    assert raw is not None
    reply: list[Any] = json.loads(raw)
    return reply


def test_reservation_validation_and_capacity(monkeypatch: pytest.MonkeyPatch) -> None:
    store = ReservationStore()
    expiry = _iso(BASE_TS + 3600.0)
    ok, record, reason = store.reserve("evse-1", _payload(1, "RFID-1", expiry=expiry), now_ts=BASE_TS)
    assert ok == "Accepted" and record is not None and reason == ""
    assert record["token"] == "RFID-1" and record["connectorId"] == 1
    assert record["expiryDateTime"] == expiry and record["expiresTs"] == BASE_TS + 3600.0

    # OCPP 1.6 aliases (idTag / expiryDate) and default connector are accepted.
    legacy = _payload(2, "TAG-1", connector_id=2, expiry=expiry, legacy=True)
    ok, legacy_record, _ = store.reserve("evse-1", legacy, now_ts=BASE_TS)
    assert ok == "Accepted" and legacy_record is not None and legacy_record["token"] == "TAG-1"
    default_conn = {"reservationId": 3, "idTag": "TAG-2", "expiryDate": expiry}
    ok, rec3, _ = store.reserve("evse-2", default_conn, now_ts=BASE_TS)
    assert ok == "Accepted" and rec3 is not None and rec3["connectorId"] == 1

    bad_payloads: list[Any] = [
        "not-an-object",
        {},
        _payload(0),
        _payload(-1),
        _payload(2_147_483_648),
        {**_payload(4), "reservationId": "4"},
        {**_payload(4), "reservationId": True},
        {**_payload(4), "connectorId": -1},
        {**_payload(4), "connectorId": 33},
        {**_payload(4), "connectorId": "1"},
        {"reservationId": 4, "connectorId": 3, "expiryDateTime": expiry},
        {"reservationId": 4, "connectorId": 3, "idToken": {"idToken": "X" * 65}, "expiryDateTime": expiry},
        {"reservationId": 4, "connectorId": 3, "idToken": {"idToken": "BAD\x01"}, "expiryDateTime": expiry},
        _payload(4, expiry="not-a-date"),
        _payload(4, expiry=_iso(BASE_TS - 1.0)),
        _payload(4, expiry=_iso(BASE_TS + 8 * 86400.0)),
    ]
    for bad in bad_payloads:
        status, rec, reason = store.reserve("evse-3", bad, now_ts=BASE_TS)
        assert status == "Rejected" and rec is None and reason, bad
    assert store.list_active("evse-3", now_ts=BASE_TS) == []

    # Replacing the same reservationId keeps one record; distinct ids on another EVSE hit the bound.
    ok, _, _ = store.reserve("evse-1", _payload(1, "RFID-9", expiry=expiry), now_ts=BASE_TS)
    assert ok == "Accepted"
    assert len(store.list_active("evse-1", now_ts=BASE_TS)) == 2
    assert next(r for r in store.list_active("evse-1", now_ts=BASE_TS) if r["reservationId"] == 1)["token"] == "RFID-9"
    monkeypatch.setattr(reservation_module, "MAX_RESERVATIONS", 4)
    ok, _, reason = store.reserve("evse-4", _payload(10, expiry=expiry), now_ts=BASE_TS)
    assert ok == "Accepted"
    ok, _, reason = store.reserve("evse-5", _payload(11, expiry=expiry), now_ts=BASE_TS)
    assert ok == "Rejected" and "limit" in reason
    # Replacing an existing hold is still allowed at capacity.
    assert store.reserve("evse-1", _payload(1, expiry=expiry), now_ts=BASE_TS)[0] == "Accepted"


def test_reservation_conflicts_connector_scope_expiry_and_occupancy() -> None:
    store = ReservationStore()
    exp1 = _iso(BASE_TS + 3600.0)
    exp2 = _iso(BASE_TS + 7200.0)
    assert store.reserve("evse-1", _payload(1, "A", 1, exp1), now_ts=BASE_TS)[0] == "Accepted"
    assert store.reserve("evse-1", _payload(2, "B", 1, exp1), now_ts=BASE_TS)[0] == "Occupied"
    assert store.reserve("evse-1", _payload(3, "B", 2, exp1), now_ts=BASE_TS)[0] == "Accepted"
    assert store.reserve("evse-1", _payload(4, "C", 0, exp1), now_ts=BASE_TS)[0] == "Occupied"
    assert store.reserve("evse-2", _payload(5, "C", 0, exp1), now_ts=BASE_TS, occupied=True)[0] == "Occupied"

    # Connector 0 covers every connector on the EVSE.
    assert store.reserve("evse-3", _payload(6, "C", 0, exp1), now_ts=BASE_TS)[0] == "Accepted"
    assert store.reserve("evse-3", _payload(7, "D", 2, exp1), now_ts=BASE_TS)[0] == "Occupied"
    active = store.active("evse-3", connector_id=2, now_ts=BASE_TS)
    assert active is not None and active["reservationId"] == 6
    assert store.match("evse-3", "C", connector_id=2, now_ts=BASE_TS)[0] is True
    allowed, hold = store.match("evse-3", "D", connector_id=2, now_ts=BASE_TS)
    assert allowed is False and hold is not None and hold["reservationId"] == 6

    # Same reservationId replaces the token and extends expiry.
    assert store.reserve("evse-1", _payload(1, "B", 1, exp2), now_ts=BASE_TS)[0] == "Accepted"
    assert store.match("evse-1", "A", connector_id=1, now_ts=BASE_TS + 10)[0] is False
    assert store.match("evse-1", "B", connector_id=1, now_ts=BASE_TS + 10)[0] is True
    assert store.active("evse-1", connector_id=1, now_ts=BASE_TS + 3601) is not None
    assert store.active("evse-1", connector_id=1, now_ts=BASE_TS + 7201) is None
    assert store.match("evse-1", "ANYONE", connector_id=1, now_ts=BASE_TS + 7201) == (True, None)

    # Expired holds are purged and no longer block a new token.
    exp_short = _iso(BASE_TS + 120.0)
    assert store.reserve("evse-4", _payload(8, "E", 1, exp_short), now_ts=BASE_TS)[0] == "Accepted"
    assert store.active("evse-4", connector_id=1, now_ts=BASE_TS + 100) is not None
    assert store.active("evse-4", connector_id=1, now_ts=BASE_TS + 121) is None
    assert store.reserve("evse-4", _payload(9, "F", 1, exp2), now_ts=BASE_TS + 121)[0] == "Accepted"
    assert store.match("evse-4", "E", connector_id=1, now_ts=BASE_TS + 122)[0] is False


def test_cancel_status_update_consume_and_summary() -> None:
    store = ReservationStore()
    exp = _iso(BASE_TS + 3600.0)
    assert store.reserve("evse-1", _payload(1, "A", 1, exp), now_ts=BASE_TS)[0] == "Accepted"
    assert store.reserve("evse-1", _payload(2, "B", 2, exp), now_ts=BASE_TS)[0] == "Accepted"
    summary = store.summary("evse-1", now_ts=BASE_TS)
    assert summary["active"] == 2 and summary["reservation"]["reservationId"] == 1

    assert store.cancel("evse-1", None, now_ts=BASE_TS) is None
    assert store.cancel("evse-1", 0, now_ts=BASE_TS) is None
    assert store.cancel("evse-1", 99, now_ts=BASE_TS) is None
    assert store.cancel("evse-2", 1, now_ts=BASE_TS) is None
    removed = store.cancel("evse-1", 1, now_ts=BASE_TS)
    assert removed is not None and removed["reservationId"] == 1
    assert store.summary("evse-1", now_ts=BASE_TS)["active"] == 1

    # Charger-originated status updates remove the hold on Expired/Removed.
    assert store.handle_status_update("evse-1", "bad", now_ts=BASE_TS) == ("Rejected", None)
    assert store.handle_status_update("evse-1", {"reservationId": 2, "reservationUpdateStatus": "Bad"}, now_ts=BASE_TS) == ("Rejected", None)
    assert store.handle_status_update("evse-1", {"reservationId": 0, "reservationUpdateStatus": "Expired"}, now_ts=BASE_TS) == ("Rejected", None)
    status, rec = store.handle_status_update("evse-1", {"reservationId": 2, "reservationUpdateStatus": "Expired"}, now_ts=BASE_TS)
    assert status == "Accepted" and rec is not None and rec["reservationId"] == 2
    assert store.handle_status_update("evse-1", {"reservationId": 2, "reservationUpdateStatus": "Expired"}, now_ts=BASE_TS)[0] == "Unknown"
    assert store.summary("evse-1", now_ts=BASE_TS) == {"active": 0, "reservation": None}

    assert store.reserve("evse-1", _payload(3, "C", 1, exp), now_ts=BASE_TS)[0] == "Accepted"
    consumed = store.consume("evse-1", "WRONG", connector_id=1, now_ts=BASE_TS)
    assert consumed is None and store.summary("evse-1", now_ts=BASE_TS)["active"] == 1
    consumed = store.consume("evse-1", "C", connector_id=1, now_ts=BASE_TS)
    assert consumed is not None and consumed["reservationId"] == 3
    assert store.summary("evse-1", now_ts=BASE_TS)["active"] == 0


def test_ws_reserve_cancel_status_update_and_device_model() -> None:
    core = ControlCoreState(db_path=":memory:")
    core.evses["evse-2"].connected_vehicle = True
    future = _future_iso()

    accepted = _ws(core, "evse-1", "rsv-1", "ReserveNow", _payload(5, "RFID-1", expiry=future))
    assert accepted == [3, "rsv-1", {"status": "Accepted"}]
    assert any("ReserveNow accepted (reservation 5, token RFID-1)." in a.message for a in core.alerts)
    assert any(entry["action"] == "ReserveNow" and entry["evse_id"] == "evse-1" for entry in core.ocpp_log)

    occupied = _ws(core, "evse-1", "rsv-2", "ReserveNow", _payload(6, "RFID-2", expiry=future))
    assert occupied[2] == {"status": "Occupied"}
    assert any("ReserveNow rejected (Occupied)." in a.message for a in core.alerts)
    in_use = _ws(core, "evse-2", "rsv-3", "ReserveNow", _payload(7, "RFID-1", expiry=future))
    assert in_use[2] == {"status": "Occupied"}
    rejected = _ws(core, "evse-3", "rsv-4", "ReserveNow", _payload(8, "RFID-1", expiry="bad-date"))
    assert rejected[2] == {"status": "Rejected"}

    prev_core = app.state.core
    app.state.core = core
    try:
        model = TestClient(app).get("/api/evse/evse-1/ocpp201").json()
    finally:
        app.state.core = prev_core
    reservations = model["reservations"]
    assert reservations["active"] == 1
    hold = reservations["reservation"]
    assert hold["reservationId"] == 5 and hold["token"] == "RFID-1" and hold["evse_id"] == "evse-1"
    assert hold["expiryDateTime"] == future

    cancelled = _ws(core, "evse-1", "rsv-5", "CancelReservation", {"reservationId": 5})
    assert cancelled[2] == {"status": "Accepted"}
    assert any("reservation cancelled (reservation 5)." in a.message for a in core.alerts)
    assert _ws(core, "evse-1", "rsv-6", "CancelReservation", {"reservationId": 5})[2] == {"status": "Rejected"}

    # OCPP 1.6 payload shape and charger-originated ReservationStatusUpdate.
    legacy = _ws(core, "evse-1", "rsv-7", "ReserveNow", _payload(9, "TAG-9", expiry=future, legacy=True))
    assert legacy[2] == {"status": "Accepted"}
    assert get_reservation_store(core).summary("evse-1")["active"] == 1
    update = _ws(core, "evse-1", "rsv-8", "ReservationStatusUpdate", {"reservationId": 9, "reservationUpdateStatus": "Removed"})
    assert update == [3, "rsv-8", {}]
    assert get_reservation_store(core).summary("evse-1")["active"] == 0
    bad_update = _ws(core, "evse-1", "rsv-9", "ReservationStatusUpdate", {"reservationId": 9, "reservationUpdateStatus": "Bogus"})
    assert bad_update[0] == 4 and bad_update[2] == "FormationViolation"


def test_ws_authorize_and_transaction_enforcement_with_reservation() -> None:
    core = ControlCoreState(db_path=":memory:")
    future = _future_iso()
    assert _ws(core, "evse-1", "authr-1", "ReserveNow", _payload(9, "RFID-1", expiry=future))[2] == {"status": "Accepted"}

    wrong = _ws(core, "evse-1", "authr-2", "Authorize", {"idToken": {"idToken": "RFID-2", "type": "ISO14443"}})
    assert wrong[2]["idTokenInfo"]["status"] == "NotAtThisTime"
    assert any("OCPP authorization rejected (NotAtThisTime) for RFID-2." in a.message for a in core.alerts)
    right = _ws(core, "evse-1", "authr-3", "Authorize", {"idToken": {"idToken": "RFID-1", "type": "ISO14443"}})
    assert right[2]["idTokenInfo"]["status"] == "Accepted"

    # Wrong / missing token cannot start a transaction on a reserved connector.
    blocked = _ws(core, "evse-1", "authr-4", "TransactionEvent", {"eventType": "Started", "idToken": {"idToken": "RFID-2", "type": "ISO14443"}})
    assert blocked[2]["idTokenInfo"]["status"] == "NotAtThisTime"
    assert core.evses["evse-1"].connected_vehicle is False
    anonymous = _ws(core, "evse-1", "authr-5", "TransactionEvent", {"eventType": "Started"})
    assert anonymous[2]["totalCost"] == 0.0 and "idTokenInfo" not in anonymous[2]
    assert core.evses["evse-1"].connected_vehicle is False
    assert any("transaction blocked: connector reserved for another token." in a.message for a in core.alerts)

    # Matching token starts and consumes the reservation; afterwards any valid token may charge.
    started = _ws(core, "evse-1", "authr-6", "TransactionEvent", {"eventType": "Started", "idToken": {"idToken": "RFID-1", "type": "ISO14443"}})
    assert started[2]["idTokenInfo"]["status"] == "Accepted"
    assert core.evses["evse-1"].connected_vehicle is True
    assert any("reservation consumed (token=RFID-1)." in a.message for a in core.alerts)
    assert get_reservation_store(core).summary("evse-1")["active"] == 0
    _ws(core, "evse-1", "authr-7", "TransactionEvent", {"eventType": "Ended"})
    other = _ws(core, "evse-1", "authr-8", "TransactionEvent", {"eventType": "Started", "idToken": {"idToken": "RFID-2", "type": "ISO14443"}})
    assert other[2]["idTokenInfo"]["status"] == "Accepted" and core.evses["evse-1"].connected_vehicle is True

    # A blocked token in the local authorization list cannot obtain a reservation.
    _ws(
        core,
        "evse-2",
        "authr-9",
        "SendLocalList",
        {
            "version": 1,
            "updateType": "Full",
            "localAuthorizationList": [
                {"idToken": {"idToken": "TAG-BLOCKED", "type": "ISO14443"}, "idTokenInfo": {"status": "Blocked"}},
                {"idToken": {"idToken": "TAG-OK", "type": "ISO14443"}, "idTokenInfo": {"status": "Accepted"}},
            ],
        },
    )
    blocked_hold = _ws(core, "evse-2", "authr-10", "ReserveNow", _payload(10, "TAG-BLOCKED", expiry=future))
    assert blocked_hold[2] == {"status": "Rejected"}
    unknown_hold = _ws(core, "evse-2", "authr-11", "ReserveNow", _payload(11, "TAG-UNKNOWN", expiry=future))
    assert unknown_hold[2] == {"status": "Rejected"}
    ok_hold = _ws(core, "evse-2", "authr-12", "ReserveNow", _payload(12, "TAG-OK", expiry=future))
    assert ok_hold[2] == {"status": "Accepted"}
    assert get_reservation_store(core).summary("evse-2")["active"] == 1


def test_expired_reservation_releases_connector_for_other_token() -> None:
    core = ControlCoreState(db_path=":memory:")
    now = time.time()
    short_expiry = datetime.fromtimestamp(now + 0.1, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    store = get_reservation_store(core)
    status, record, reason = store.reserve("evse-1", _payload(21, "RFID-1", expiry=short_expiry), now_ts=now)
    assert status == "Accepted" and record is not None and reason == ""
    blocked = _ws(core, "evse-1", "exp-1", "TransactionEvent", {"eventType": "Started", "idToken": {"idToken": "RFID-2", "type": "ISO14443"}})
    assert blocked[2]["idTokenInfo"]["status"] == "NotAtThisTime"
    time.sleep(0.2)
    allowed = _ws(core, "evse-1", "exp-2", "TransactionEvent", {"eventType": "Started", "idToken": {"idToken": "RFID-2", "type": "ISO14443"}})
    assert allowed[2]["idTokenInfo"]["status"] == "Accepted"
    assert core.evses["evse-1"].connected_vehicle is True
    assert store.summary("evse-1")["active"] == 0
