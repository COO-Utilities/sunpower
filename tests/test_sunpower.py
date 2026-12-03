"""Unit tests for the SunpowerCryocooler class.

No hardware is required: serial ports and sockets are mocked.
"""
# pylint: disable=protected-access,redefined-outer-name,import-error,no-name-in-module
import socket
from unittest.mock import MagicMock, patch

import pytest
import serial

from sunpower import SunpowerCryocooler
from sunpower.sunpower_cryocooler import parse_single_value


# --------------------------------------------------------------------------
# Fixtures
# --------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def no_sleep():
    """Skip the reply delay in _send_and_read."""
    with patch("sunpower.sunpower_cryocooler.time.sleep"):
        yield


@pytest.fixture
def controller():
    """An unconnected controller that logs to stdout (no log file written)."""
    return SunpowerCryocooler(log=False)


@pytest.fixture
def serial_controller(controller):
    """A controller connected over a mocked serial port."""
    with patch("sunpower.sunpower_cryocooler.serial.Serial") as mock_serial_cls:
        mock_serial = mock_serial_cls.return_value
        mock_serial.is_open = True
        mock_serial.read.return_value = b""
        controller.connect("/dev/ttyUSB0", 9600, con_type="serial")
        controller.mock_serial_cls = mock_serial_cls
        yield controller


@pytest.fixture
def tcp_controller(controller):
    """A controller connected over a mocked TCP socket."""
    with patch("sunpower.sunpower_cryocooler.socket.create_connection") as mock_create:
        mock_sock = MagicMock()
        mock_create.return_value = mock_sock
        controller.connect("192.168.29.100", 10016, con_type="tcp")
        controller.mock_create = mock_create
        yield controller


# --------------------------------------------------------------------------
# parse_single_value
# --------------------------------------------------------------------------
@pytest.mark.parametrize("text", ["true", "TRUE", "yes", "On", "1"])
def test_parse_true_values(text):
    """Truthy strings parse to True."""
    assert parse_single_value(["CMD", text]) is True


@pytest.mark.parametrize("text", ["false", "No", "OFF", "0"])
def test_parse_false_values(text):
    """Falsy strings parse to False."""
    assert parse_single_value(["CMD", text]) is False


def test_parse_int():
    """Integer strings parse to int."""
    result = parse_single_value(["ERROR", "32"])
    assert result == 32
    assert isinstance(result, int)


def test_parse_float():
    """Float strings parse to float."""
    result = parse_single_value(["TC", "77.250"])
    assert result == pytest.approx(77.25)
    assert isinstance(result, float)


def test_parse_string_fallback():
    """Non-numeric strings are returned stripped."""
    assert parse_single_value(["VERSION", "v1.2.3 "]) == "v1.2.3"


def test_parse_no_reply():
    """A reply with no value line returns 'No reply'."""
    assert parse_single_value([]) == "No reply"
    assert parse_single_value(["TC"]) == "No reply"


def test_parse_requires_list():
    """A non-list reply raises TypeError."""
    with pytest.raises(TypeError):
        parse_single_value("TC\r\n77.0")


# --------------------------------------------------------------------------
# Construction
# --------------------------------------------------------------------------
def test_init_defaults(controller):
    """A new controller is disconnected with no transports."""
    assert controller.con_type is None
    assert controller.ser is None
    assert controller.sock is None
    assert controller.read_timeout == 1.0
    assert not controller.is_connected()


def test_init_custom_timeout():
    """The read timeout can be configured."""
    assert SunpowerCryocooler(log=False, read_timeout=3.5).read_timeout == 3.5


def test_get_status_is_base_class_status(controller):
    """get_status is not overridden and returns the base (code, message) tuple."""
    controller.report_error("boom", errno=7)
    assert controller.get_status() == (7, "boom")


# --------------------------------------------------------------------------
# Connection handling
# --------------------------------------------------------------------------
def test_connect_serial(serial_controller):
    """Serial connect opens the port with the expected settings."""
    serial_controller.mock_serial_cls.assert_called_once_with(
        port="/dev/ttyUSB0",
        baudrate=9600,
        timeout=1.0,
        parity=serial.PARITY_NONE,
        stopbits=serial.STOPBITS_ONE,
    )
    assert serial_controller.is_connected()
    assert serial_controller.con_type == "serial"


def test_connect_tcp(tcp_controller):
    """TCP connect opens a socket and sets the read timeout."""
    tcp_controller.mock_create.assert_called_once_with(
        ("192.168.29.100", 10016), timeout=2)
    tcp_controller.sock.settimeout.assert_called_once_with(1.0)
    assert tcp_controller.is_connected()
    assert tcp_controller.con_type == "tcp"


