import io
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from technical_content.openlist import (
    OpenListError, OpenListMediaFireProbe, resolve_configured_mediafire_file,
)


class Response(io.BytesIO):
    def __init__(self, payload, status=200, headers=None):
        super().__init__(payload)
        self.status = status
        self.headers = headers or {}


def json_response(data=None, *, code=200, message=""):
    return Response(json.dumps({"code": code, "data": data, "message": message}).encode())


def test_item(url="https://download.mediafire.com/path/check.zip"):
    return json_response({
        "name": "check.zip", "provider": "Mediafire", "is_dir": False, "raw_url": url,
    })


test_item.__test__ = False


class FakeOpener:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.requests = []

    def open(self, request, *, timeout):
        self.requests.append(request)
        reply = next(self.responses)
        if isinstance(reply, Exception):
            raise reply
        return reply


class MediaFireProbeTest(unittest.TestCase):
    def make_probe(self, *responses):
        opener = FakeOpener(*responses)
        return OpenListMediaFireProbe("http://127.0.0.1:5244", "local-token", opener=opener), opener

    def test_checks_uncached_listing_and_direct_download_without_forwarding_auth(self):
        probe, opener = self.make_probe(
            json_response({"content": []}), test_item(),
            Response(b"x", 206, {"Content-Type": "application/zip"}),
        )
        probe.validate("/mediafire/sample/check.zip")
        listing, lookup, download = opener.requests
        self.assertEqual(listing.full_url, "http://127.0.0.1:5244/api/fs/list")
        self.assertEqual(json.loads(listing.data), {
            "path": "/mediafire/sample", "page": 1, "per_page": 1, "refresh": True,
        })
        self.assertEqual(lookup.full_url, "http://127.0.0.1:5244/api/fs/get")
        self.assertEqual(listing.get_header("Authorization"), "local-token")
        self.assertEqual(download.get_header("Range"), "bytes=0-0")
        self.assertIsNone(download.get_header("Authorization"))
        self.assertIsNone(download.get_header("Cookie"))

    def test_classifies_openlist_auth_and_confirmed_mediafire_session_failure(self):
        for entry, expected in [
            (json_response(code=403), "openlist_access_rejected"),
            (json_response(code=500, message="Invalid session token"), "mediafire_session_rejected"),
            (URLError("failed"), "openlist_unavailable"),
            (json_response(code=500, message="unknown error"), "openlist_storage_error"),
        ]:
            with self.subTest(expected=expected):
                probe, _ = self.make_probe(entry)
                with self.assertRaisesRegex(OpenListError, expected):
                    probe.validate("/mediafire/sample/check.zip")

    def test_rejects_html_and_empty_downloads(self):
        for payload, mime in [(b"<html>", "text/html"), (b"", "application/zip")]:
            probe, _ = self.make_probe(json_response({}), test_item(), Response(payload, headers={"Content-Type": mime}))
            with self.assertRaisesRegex(OpenListError, "mediafire_link_did_not_deliver_file"):
                probe.validate("/mediafire/sample/check.zip")

    def test_rejects_openlist_proxy_url_and_redirect_outside_mediafire(self):
        probe, opener = self.make_probe(json_response({}), test_item("https://openlist.example/p/check.zip"))
        with self.assertRaisesRegex(OpenListError, "not_direct_mediafire_link"):
            probe.validate("/mediafire/sample/check.zip")
        self.assertEqual(len(opener.requests), 2)

        redirect = HTTPError(
            "https://download.mediafire.com/path/check.zip", 302, "redirect",
            {"Location": "https://mediafire.com.example/check.zip"}, None,
        )
        probe, opener = self.make_probe(json_response({}), test_item(), redirect)
        with self.assertRaisesRegex(OpenListError, "not_direct_mediafire_link"):
            probe.validate("/mediafire/sample/check.zip")
        self.assertEqual(len(opener.requests), 3)

    def test_rejects_insecure_openlist_and_path_traversal(self):
        with self.assertRaisesRegex(OpenListError, "invalid_openlist_origin"):
            OpenListMediaFireProbe("http://openlist.example", "local-token")
        probe, opener = self.make_probe()
        with self.assertRaisesRegex(OpenListError, "invalid_test_path"):
            probe.validate("/mediafire/../check.zip")
        self.assertEqual(opener.requests, [])

    def test_private_resolution_requires_flag_and_scoped_root(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(OpenListError, "delivery_disabled"):
                resolve_configured_mediafire_file("/mediafire/catalog/check.zip")
        with patch.dict(os.environ, {
            "OPENLIST_MEDIAFIRE_DELIVERY_ENABLED": "true",
            "OPENLIST_MEDIAFIRE_ROOT": "/mediafire/catalog",
            "OPENLIST_MEDIAFIRE_URL": "http://127.0.0.1:5244",
            "OPENLIST_MEDIAFIRE_TOKEN": "local-token",
        }, clear=True):
            with self.assertRaisesRegex(OpenListError, "path_outside_openlist_root"):
                resolve_configured_mediafire_file("/mediafire/catalog-other/check.zip")
            with patch.object(OpenListMediaFireProbe, "resolve", return_value="https://download.mediafire.com/test") as resolve:
                self.assertEqual(resolve_configured_mediafire_file("/mediafire/catalog/check.zip"), resolve.return_value)
                resolve.assert_called_once_with("/mediafire/catalog/check.zip")

    def test_cli_without_configuration(self):
        env = {key: value for key, value in os.environ.items() if not key.startswith("OPENLIST_MEDIAFIRE_")}
        run = subprocess.run(
            [sys.executable, "-m", "jobs.check_openlist_mediafire"], env=env,
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(run.returncode, 2)
        self.assertEqual(json.loads(run.stdout), {"ok": False, "reason": "not_configured"})


if __name__ == "__main__":
    unittest.main()
