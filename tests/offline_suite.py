"""CI smoke tests. No real S3 credentials or services are needed."""
import os
import unittest
from unittest.mock import patch


def main():
    os.environ["AERO_V2"] = "off"
    # Importing app.vehicles imports the object store. A sentinel also fails on
    # unexpected storage calls instead of returning a successful fake response.
    with patch("app.infra.cred", return_value="offline-fixture"), patch("boto3.client", return_value=object()):
        tests = unittest.defaultTestLoader.loadTestsFromNames([
            "tests.test_agent_edit", "tests.test_agent_tools", "tests.test_transient",
        ])
        result = unittest.TextTestRunner(verbosity=2).run(tests)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