def test_connect_default_is_tcp(controller):
    """con_type defaults to tcp."""
    with patch("sunpower.sunpower_cryocooler.socket.create_connection"):
        controller.connect("localhost", 10016)
    assert controller.con_type == "tcp"
    assert controller.is_connected()


def test_connect_invalid_type(controller):
    """An unknown connection type leaves the device disconnected."""
    controller.connect("localhost", 10016, con_type="usb")
    assert not controller.is_connected()
    assert controller.con_type is None
    assert "serial" in controller.get_status()[1]


@pytest.mark.parametrize("host, port", [
    (None, 10016),          # host must be a string
    ("localhost", "10016"),  # port must be an int
])
def test_connect_invalid_params(controller, host, port):
    """Invalid connection parameters do not attempt a connection."""
    with patch("sunpower.sunpower_cryocooler.socket.create_connection") as mock_create:
        controller.connect(host, port)
    mock_create.assert_not_called()
    assert not controller.is_connected()


def test_connect_tcp_failure_raises(controller):
    """A socket error during connect is raised as IOError."""
    with patch("sunpower.sunpower_cryocooler.socket.create_connection",
               side_effect=ConnectionRefusedError("refused")):
        with pytest.raises(IOError, match="Failed to establish connection"):
            controller.connect("localhost", 10016)
    assert not controller.is_connected()


def test_connect_serial_failure_raises(controller):
    """A serial error during connect is raised as IOError."""
    with patch("sunpower.sunpower_cryocooler.serial.Serial",
               side_effect=serial.SerialException("no port")):
        with pytest.raises(IOError, match="no port"):
            controller.connect("/dev/missing", 9600, con_type="serial")
    assert not controller.is_connected()


def test_disconnect_serial(serial_controller):
    """Disconnect closes the serial port."""
    serial_controller.disconnect()
    serial_controller.ser.close.assert_called_once()
    assert not serial_controller.is_connected()


def test_disconnect_tcp(tcp_controller):
    """Disconnect closes the socket."""
    tcp_controller.disconnect()
    tcp_controller.sock.close.assert_called_once()
    assert not tcp_controller.is_connected()


def test_disconnect_when_not_connected(controller):
    """Disconnecting an unconnected device only warns."""
    controller.disconnect()
    assert "Already disconnected" in controller.get_status()[1]


def test_disconnect_failure_raises(tcp_controller):
    """An error while closing is raised as IOError."""
    tcp_controller.sock.close.side_effect = OSError("bad fd")
    with pytest.raises(IOError, match="Failed to close connection"):
        tcp_controller.disconnect()


# --------------------------------------------------------------------------
# Low-level I/O
# --------------------------------------------------------------------------
def test_send_command_serial(serial_controller):
    """Commands are terminated with CR and written to the serial port."""
    assert serial_controller._send_command("TEST") is True
    serial_controller.ser.write.assert_called_once_with(b"TEST\r")


def test_send_command_tcp(tcp_controller):
    """Commands are terminated with CR and sent over the socket."""
    assert tcp_controller._send_command("TEST") is True
    tcp_controller.sock.sendall.assert_called_once_with(b"TEST\r")


def test_send_command_not_connected(controller):
    """Sending while disconnected returns False."""
    assert controller._send_command("TEST") is False


def test_send_command_failure_raises(tcp_controller):
    """A socket error while sending is raised as IOError."""
    tcp_controller.sock.sendall.side_effect = BrokenPipeError("pipe")
    with pytest.raises(IOError, match="Failed to send command"):
        tcp_controller._send_command("TEST")


def test_read_reply_serial_splits_lines(serial_controller):
    """Replies are split into stripped, non-empty lines."""
    serial_controller.ser.read.return_value = b"TTARGET\r\n 123.456 \r\n\r\n"
    assert serial_controller._read_reply() == ["TTARGET", "123.456"]
    serial_controller.ser.read.assert_called_once_with(1024)


def test_read_reply_tcp(tcp_controller):
    """TCP replies are read from the socket."""
    tcp_controller.sock.recv.return_value = b"TC\r\n77.000\r\n"
    assert tcp_controller._read_reply() == ["TC", "77.000"]
    tcp_controller.sock.recv.assert_called_once_with(1024)


def test_read_reply_tcp_timeout(tcp_controller):
    """A TCP timeout returns an empty list."""
    tcp_controller.sock.recv.side_effect = socket.timeout
    assert tcp_controller._read_reply() == []
    assert "timeout" in tcp_controller.get_status()[1]


def test_read_reply_no_data(serial_controller):
    """No data returns an empty list."""
    serial_controller.ser.read.return_value = b""
    assert serial_controller._read_reply() == []


