"""Offline checks for provider configuration and the production monitor."""
from contextlib import redirect_stdout
from email.message import Message
from io import StringIO
import json
from pathlib import Path
import unittest

import check


def template(name):
    return json.loads(Path(__file__).with_name(name).read_text(encoding="utf-8"))


class DeploymentTests(unittest.TestCase):
    def test_main(self):
        branch = template("proteccion-main.json")
        self.assertEqual(branch["target"], "branch")
        self.assertEqual(branch["enforcement"], "active")
        self.assertEqual(branch["bypass_actors"], [])
        self.assertEqual(branch["conditions"], {"ref_name": {"include": ["refs/heads/main"], "exclude": []}})
        rules = {item["type"]: item.get("parameters") for item in branch["rules"]}
        self.assertTrue({"deletion", "non_fast_forward", "pull_request"} <= rules.keys())
        required = rules["required_status_checks"]
        self.assertTrue(required["strict_required_status_checks_policy"])
        self.assertEqual({(x["context"], x["integration_id"]) for x in required["required_status_checks"]},
                         {("static", 15368), ("credentials", 15368)})

    def test_header_rules(self):
        settings = template("cloudflare-headers.json")
        self.assertEqual(settings["kind"], "zone")
        self.assertEqual(settings["phase"], "http_response_headers_transform")
        scope = f'(ssl and http.host in {{"{check.HOST}" "www.{check.HOST}"}})'
        mime, html = settings["rules"]
        self.assertEqual(mime["expression"], scope)
        self.assertEqual(html["expression"], scope + ' and (http.response.content_type.media_type eq "text/html")')
        self.assertEqual(set(mime["action_parameters"]["headers"]), {"X-Content-Type-Options"})
        response = Message()
        response["Strict-Transport-Security"] = "max-age=31556952"
        for rule in (mime, html):
            self.assertEqual(rule["action"], "rewrite")
            self.assertTrue(rule["enabled"])
            for name, cfg in rule["action_parameters"]["headers"].items():
                self.assertEqual(cfg["operation"], "set")
                self.assertNotIn(name, response)
                response[name] = cfg["value"]
        self.assertEqual(len(response), 6)
        self.assertEqual(check.directives(response["Content-Security-Policy"]),
                         dict(check.POLICY, **{"frame-ancestors": "'none'"}))
        with redirect_stdout(StringIO()):
            self.assertEqual(check.perimeter(response), [])
            for key in list(response.keys())[1:]:
                previous = response[key]
                del response[key]
                self.assertEqual(check.perimeter(response), ["CSP frame-ancestors" if key == "Content-Security-Policy" else key])
                response[key] = previous


if __name__ == "__main__":
    unittest.main()
