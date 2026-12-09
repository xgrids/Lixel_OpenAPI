#!/usr/bin/env python3
"""End-to-end test of the 18 C++ examples against a fake device (fake_device.py).

Needs a broker (start it with ../broker/run_with_broker.sh, which sets the LIXEL_TEST_* variables)
and a Python with paho-mqtt, protobuf, grpcio-tools (to generate the Python message module when it
is missing) and lz4; this script itself uses the standard library only, and starts fake_device.py
with the same interpreter.

    bash tests/broker/run_with_broker.sh <python> tests/e2e/run_examples.py \
        --examples-dir build/examples --python-dir ../python

What is checked: the exit status and the output of every example, and the requests that arrived at
the device, decoded by the Python side. A request field that the C++ side writes wrongly shows up
as a difference there.
"""
import argparse
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest

KEY = "e2e-key"
EXAMPLES = [
    "control_point", "device_config", "device_control", "device_info",
    "device_status", "get_ntrip_profile", "get_rtk_advance", "heartbeat", "lio_pcl", "lio_pose",
    "measure_point", "modeling", "modeling_status", "openapi_license", "project_list",
    "set_ntrip_profile", "set_rtk_advance", "system_error",
]
CONFIG = {}


def env_int(name):
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"{name} is not set: run this script through run_with_broker.sh")
    return int(value)


class DeviceCase(unittest.TestCase):
    """Starts one fake device per test class; `scenario` selects its behaviour.

    `license` None: the device behaves like one on the earlier key-based scheme (it accepts only
    the key KEY). Otherwise it is a device with that OpenAPI authorization state ("none",
    "active" or "expired"); `device_accepts_key` says whether it is also told the valid key KEY.
    `permanent` makes an active authorization a permanent one (-1 minutes).
    `example_key` says whether the examples are run with --key KEY.
    """
    scenario = "normal"
    license = None
    permanent = False
    device_accepts_key = True
    example_key = True

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="lixel-e2e.")
        cls.log_path = os.path.join(cls.dir, "device.log")
        cls.ready_path = os.path.join(cls.dir, "ready")
        env = dict(os.environ, PYTHONPATH=CONFIG["python_dir"])
        here = os.path.dirname(os.path.abspath(__file__))
        cls.device = subprocess.Popen(
            [sys.executable, os.path.join(here, "fake_device.py"),
             "--port", str(env_int("LIXEL_TEST_PLAIN_PORT")),
             *(["--key", KEY] if cls.device_accepts_key else []),
             *(["--license", cls.license] if cls.license else []),
             *(["--permanent"] if cls.permanent else []),
             "--log", cls.log_path,
             "--ready-file", cls.ready_path, "--scenario", cls.scenario],
            cwd=CONFIG["python_dir"], env=env, stderr=subprocess.PIPE)
        deadline = time.time() + 20
        while not os.path.exists(cls.ready_path):
            if cls.device.poll() is not None:
                raise RuntimeError("the fake device exited: " + cls.device.stderr.read().decode())
            if time.time() > deadline:
                cls.device.kill()
                raise RuntimeError("the fake device did not become ready")
            time.sleep(0.1)

    @classmethod
    def tearDownClass(cls):
        cls.device.send_signal(signal.SIGINT)
        try:
            cls.device.wait(timeout=10)
        except subprocess.TimeoutExpired:
            cls.device.kill()
        cls.device.stderr.close()

    # ---- helpers ----
    def base_args(self, tls=False, port_env=None):
        port = env_int(port_env or ("LIXEL_TEST_TLS_PORT" if tls else "LIXEL_TEST_PLAIN_PORT"))
        args = ["--host", "127.0.0.1", "--port", str(port), "--timeout", "5"]
        if self.example_key:
            args += ["--key", KEY]
        return args

    def run_example(self, name, *args, base=True, timeout=60, tls=False, port_env=None):
        command = [os.path.join(CONFIG["examples_dir"], name)]
        if base:
            command += self.base_args(tls, port_env)
        command += list(args)
        done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=timeout)
        return done.returncode, done.stdout.decode(), done.stderr.decode()

    def log_entries(self):
        if not os.path.exists(self.log_path):
            return []
        with open(self.log_path) as f:
            return [json.loads(line) for line in f if line.strip()]

    def requests(self, name):
        return [e["request"] for e in self.log_entries()
                if e.get("topic") == name and "request" in e]

    def last_request(self, name):
        found = self.requests(name)
        self.assertTrue(found, f"the device never received a {name} request; "
                               f"log: {self.log_entries()}")
        return found[-1]

    def assertOk(self, result, expected=0):
        rc, out, err = result
        self.assertEqual(rc, expected, f"stdout:\n{out}\nstderr:\n{err}")
        return out, err