def test_read_reply_invalid_bytes_replaced(serial_controller):
    """Undecodable bytes are replaced rather than raising."""
    serial_controller.ser.read.return_value = b"TC\r\n7\xff7\r\n"
    assert serial_controller._read_reply() == ["TC", "7�7"]


def test_read_reply_serial_exception(serial_controller):
    """A serial error while reading returns an empty list."""
    serial_controller.ser.read.side_effect = serial.SerialException("gone")
    assert serial_controller._read_reply() == []
    assert "Failed to read reply" in serial_controller.get_status()[1]


def test_read_reply_socket_error(tcp_controller):
    """A socket error while reading returns an empty list."""
    tcp_controller.sock.recv.side_effect = ConnectionResetError("reset")
    assert tcp_controller._read_reply() == []


def test_read_reply_not_connected(controller):
    """Reading while disconnected returns an empty list."""
    assert controller._read_reply() == []


def test_send_and_read_round_trip(tcp_controller):
    """_send_and_read sends the command and returns the parsed reply lines."""
    tcp_controller.sock.recv.return_value = b"VERSION\r\n4.12\r\n"
    assert tcp_controller._send_and_read("VERSION") == ["VERSION", "4.12"]
    tcp_controller.sock.sendall.assert_called_once_with(b"VERSION\r")


def test_send_and_read_not_connected(controller):
    """_send_and_read while disconnected returns an empty list."""
    assert controller._send_and_read("VERSION") == []
    assert "Not connected" in controller.get_status()[1]


# --------------------------------------------------------------------------
# Command mapping for user-facing methods
# --------------------------------------------------------------------------
@pytest.mark.parametrize("method, args, command", [
    ("get_cryo_status", (), "STATUS"),
    ("get_control_mode", (), "COOLER"),
    ("get_model", (), "MODE"),
    ("get_sensor", (), "SENSOR"),
    ("get_error", (), "ERROR"),
    ("get_version", (), "VERSION"),
    ("get_cold_head_temp", (), "TC"),
    ("get_reject_temp", (), "TEMP RJ"),
    ("get_target_temp", (), "TTARGET"),
    ("set_target_temp", (85.5,), "TTARGET=85.5"),
    ("get_commanded_power", (), "PWOUT"),
    ("set_commanded_power", (12.34,), "PWOUT=12.34"),
    ("turn_on_cooler", (), "COOLER=ON"),
    ("set_cooler_to_power_mode", (), "COOLER=POWER"),
    ("turn_off_cooler", (), "COOLER=OFF"),
    ("get_pid_p", (), "KP"),
    ("set_pid_p", (50.0,), "KP=50.0"),
    ("get_pid_i", (), "KI"),
    ("set_pid_i", (0.5,), "KI=0.5"),
    ("get_pid_d", (), "KD"),
    ("set_pid_d", (0,), "KD=0"),
])
def test_command_strings(controller, method, args, command):
    """Each user-facing method sends the expected controller command."""
    with patch.object(controller, "_send_and_read",
                      return_value=[command, "1.0"]) as mock_sr:
        getattr(controller, method)(*args)
    mock_sr.assert_called_once_with(command)


@pytest.mark.parametrize("method, reply, expected", [
    ("get_cold_head_temp", ["TC", "77.125"], 77.125),
    ("get_reject_temp", ["TEMP RJ", "295.50"], 295.5),
    ("get_target_temp", ["TTARGET", "80.00"], 80.0),
    ("get_commanded_power", ["PWOUT", "120.00"], 120.0),
    ("get_version", ["VERSION", "4.12a"], "4.12a"),
])
def test_getter_values(controller, method, reply, expected):
    """Getters parse the value line of the reply."""
    with patch.object(controller, "_send_and_read", return_value=reply):
        assert getattr(controller, method)() == expected


def test_get_cryo_status_returns_lines(controller):
    """get_cryo_status returns the raw reply lines."""
    lines = ["STATUS", "Measured Power = 72.50", "Commanded Power = 80.00"]
    with patch.object(controller, "_send_and_read", return_value=lines):
        assert controller.get_cryo_status() == lines


def test_getter_no_reply(controller):
    """Getters return 'No reply' when the device does not answer."""
    with patch.object(controller, "_send_and_read", return_value=[]):
        assert controller.get_cold_head_temp() == "No reply"


# --------------------------------------------------------------------------
# get_error
# --------------------------------------------------------------------------
@pytest.mark.parametrize("code, expected", [
    ("000000", 0),   # no error
    ("000001", 1),   # over current
    ("000010", 2),   # jumper error
    ("000100", 4),   # serial communication error
    ("001000", 8),   # non-volatile memory error
    ("010000", 16),  # watchdog error
    ("100000", 32),  # temperature sensor error
    ("101000", 40),  # manual example: temp sensor + non-volatile memory
    ("111111", 63),  # all errors
])
def test_get_error_binary_code(controller, code, expected):
    """The binary error code is converted to an int."""
    with patch.object(controller, "_send_and_read", return_value=["ERROR", code]):
        result = controller.get_error()
    assert result == expected
    assert isinstance(result, int) and not isinstance(result, bool)


