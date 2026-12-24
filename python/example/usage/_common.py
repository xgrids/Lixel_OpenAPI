"""
Common helpers for usage examples

- Add the project root to sys.path so that `example.core` can be imported (supports running from any directory)
- Provide unified command-line argument parsing (connection parameters)
- Provide a function to quickly build a client from ClientOptions
- Run a one-shot request or a subscription and map the outcome to the exit status

Exit status of the examples (the same as the C++ examples): 0 success; 1 could not connect
or no response; 2 bad option or value; 3 the device answered with an error code (the response
is printed anyway); 130 interrupted with Ctrl-C. modeling.py has more, listed in its header.
"""
import argparse
import json
import math
import os
import sys
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from example.core import ClientOptions, OpenApiClient, ProtoCodec  # noqa: E402
# after example.core, which may choose the protobuf implementation before protobuf is imported
from google.protobuf import json_format  # noqa: E402

EXIT_OK = 0
EXIT_FAILED = 1         # could not connect, no response, or the connection was lost
EXIT_BAD_OPTION = 2     # argparse uses 2 as well
EXIT_DEVICE_ERROR = 3
EXIT_INTERRUPTED = 130

# Error.code values that mean the request was accepted (EC_Success, EC_SuccessAndReboot)
OK_CODES = (0x12040001, 0x12040002)


def _port(text: str) -> int:
    value = int(text)
    if not 1 <= value <= 65535:
        raise argparse.ArgumentTypeError("must be 1..65535")
    return value


def positive_seconds(text: str) -> float:
    """argparse type: a finite number of seconds greater than 0"""
    value = float(text)
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError("must be a number greater than 0")
    return value


def non_negative_seconds(text: str) -> float:
    """argparse type: a finite number of seconds, 0 or more"""
    value = float(text)
    if not math.isfinite(value) or value < 0:
        raise argparse.ArgumentTypeError("must be a number, 0 or more")
    return value


def build_arg_parser(description: str) -> argparse.ArgumentParser:
    """Build a parser with standard connection arguments"""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--host", default="192.168.55.1", help="device address")
    parser.add_argument("--port", type=_port, default=1883, help="MQTT port")
    parser.add_argument("--tls", action="store_true", help="use MQTTS (TLS)")
    parser.add_argument("--username", default="", help="MQTT username")
    parser.add_argument("--password", default="", help="MQTT password")
    parser.add_argument("--key", default="",
                        help="OpenAPI Key (optional; not needed for a device with an active "
                             "OpenAPI authorization)")
    parser.add_argument("--timeout", type=positive_seconds, default=10.0,
                        help="connect and request timeout (seconds)")
    return parser


def options_from_args(args) -> ClientOptions:
    """Build ClientOptions from command-line arguments"""
    return ClientOptions(
        host=args.host,
        port=args.port,
        use_tls=args.tls,
        username=args.username,
        password=args.password,
        openapi_key=args.key,
        connect_timeout=args.timeout,
        request_timeout=args.timeout,
    )


def make_client(args) -> OpenApiClient:
    """Build a (not yet connected) client from command-line arguments"""
    return OpenApiClient(options_from_args(args))


def connect_or_report(args):
    """Connect, or print why not to stderr and return None.

    Returns the connected client; the caller disconnects it.
    """
    client = make_client(args)
    try:
        client.connect()
    except (OSError, RuntimeError, ValueError) as exc:  # TimeoutError is an OSError
        client.disconnect()
        print(f"error: cannot connect to {args.host}:{args.port}: {exc}", file=sys.stderr)
        return None
    return client


def device_error(rsp: dict):
    """(code, desc) when the response carries an Error.code that is not a success code, else None.

    A response without an error field counts as success.
    """
    error = rsp.get("error")
    if error is None:
        return None
    code = int(error.get("code", 0))
    if code in OK_CODES:
        return None
    return code, error.get("desc", "")


def check_request(req_message: str, payload) -> str:
    """Why the request cannot be encoded, or "" when it can.

    The codec ignores unknown fields and unknown enum names (an unknown name is sent as the
    default value), so a typo such as --action AC_TYPO would go to the device unnoticed. This
    parses the payload strictly instead.
    """
    cls = ProtoCodec().get_class(req_message)
    if cls is None:
        return f"unknown message type: {req_message}"
    try:
        json_format.ParseDict(payload, cls())
    except json_format.ParseError as exc:
        return str(exc)
    return ""


def run_request(args, req_topic: str, req_message: str, payload,
                rsp_topic: str, rsp_message: str, title: str = "") -> int:
    """The whole of a one-shot example: check the request, connect, send it, print the response.

    Returns the exit status: 0 the device accepted it; 1 could not connect or no response;
    2 the request cannot be encoded (for example an enum name that does not exist), nothing
    is sent; 3 the device answered with an error code (the response is printed anyway);
    130 interrupted with Ctrl-C.
    """
    problem = check_request(req_message, payload)
    if problem:
        print(f"error: cannot encode {req_message}: {problem}", file=sys.stderr)
        return EXIT_BAD_OPTION
    try:
        client = connect_or_report(args)
        if client is None:
            return EXIT_FAILED
        try:
            rsp = client.request(req_topic=req_topic, req_message=req_message, payload=payload,
                                 rsp_topic=rsp_topic, rsp_message=rsp_message)
        except TimeoutError as exc:
            print(f"error: RequestTimeout: {exc}", file=sys.stderr)
            return EXIT_FAILED
        except RuntimeError as exc:
            print(f"error: NotConnected: {exc}", file=sys.stderr)
            return EXIT_FAILED
        finally:
            client.disconnect()
    except KeyboardInterrupt:
        return EXIT_INTERRUPTED
    dump(title or rsp_message, rsp)
    error = device_error(rsp)
    if error is not None:
        code, desc = error
        print(f"error: the device answered with error code 0x{code:08X}: {desc}", file=sys.stderr)
        return EXIT_DEVICE_ERROR
    return EXIT_OK


def run_subscribe(args, topic: str, message: str, callback, banner: str) -> int:
    """The whole of a subscribe-and-print example: subscribe, print for args.seconds seconds.

    Returns the exit status: 0 done; 1 could not connect or subscribe, or the connection was lost
    before the time was up; 130 interrupted with Ctrl-C.
    """
    try:
        client = connect_or_report(args)
        if client is None:
            return EXIT_FAILED
        try:
            client.subscribe(topic, message, callback)
            print(banner)
            deadline = time.monotonic() + args.seconds
            while True:
                left = deadline - time.monotonic()
                if left <= 0:
                    break
                if not client.is_connected:
                    print(f"error: the connection to {args.host}:{args.port} was lost",
                          file=sys.stderr)
                    return EXIT_FAILED
                time.sleep(min(0.2, left))
        except RuntimeError as exc:
            print(f"error: cannot subscribe to {topic}: {exc}", file=sys.stderr)
            return EXIT_FAILED
        finally:
            client.disconnect()
    except KeyboardInterrupt:
        return EXIT_INTERRUPTED
    return EXIT_OK


def dump(title: str, data) -> None:
    """Pretty-print the result"""
    print(f"\n===== {title} =====")
    if isinstance(data, (dict, list)):
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(data)
