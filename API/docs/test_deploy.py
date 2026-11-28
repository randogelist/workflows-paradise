"""Mock-only checks: never invoke services, DNS, network, Caddy, Lean, or Lake."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("docs_deploy", Path(__file__).with_name("deploy.py"))
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)


class DocsDeploymentTests(unittest.TestCase):
    def test_only_inspection_routes(self):
        config = deploy.config_bytes("a" * 40).decode()
        self.assertEqual(config.count("method GET HEAD"), 3)
        self.assertIn("path /docs /docs/", config)
        self.assertIn("path /openapi.json", config)
        self.assertIn("redir /docs 302", config)
        self.assertIn('respond "Not found" 404', config)
        self.assertNotIn("reverse_proxy", config)
        self.assertNotIn("/api/v1/", config)
        self.assertNotIn("194", config)
        self.assertIn("admin off", config)

    def test_unit_does_not_bind_existing_api_service(self):
        unit = deploy.unit_bytes("a" * 40).decode()
        self.assertIn("User=caddy", unit)
        self.assertIn("CAP_NET_BIND_SERVICE", unit)
        self.assertIn("TimeoutStopSec=5", unit)
        self.assertNotIn("spinal-native-api", unit)
        self.assertNotIn("/etc/caddy/Caddyfile", unit)
        self.assertNotIn("LoadCredential", unit)

    def test_schema_and_submission_policy(self):
        html = Path(__file__).with_name("index.html").read_bytes()
        schema = {"openapi": "3.1.0", "x-status": "PROPOSED_NOT_IMPLEMENTED",
                  "paths": {}}
        for path, method in deploy.EXPECTED:
            schema["paths"].setdefault(path, {})[method] = {}
        deploy.validate_documents(html, json.dumps(schema).encode())
        with self.assertRaises(deploy.Obstruction):
            deploy.validate_documents(html.replace(b"supportedSubmitMethods: []",
                                                    b"supportedSubmitMethods: ['post']"),
                                      json.dumps(schema).encode())
        schema["paths"]["/admin"] = {"post": {}}
        with self.assertRaises(deploy.Obstruction):
            deploy.validate_documents(html, json.dumps(schema).encode())

    def test_https_requires_exact_schema_and_redirect(self):
        html = Path(__file__).with_name("index.html").read_bytes()
        schema = {"openapi": "3.1.0", "x-status": "PROPOSED_NOT_IMPLEMENTED",
                  "paths": {}}
        for path, method in deploy.EXPECTED:
            schema["paths"].setdefault(path, {})[method] = {}
        raw = json.dumps(schema).encode()
        def get(path, timeout):
            return {"/docs": (200, {"Content-Type": "text/html"}, html),
                    "/openapi.json": (200, {"Content-Type": "application/json"}, raw),
                    "/": (302, {"Location": "/docs"}, b"")}[path]
        with patch.object(deploy, "https_get", side_effect=get):
            self.assertTrue(all(deploy.verify_https(html, raw, max_seconds=1).values()))
        with patch.object(deploy, "https_get", return_value=(200, {}, b"wrong")):
            with self.assertRaises(deploy.Obstruction):
                deploy.verify_https(html, raw, max_seconds=0.001)

    def test_rollback_never_touches_existing_services(self):
        calls = []
        def command(argv, **kwargs):
            calls.append(argv)
            return b""
        with patch.object(deploy, "command", side_effect=command), \
             patch.object(deploy, "service_state",
                          return_value={"active": "inactive", "enabled": "disabled"}):
            result = deploy.rollback()
        self.assertTrue(result["stopped"])
        self.assertTrue(result["disabled"])
        self.assertTrue(result["ports_80_443_closed"])
        mutations = [argv for argv in calls if argv[0].endswith("systemctl")]
        self.assertEqual(mutations, [
            ["/usr/bin/systemctl", "stop", deploy.UNIT],
            ["/usr/bin/systemctl", "disable", deploy.UNIT],
        ])


if __name__ == "__main__":
    unittest.main()
