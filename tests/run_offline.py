"""Run fully mocked coroutines without sockets, for network-isolated sandboxes.

Fails if any test attempts actual I/O or suspends. Normal CI uses unittest.
"""
import sys
import traceback

from test_plugin import PluginTests
from test_community import CommunityTests
import unittest


sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
failures = 0
count = 0
for name in sorted(dir(PluginTests)):
    if not name.startswith("test_"):
        continue
    case = PluginTests(name)
    coroutine = None
    try:
        case.setUp()
        coroutine = getattr(case, name)()
        try:
            coroutine.send(None)
        except StopIteration:
            count += 1
            print("PASS", name)
        else:
            raise RuntimeError("Test attempted real async I/O; use the standard unittest runner")
    except Exception:
        failures += 1
        traceback.print_exc()
    finally:
        if coroutine is not None:
            coroutine.close()
        case.tearDown()
print(f"Passed {count}; failed {failures}")
community = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(CommunityTests))
failures += len(community.failures) + len(community.errors)
sys.exit(1 if failures else 0)