class NormalDevice(DeviceCase):
    scenario = "normal"

    # ---- the plain request/response examples ----
    def test_device_info_prints_the_response_and_stamps_the_header(self):
        out, _ = self.assertOk(self.run_example("device_info"))
        self.assertIn("===== DeviceInfoResponse =====", out)
        self.assertIn("FAKE-0001", out)
        header = self.last_request("device_info")["header"]
        self.assertEqual(header["openapi_key"], KEY)
        self.assertNotEqual(int(header["seq"]), 0)

    def test_a_wrong_key_is_a_device_error_with_exit_status_3(self):
        rc, out, err = self.run_example("device_info", "--key", "wrong")
        self.assertEqual(rc, 3, err)
        self.assertIn("===== DeviceInfoResponse =====", out)
        self.assertIn("openapi auth error", err)
        self.assertIn("0x32040001", err)

    def test_no_key_at_all_is_refused_too(self):
        rc, _, err = self.run_example("device_info", "--key", "")
        self.assertEqual(rc, 3, err)

    def test_the_empty_request_examples(self):
        for name in ("get_ntrip_profile", "get_rtk_advance", "modeling_status"):
            with self.subTest(name):
                out, _ = self.assertOk(self.run_example(name))
                self.assertIn("Response =====", out)
                self.last_request(name)

    def test_device_control_default_and_explicit_action(self):
        self.assertOk(self.run_example("device_control"))
        self.assertEqual(self.last_request("device_control")["action"], "AC_USB_ETHER")
        self.assertOk(self.run_example("device_control", "--action", "AC_USB_MASS"))
        self.assertEqual(self.last_request("device_control")["action"], "AC_USB_MASS")

    def test_an_unknown_action_is_refused_before_anything_is_sent(self):
        before = len(self.requests("device_control"))
        rc, _, err = self.run_example("device_control", "--action", "AC_TYPO")
        self.assertEqual(rc, 2)
        self.assertIn("AC_TYPO", err)
        self.assertEqual(len(self.requests("device_control")), before)

    def test_control_point_default_values(self):
        self.assertOk(self.run_example("control_point"))
        req = self.last_request("control_point")
        self.assertEqual((req["action"], req["id"], req["type"], req["label"], req["height"]),
                         ("AC_ADD", 1, 0, "CP-1", 1800))

    def test_control_point_explicit_values(self):
        self.assertOk(self.run_example("control_point", "--action", "AC_REMOVE", "--id", "7",
                                       "--label", "Q-9", "--height", "2000"))
        req = self.last_request("control_point")
        self.assertEqual((req["action"], req["id"], req["label"], req["height"]),
                         ("AC_REMOVE", 7, "Q-9", 2000))

    def test_measure_point(self):
        self.assertOk(self.run_example("measure_point", "--id", "4", "--label", "M-4"))
        req = self.last_request("measure_point")
        self.assertEqual((req["action"], req["id"], req["label"]), ("AC_ADD", 4, "M-4"))

    def test_project_list(self):
        self.assertOk(self.run_example("project_list"))
        self.assertEqual(self.last_request("project_list")["action"], "AC_LIST_ALL_PROJECTS")

    def test_device_config_sends_the_time_and_the_zone(self):
        before = int(time.time())
        self.assertOk(self.run_example("device_config", "--tz", "Asia/Tokyo"))
        cfg = self.last_request("device_config")["time_config"]
        self.assertEqual(cfg["time_zone"], "Asia/Tokyo")
        self.assertTrue(before - 5 <= int(cfg["time_secs"]) <= int(time.time()) + 5, cfg)

    def test_device_config_sets_and_queries_the_power_on_auto_start(self):
        self.assertOk(self.run_example("device_config", "--auto-startup", "1"))
        req = self.last_request("device_config")
        self.assertEqual(req["system_config"], {"auto_startup": 1})
        self.assertNotIn("time_config", req)
        self.assertEqual(req["command_type"], "CT_CONFIG")

        out, _ = self.assertOk(self.run_example("device_config", "--auto-startup", "get"))
        req = self.last_request("device_config")
        self.assertEqual(req["command_type"], "CT_GET_SYSTEM_CONFIG")
        self.assertNotIn("system_config", req)
        self.assertNotIn("time_config", req)
        self.assertIn('"auto_startup": 1', out)

        # 0 is a value, not "absent": the request carries it and the query returns it
        self.assertOk(self.run_example("device_config", "--auto-startup", "0"))
        self.assertEqual(self.last_request("device_config")["system_config"], {"auto_startup": 0})
        out, _ = self.assertOk(self.run_example("device_config", "--auto-startup", "get"))
        self.assertIn('"auto_startup": 0', out)

    def test_device_config_refuses_a_bad_auto_start_value_without_sending(self):
        sent = len(self.requests("device_config"))
        rc, _, err = self.run_example("device_config", "--auto-startup", "2")
        self.assertEqual(rc, 2, err)
        self.assertIn("--auto-startup", err)
        self.assertEqual(len(self.requests("device_config")), sent)

    def test_set_ntrip_profile_keeps_quotes_and_backslashes_in_values(self):
        password = 'p"a\\ss \u00fc'
        self.assertOk(self.run_example(
            "set_ntrip_profile", "--server", "10.0.0.5", "--port2", "2101", "--mount", "MP/1",
            "--ntrip-user", "u'ser", "--ntrip-pass", password))
        req = self.last_request("set_ntrip_profile")
        self.assertEqual(req["action"], "AC_LOGIN")
        self.assertEqual((req["cors"], req["frame"]), ("CUSTOM", "CGCS2000"))
        self.assertEqual((req["server"], req["port"], req["mount_point"]),
                         ("10.0.0.5", 2101, "MP/1"))
        self.assertEqual((req["username"], req["password"]), ("u'ser", password))

    def test_set_rtk_advance_type_and_systems(self):
        self.assertOk(self.run_example("set_rtk_advance", "--rtk-type", "PPK", "--systems",
                                       "GPS", "BDS"))
        req = self.last_request("set_rtk_advance")
        self.assertEqual(req["rtk_type"], "PPK")
        self.assertEqual(req["satellite_system"], ["GPS", "BDS"])

    def test_set_rtk_advance_defaults(self):
        self.assertOk(self.run_example("set_rtk_advance"))
        req = self.last_request("set_rtk_advance")
        self.assertEqual((req["rtk_type"], req["satellite_system"]),
                         ("RTK", ["GPS", "BDS", "GLO", "GAL"]))

    # ---- the subscribe examples ----
    def test_device_status(self):
        out, _ = self.assertOk(self.run_example("device_status", "--seconds", "1"))
        self.assertIn("Subscribing to device status for 1s", out)
        self.assertIn("===== DeviceStatusReport =====", out)
        self.assertIn("FAKE-0001", out)

    def test_lio_pose(self):
        out, _ = self.assertOk(self.run_example("lio_pose", "--seconds", "1"))
        self.assertIn("===== LioPoseReport =====", out)

    def test_system_error(self):
        out, _ = self.assertOk(self.run_example("system_error", "--seconds", "1"))
        self.assertIn("===== SystemErrorReport =====", out)
        self.assertIn("fake error", out)

    def test_heartbeat_is_printed_as_the_text_that_was_sent(self):
        out, _ = self.assertOk(self.run_example("heartbeat", "--seconds", "1"))
        self.assertIn("===== heartbeat =====", out)
        self.assertIn('"DeviceSN": "FAKE-0001"', out)
        self.assertIn('"ProtocolVersion": "3.0.0"', out)
        # a device on the earlier key-based scheme has none of the authorization fields
        for field in ("Features", "OpenapiLicenseState", "OpenapiLicenseText"):
            self.assertNotIn(field, out)

    def test_lio_pcl_decodes_the_lz4_block_the_python_side_made(self):
        out, _ = self.assertOk(self.run_example("lio_pcl", "--seconds", "1"))
        self.assertIn("compression: CompressionLz4", out)
        self.assertIn("decoded point cloud: 100 points (scaler=1000)", out)
        self.assertIn("first point: x=0.000 y=0.000 z=1.000 rgbi=0x10203040", out)
        self.assertNotIn("[error]", out)

    # ---- scan ----
    def test_modeling_runs_the_whole_flow(self):
        out, _ = self.assertOk(self.run_example("modeling", "--watch", "0.5", "--start-timeout",
                                                "20", "--stop-timeout", "20"))
        for part in ("[state] standby", "[state] scanning", "===== ModelingResponse (start) =====",
                     "===== ModelingResponse (stop) =====", "===== ModelingReport ====="):
            self.assertIn(part, out)
        reqs = self.requests("modeling")
        self.assertEqual([r["action"] for r in reqs][-2:], ["AC_START", "AC_STOP"])
        start = reqs[-2]
        self.assertEqual((start["project_name"], start["record_mode"], start["scan_mode"],
                          start["mount_type"]),
                         ("demo_project", "RM_RECORD_CALC", "SM_PCL", "MT_HAND"))

    def test_modeling_uses_the_project_name_it_is_given(self):
        self.assertOk(self.run_example("modeling", "--project", "site-7", "--watch", "0.2",
                                       "--start-timeout", "20", "--stop-timeout", "20"))
        starts = [r for r in self.requests("modeling") if r["action"] == "AC_START"]
        self.assertEqual(starts[-1]["project_name"], "site-7")

    def test_ctrl_c_while_scanning_stops_the_scan_and_exits_with_130(self):
        command = [os.path.join(CONFIG["examples_dir"], "modeling")] + self.base_args() + [
            "--watch", "60", "--start-timeout", "20", "--stop-timeout", "20"]
        proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        seen = threading.Event()
        lines = []

        def read():
            for raw in proc.stdout:
                lines.append(raw.decode())
                if "[state] scanning" in lines[-1]:
                    seen.set()

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        try:
            self.assertTrue(seen.wait(30), "the device never reached scanning:\n" + "".join(lines))
            proc.send_signal(signal.SIGINT)
            proc.wait(timeout=30)
        finally:
            if proc.poll() is None:
                proc.kill()
        reader.join(5)
        err = proc.stderr.read().decode()
        proc.stdout.close()
        proc.stderr.close()
        self.assertEqual(proc.returncode, 130, "".join(lines) + err)
        self.assertIn("interrupted", "".join(lines))
        actions = [r["action"] for r in self.requests("modeling")]
        self.assertEqual(actions[-2:], ["AC_START", "AC_STOP"])
        states = [e["state"] for e in self.log_entries() if "state" in e]
        self.assertEqual(states[-1], 0x1204012C, "the device is back in standby")

    # ---- TLS ----
    def tls_account(self):
        return ["--tls", "--username", os.environ["LIXEL_TEST_USER"],
                "--password", os.environ["LIXEL_TEST_PASSWORD"]]

    def test_tls_with_the_certificate_trusted(self):
        out, _ = self.assertOk(self.run_example(
            "device_info", *self.tls_account(), "--ca-file", os.environ["LIXEL_TEST_CA_FILE"],
            tls=True))
        self.assertIn("FAKE-0001", out)

    def test_tls_refuses_an_untrusted_certificate_and_says_what_to_do(self):
        rc, _, err = self.run_example("device_info", *self.tls_account(), tls=True)
        self.assertEqual(rc, 1)
        self.assertIn("cannot connect", err)
        self.assertIn("--ca-file", err)
        self.assertIn("--insecure", err)

    def test_tls_insecure_accepts_it(self):
        self.assertOk(self.run_example("device_info", *self.tls_account(), "--insecure", tls=True))

    def test_tls_with_a_wrong_password_fails(self):
        rc, _, err = self.run_example(
            "device_info", "--tls", "--insecure", "--username", os.environ["LIXEL_TEST_USER"],
            "--password", "nope", tls=True)
        self.assertEqual(rc, 1)
        self.assertIn("cannot connect", err)

    # ---- TLS against a K2-like certificate (issued by a CA, names no address) ----
    def run_k2(self, *args):
        return self.run_example("device_info", *self.tls_account(), *args,
                                port_env="LIXEL_TEST_K2_PORT")

    def test_k2_the_ca_check_only_connects(self):
        out, _ = self.assertOk(self.run_k2(
            "--ca-file", os.environ["LIXEL_TEST_K2_CA_FILE"], "--no-verify-hostname"))
        self.assertIn("FAKE-0001", out)

    def test_k2_with_the_ca_but_the_name_check_fails_and_says_what_to_do(self):
        rc, _, err = self.run_k2("--ca-file", os.environ["LIXEL_TEST_K2_CA_FILE"])
        self.assertEqual(rc, 1, err)
        self.assertIn("cannot connect", err)
        self.assertIn("--no-verify-hostname", err)

    def test_k2_without_a_ca_file_says_what_to_do(self):
        rc, _, err = self.run_k2()
        self.assertEqual(rc, 1, err)
        for option in ("--ca-file", "--no-verify-hostname", "--insecure"):
            self.assertIn(option, err)

    def test_k2_another_ca_is_refused_with_the_ca_check_only(self):
        rc, _, err = self.run_k2(
            "--ca-file", os.environ["LIXEL_TEST_OTHER_CA_FILE"], "--no-verify-hostname")
        self.assertEqual(rc, 1, err)
        self.assertIn("cannot connect", err)

    def test_tls_options_that_would_be_ignored_are_refused(self):
        ca = os.environ["LIXEL_TEST_K2_CA_FILE"]
        cases = {
            "--insecure without --tls": (["--insecure"], "--insecure needs --tls"),
            "--ca-file without --tls": (["--ca-file", ca], "--ca-file needs --tls"),
            "--ca-file with --insecure": ([*self.tls_account(), "--ca-file", ca, "--insecure"],
                                          "--ca-file and --insecure exclude each other"),
            "--no-verify-hostname without --tls": (["--no-verify-hostname"],
                                                   "--no-verify-hostname needs --tls"),
            "--no-verify-hostname without --ca-file": (
                [*self.tls_account(), "--no-verify-hostname"],
                "--no-verify-hostname needs --ca-file"),
            "--no-verify-hostname with --insecure": (
                [*self.tls_account(), "--no-verify-hostname", "--insecure"],
                "--no-verify-hostname and --insecure exclude each other"),
        }
        before = len(self.requests("device_info"))
        for what, (args, message) in cases.items():
            with self.subTest(what):
                rc, _, err = self.run_example("device_info", *args,
                                              port_env="LIXEL_TEST_K2_PORT")
                self.assertEqual(rc, 2, err)
                self.assertIn(message, err)
        self.assertEqual(len(self.requests("device_info")), before, "nothing may be sent")

    def test_the_authorization_query_gets_no_answer_from_the_earlier_key_scheme(self):
        rc, out, err = self.run_example("openapi_license", "--timeout", "1")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("RequestTimeout", err)
        self.assertIn("lixel/application/response/openapi_license", err)
        self.assertEqual(self.last_request("openapi_license")["action"], "AC_GET_CONFIG")

    # ---- command line ----
    def test_every_example_has_help_and_the_connection_options(self):
        for name in EXAMPLES:
            with self.subTest(name):
                out, _ = self.assertOk(self.run_example(name, "--help", base=False))
                for option in ("--host", "--port", "--tls", "--username", "--password", "--key",
                               "--timeout", "--ca-file", "--no-verify-hostname", "--insecure"):
                    self.assertIn(option, out)

    def test_nothing_listening_is_a_clean_failure(self):
        rc, _, err = self.run_example("device_info", "--host", "127.0.0.1", "--port", "1",
                                      "--timeout", "2", base=False)
        self.assertEqual(rc, 1)
        self.assertIn("cannot connect to 127.0.0.1:1", err)

    def test_the_example_list_matches_the_python_scripts(self):
        usage = os.path.join(CONFIG["python_dir"], "example", "usage")
        python_names = sorted(f[:-3] for f in os.listdir(usage)
                              if f.endswith(".py") and not f.startswith("_"))
        self.assertEqual(python_names, sorted(EXAMPLES))
        for name in EXAMPLES:
            self.assertTrue(os.access(os.path.join(CONFIG["examples_dir"], name), os.X_OK), name)


