"""Check a test file without modifying the catalogue or logging credentials."""

import json
import os

from technical_content.openlist import OpenListError, OpenListMediaFireProbe


def main() -> int:
    base_url = os.environ.get("OPENLIST_MEDIAFIRE_URL", "")
    token = os.environ.get("OPENLIST_MEDIAFIRE_TOKEN", "")
    test_file = os.environ.get("OPENLIST_MEDIAFIRE_TEST_FILE", "")
    if not (base_url.strip() and token.strip() and test_file.strip()):
        print(json.dumps({"ok": False, "reason": "not_configured"}))
        return 2
    try:
        OpenListMediaFireProbe(base_url, token).validate(test_file)
    except OpenListError as exc:
        print(json.dumps({"ok": False, "reason": exc.reason}))
        return 1
    print(json.dumps({"ok": True, "reason": "direct_download_verified"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
