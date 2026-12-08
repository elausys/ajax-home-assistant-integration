"""Async client for the Elausys AJAX gateways."""

from .exceptions import ConnectionFailed, GatewayError, ModbusException, ProtocolError, WriteDisabled
from .gateway import Gateway
from .modbus import DEFAULT_PORT, DEFAULT_UNIT, ModbusClient, ModbusTransport
from .models import (
    AreaMode,
    AreaStatus,
    Command,
    CommandType,
    GatewayCapabilities,
    Snapshot,
)
from .transport import Transport

__all__ = [
    "DEFAULT_PORT",
    "DEFAULT_UNIT",
    "AreaMode",
    "AreaStatus",
    "Command",
    "CommandType",
    "ConnectionFailed",
    "Gateway",
    "GatewayCapabilities",
    "GatewayError",
    "ModbusClient",
    "ModbusException",
    "ModbusTransport",
    "ProtocolError",
    "Snapshot",
    "Transport",
    "WriteDisabled",
]