class ActiveLicenseDevice(DeviceCase):
    """A device that holds an active OpenAPI authorization: no example is given a key, none is
    refused. The device knows no valid key, so a key that is given counts as no key."""
    scenario = "normal"
    license = "active"
    device_accepts_key = False
    example_key = False

    def test_no_example_sends_a_key_unless_it_is_asked_to(self):
        out, _ = self.assertOk(self.run_example("device_info"))
        self.assertIn("FAKE-0001", out)
        header = self.last_request("device_info")["header"]
        self.assertNotIn("openapi_key", header, "the examples must not invent a key")

    def test_a_key_that_is_given_anyway_does_no_harm(self):
        self.assertOk(self.run_example("device_info", "--key", "old-key"))
        self.assertEqual(self.last_request("device_info")["header"]["openapi_key"], "old-key")

    def test_the_heartbeat_reports_the_authorization(self):
        out, _ = self.assertOk(self.run_example("heartbeat", "--seconds", "1"))
        for part in ('"Features"', '"openapi_license"', '"OpenapiLicenseState": "active"',
                     '"OpenapiLicenseText": "Authorized"'):
            self.assertIn(part, out)

    def test_the_empty_request_examples_work_without_a_key(self):
        for name in ("get_ntrip_profile", "get_rtk_advance", "modeling_status"):
            with self.subTest(name):
                out, _ = self.assertOk(self.run_example(name))
                self.assertIn("Response =====", out)
                self.assertNotIn("openapi_key", self.last_request(name)["header"])

    def test_the_authorization_query_shows_the_remaining_minutes_without_a_key(self):
        out, _ = self.assertOk(self.run_example("openapi_license"))
        self.assertIn("===== OpenapiLicenseResponse =====", out)
        # int64 values are strings in the JSON text
        for part in ('"action": "AC_GET_CONFIG"', '"licensed": true', '"device_sn": "FAKE-0001"',
                     '"code": "TEST-CODE-0001"', '"granted_min": "600"', '"used_min": "125"',
                     '"remaining_min": "475"', '"state": "active"',
                     '"state_text": "Authorized"', '"desc": "success"'):
            self.assertIn(part, out)
        request = self.last_request("openapi_license")
        self.assertEqual(request["action"], "AC_GET_CONFIG")
        self.assertNotIn("openapi_key", request["header"])

    def test_the_authorization_query_ignores_a_wrong_key(self):
        out, _ = self.assertOk(self.run_example("openapi_license", "--key", "wrong"))
        self.assertIn('"remaining_min": "475"', out)
        self.assertEqual(self.last_request("openapi_license")["header"]["openapi_key"], "wrong")

    def test_the_interfaces_that_used_to_need_a_key_work_without_one(self):
        # device_config, set_ntrip_profile and set_rtk_advance are part of the 12 request
        # interfaces; none of them demands a key from a device with an active authorization.
        self.assertOk(self.run_example("device_config", "--tz", "Asia/Tokyo"))
        self.assertNotIn("openapi_key", self.last_request("device_config")["header"])
        self.assertOk(self.run_example("set_ntrip_profile", "--server", "10.0.0.5",
                                       "--port2", "2101", "--mount", "MP/1",
                                       "--ntrip-user", "u", "--ntrip-pass", "p"))
        self.assertNotIn("openapi_key", self.last_request("set_ntrip_profile")["header"])
        self.assertOk(self.run_example("set_rtk_advance"))
        self.assertNotIn("openapi_key", self.last_request("set_rtk_advance")["header"])

    def test_the_other_request_examples_work_without_a_key(self):
        self.assertOk(self.run_example("device_control"))
        self.assertOk(self.run_example("project_list"))
        self.assertOk(self.run_example("measure_point"))
        self.assertOk(self.run_example("control_point"))