def test_get_error_no_reply(controller):
    """No reply returns None and reports an error."""
    with patch.object(controller, "_send_and_read", return_value=[]):
        assert controller.get_error() is None
    assert "No error code" in controller.get_status()[1]


def test_get_error_unparseable(controller):
    """A non-binary reply returns None and reports an error."""
    with patch.object(controller, "_send_and_read", return_value=["ERROR", "12x"]):
        assert controller.get_error() is None
    assert "Failed to parse error code" in controller.get_status()[1]


def test_get_error_over_tcp(tcp_controller):
    """End to end: the manual's example reply decodes to 40."""
    tcp_controller.sock.recv.return_value = b"ERROR\r\n101000\r\n"
    assert tcp_controller.get_error() == 40
    tcp_controller.sock.sendall.assert_called_once_with(b"ERROR\r")


# --------------------------------------------------------------------------
# get_measured_power
# --------------------------------------------------------------------------
def test_get_measured_power(controller):
    """Measured power is parsed from the STATUS reply."""
    lines = ["STATUS", "Commanded Power = 80.00", "Measured Power = 72.50"]
    with patch.object(controller, "_send_and_read", return_value=lines) as mock_sr:
        assert controller.get_measured_power() == pytest.approx(72.5)
    mock_sr.assert_called_once_with("STATUS")


def test_get_measured_power_missing(controller):
    """Measured power is None when not present in STATUS."""
    with patch.object(controller, "_send_and_read",
                      return_value=["STATUS", "Commanded Power = 80.00"]):
        assert controller.get_measured_power() is None


def test_get_measured_power_no_reply(controller):
    """Measured power is None when STATUS returns nothing."""
    with patch.object(controller, "_send_and_read", return_value=[]):
        assert controller.get_measured_power() is None


def test_get_measured_power_none_reply(controller):
    """Measured power is None when STATUS returns None."""
    with patch.object(controller, "get_cryo_status", return_value=None):
        assert controller.get_measured_power() is None


def test_get_measured_power_unparseable(controller):
    """An unparseable value returns None and reports an error."""
    with patch.object(controller, "_send_and_read",
                      return_value=["STATUS", "Measured Power = bad"]):
        assert controller.get_measured_power() is None
    assert "Failed to parse value" in controller.get_status()[1]


# --------------------------------------------------------------------------
# get_current_commanded_power
# --------------------------------------------------------------------------
def test_get_current_commanded_power(controller):
    """Current commanded power is read from the fourth reply line."""
    with patch.object(controller, "_send_and_read",
                      return_value=["E", "0.00", "0.00", "95.25"]) as mock_sr:
        assert controller.get_current_commanded_power() == pytest.approx(95.25)
    mock_sr.assert_called_once_with("E")


@pytest.mark.parametrize("reply", [
    [],
    ["E"],
    ["E", "0.00", "0.00"],
])
def test_get_current_commanded_power_short_reply(controller, reply):
    """A reply with fewer than four lines returns None instead of raising."""
    with patch.object(controller, "_send_and_read", return_value=reply):
        assert controller.get_current_commanded_power() is None
    assert "Incomplete reply" in controller.get_status()[1]


def test_get_current_commanded_power_unparseable(controller):
    """A non-numeric value returns None and reports an error."""
    with patch.object(controller, "_send_and_read",
                      return_value=["E", "0.00", "0.00", "n/a"]):
        assert controller.get_current_commanded_power() is None
    assert "Failed to parse commanded power" in controller.get_status()[1]


# --------------------------------------------------------------------------
# get_atomic_value dispatch
# --------------------------------------------------------------------------
@pytest.mark.parametrize("item, method", [
    ("cold_head_temp", "get_cold_head_temp"),
    ("reject_temp", "get_reject_temp"),
    ("target_temp", "get_target_temp"),
    ("measured_power", "get_measured_power"),
    ("commanded_power", "get_commanded_power"),
    ("current_commanded_power", "get_current_commanded_power"),
])
def test_get_atomic_value_dispatch(controller, item, method):
    """get_atomic_value dispatches to the matching getter."""
    with patch.object(controller, method, return_value=42.0) as mock_getter:
        assert controller.get_atomic_value(item) == 42.0
    mock_getter.assert_called_once_with()


def test_get_atomic_value_unknown(controller):
    """An unknown item returns None and reports an error."""
    assert controller.get_atomic_value("bogus") is None
    assert "Unknown item: bogus" in controller.get_status()[1]
