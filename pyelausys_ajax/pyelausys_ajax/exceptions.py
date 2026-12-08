"""Errors raised by the client."""


class GatewayError(Exception):
    """Base class of every error of this library."""


class ConnectionFailed(GatewayError):
    """The gateway cannot be reached: down, wrong address, refused by `mbAllowIp`, or its single
    Modbus-TCP socket is held by another client."""


class ProtocolError(GatewayError):
    """The gateway answered something that is not a valid Modbus-TCP reply."""


class ModbusException(GatewayError):
    """The gateway answered with a Modbus exception."""

    def __init__(self, function: int, code: int) -> None:
        super().__init__(f"Modbus exception {code} for function 0x{function:02X}")
        self.function = function
        self.code = code


class WriteDisabled(GatewayError):
    """Commands are refused because coil writes are off in the gateway settings."""