class PermanentLicenseDevice(DeviceCase):
    """A device with a permanent authorization: granted and remaining minutes are -1."""
    scenario = "normal"
    license = "active"
    permanent = True
    device_accepts_key = False
    example_key = False

    def test_the_authorization_query_reports_minus_one_for_permanent(self):
        out, _ = self.assertOk(self.run_example("openapi_license"))
        for part in ('"granted_min": "-1"', '"used_min": "125"', '"remaining_min": "-1"',
                     '"state": "active"', '"state_text": "Authorized"'):
            self.assertIn(part, out)
        self.assertNotIn("openapi_key", self.last_request("openapi_license")["header"])


class ExpiredLicenseDevice(DeviceCase):
    """The recording minutes of the authorization are used up: a request without the valid key is
    refused with "openapi license exhausted", a request with it is served."""
    scenario = "normal"
    license = "expired"
    device_accepts_key = True
    example_key = False

    def test_no_key_is_refused_as_exhausted_with_exit_status_3(self):
        rc, out, err = self.run_example("device_info")
        self.assertEqual(rc, 3, err)
        self.assertIn("===== DeviceInfoResponse =====", out)
        self.assertIn("openapi license exhausted", err)
        self.assertIn("0x32040001", err)
        self.assertNotIn("openapi auth error", err)
        self.assertNotIn("FAKE-0001", out)

    def test_a_wrong_key_is_refused_the_same_way(self):
        rc, _, err = self.run_example("device_info", "--key", "wrong")
        self.assertEqual(rc, 3, err)
        self.assertIn("openapi license exhausted", err)

    def test_the_empty_request_examples_are_refused_too(self):
        for name in ("get_ntrip_profile", "get_rtk_advance", "modeling_status"):
            with self.subTest(name):
                rc, _, err = self.run_example(name)
                self.assertEqual(rc, 3, err)
                self.assertIn("openapi license exhausted", err)

    def test_the_valid_key_is_served(self):
        out, _ = self.assertOk(self.run_example("device_info", "--key", KEY))
        self.assertIn("FAKE-0001", out)
        self.assertEqual(self.last_request("device_info")["header"]["openapi_key"], KEY)

    def test_the_authorization_query_is_answered_without_a_key(self):
        out, _ = self.assertOk(self.run_example("openapi_license"))
        for part in ('"licensed": true', '"granted_min": "600"', '"used_min": "600"',
                     '"remaining_min": "0"', '"state": "expired"', '"state_text": "Expired"',
                     '"desc": "success"'):
            self.assertIn(part, out)
        self.assertNotIn("openapi_key", self.last_request("openapi_license")["header"])

    def test_the_authorization_query_ignores_a_wrong_key(self):
        out, _ = self.assertOk(self.run_example("openapi_license", "--key", "wrong"))
        self.assertIn('"state": "expired"', out)

    def test_the_heartbeat_reports_expired(self):
        out, _ = self.assertOk(self.run_example("heartbeat", "--seconds", "1"))
        for part in ('"Features"', '"openapi_license"', '"OpenapiLicenseState": "expired"',
                     '"OpenapiLicenseText": "Expired"'):
            self.assertIn(part, out)


