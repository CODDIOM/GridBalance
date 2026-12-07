"""Tests for Modbus TCP 3-phase meter bridge and WebSocket API key guard."""

from __future__ import annotations

import asyncio
import struct

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.main import app
from backend.routers.security import verify_ws_token
from edge_hw.modbus_meter import build_read_input_frame, parse_meter_floats, read_modbus_meter


def test_modbus_frame_builder_and_parser():
    req = build_read_input_frame(tx_id=7, unit_id=1, start_reg=0x0006, reg_count=8)
    assert len(req) == 12
    assert struct.unpack(">HHHB", req[:7]) == (7, 0, 6, 1)
    assert struct.unpack(">BHH", req[7:12]) == (0x04, 0x0006, 8)

    resp_pdu = struct.pack(">BBffff", 0x04, 16, 41.2, 46.8, 39.5, 398.4)
    l1, l2, l3, v_ll = parse_meter_floats(resp_pdu)
    assert (l1, l2, l3, v_ll) == (41.2, 46.8, 39.5, 398.4)


@pytest.mark.asyncio
async def test_read_modbus_meter_against_local_tcp_server():
    async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        header = await reader.readexactly(7)
        tx_id, proto, length, unit_id = struct.unpack(">HHHB", header)
        _ = await reader.readexactly(length - 1)
        assert proto == 0
        pdu = struct.pack(">BBffff", 0x04, 16, 44.5, 48.2, 43.1, 401.2)
        resp_mbap = struct.pack(">HHHB", tx_id, 0, len(pdu) + 1, unit_id)
        writer.write(resp_mbap + pdu)
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    server = await asyncio.start_server(handle_client, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    async with server:
        telem = await read_modbus_meter("127.0.0.1", port=port, unit_id=1)
        assert telem.base_load_a == 48.2
        assert telem.total_load_a == 48.2
        assert telem.voltage_v == 401.2


def test_websocket_token_guard(monkeypatch):
    monkeypatch.setenv("GRIDBALANCE_API_KEY", "secret-ws-key")
    assert verify_ws_token("secret-ws-key") is True
    assert verify_ws_token("wrong") is False
    assert verify_ws_token(None) is False

    client = TestClient(app)
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws?token=wrong"):
            pass
    with client.websocket_connect("/ws?token=secret-ws-key") as ws:
        msg = ws.receive_text()
        assert "managed_total_a" in msg