class NoLicenseDevice(DeviceCase):
    """The firmware supports authorization but the device has none: a request without the valid
    key is refused with "openapi auth error", a request with it is served."""
    scenario = "normal"
    license = "none"
    device_accepts_key = True
    example_key = False

    def test_no_key_is_refused_as_an_auth_error_with_exit_status_3(self):
        rc, out, err = self.run_example("device_info")
        self.assertEqual(rc, 3, err)
        self.assertIn("===== DeviceInfoResponse =====", out)
        self.assertIn("openapi auth error", err)
        self.assertIn("0x32040001", err)
        self.assertNotIn("openapi license exhausted", err)

    def test_the_valid_key_is_served(self):
        out, _ = self.assertOk(self.run_example("device_info", "--key", KEY))
        self.assertIn("FAKE-0001", out)

    def test_the_authorization_query_is_answered_without_a_key(self):
        out, _ = self.assertOk(self.run_example("openapi_license"))
        for part in ('"licensed": false', '"device_sn": ""', '"code": ""', '"remaining_min": "0"',
                     '"state": "none"', '"state_text": "Not authorized"', '"desc": "success"'):
            self.assertIn(part, out)
        self.assertNotIn("openapi_key", self.last_request("openapi_license")["header"])

    def test_the_heartbeat_reports_not_authorized(self):
        out, _ = self.assertOk(self.run_example("heartbeat", "--seconds", "1"))
        for part in ('"Features"', '"openapi_license"', '"OpenapiLicenseState": "none"',
                     '"OpenapiLicenseText": "Not authorized"'):
            self.assertIn(part, out)


class BusyDevice(DeviceCase):
    scenario = "busy"

    def test_a_device_that_is_scanning_is_left_alone(self):
        rc, _, err = self.run_example("modeling")
        self.assertEqual(rc, 2, err)
        self.assertIn("not in standby", err)
        self.assertEqual(self.requests("modeling"), [])


class RejectingDevice(DeviceCase):
    scenario = "reject-start"

    def test_a_rejected_start_is_exit_status_3_and_nothing_is_stopped(self):
        rc, out, err = self.run_example("modeling")
        self.assertEqual(rc, 3, out + err)
        self.assertIn("rejected AC_START", err)
        self.assertEqual([r["action"] for r in self.requests("modeling")], ["AC_START"])


class DeafToStart(DeviceCase):
    scenario = "silent-start"

    def test_no_answer_to_start_is_exit_status_4_and_nothing_is_stopped(self):
        rc, _, err = self.run_example("modeling", "--timeout", "1")
        self.assertEqual(rc, 4, err)
        self.assertIn("no response to ac_start", err.lower())
        self.assertEqual([r["action"] for r in self.requests("modeling")], ["AC_START"])


class DeafToStop(DeviceCase):
    scenario = "silent-stop"

    def test_no_answer_to_stop_is_exit_status_4_with_a_warning(self):
        rc, _, err = self.run_example("modeling", "--timeout", "1", "--watch", "0.2",
                                      "--start-timeout", "20")
        self.assertEqual(rc, 4, err)
        self.assertIn("may still be scanning", err)
        self.assertEqual([r["action"] for r in self.requests("modeling")],
                         ["AC_START", "AC_STOP"])


def ensure_generated_python_messages(python_dir):
    """The fake device imports the Python protobuf module, which is generated and not checked in
    (see .gitignore). Generate it when it is missing or older than the proto, the same way the
    Python quick start does."""
    generated = os.path.join(python_dir, "src", "proto_gen", "openapi", "aiot_msgs_pb2.py")
    proto = os.path.join(python_dir, "..", "proto", "openapi", "aiot_msgs.proto")
    if os.path.exists(generated) and os.path.getmtime(generated) >= os.path.getmtime(proto):
        return
    script = os.path.join(python_dir, "src", "generate_proto.py")
    done = subprocess.run([sys.executable, script], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if done.returncode != 0 or not os.path.exists(generated):
        raise SystemExit(
            "cannot generate the Python protobuf module (needs grpcio-tools: pip install "
            "grpcio-tools):\n" + done.stdout.decode())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--examples-dir", required=True, help="directory with the built examples")
    parser.add_argument("--python-dir", required=True, help="the repository's python/ directory")
    args, rest = parser.parse_known_args()
    CONFIG["examples_dir"] = os.path.abspath(args.examples_dir)
    CONFIG["python_dir"] = os.path.abspath(args.python_dir)
    ensure_generated_python_messages(CONFIG["python_dir"])
    unittest.main(argv=[sys.argv[0]] + rest, verbosity=2)


if __name__ == "__main__":
    main()
