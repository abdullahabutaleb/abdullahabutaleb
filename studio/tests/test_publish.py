"""Exercise the asset update flow with a local Git stub and no repository writes."""

import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


PUBLISH = Path(__file__).resolve().parents[1] / "publish.sh"
GIT_STUB = '''
import os
from pathlib import Path
import shutil
import sys

args = sys.argv[1:]
with open(os.environ["STUDIO_TEST_LOG"], "a", encoding="utf-8") as log:
    log.write(" ".join(args) + "\\n")
case = os.environ["STUDIO_TEST_CASE"]
if args[0] == "ls-remote":
    raise SystemExit({"empty": 2, "network": 128}.get(case, 0))
if args[:3] == ["worktree", "add", "--detach"]:
    Path(args[3]).mkdir()
elif args[:3] == ["worktree", "remove", "--force"]:
    shutil.rmtree(args[3])
elif args[0] == "-C" and args[2] == "diff":
    assert Path(args[1], "room.svg").read_text() == "<svg/>"
    raise SystemExit(0 if case == "same" else 1)
'''


class PublishFlowTests(unittest.TestCase):
    def test_asset_workflow_first_run_later_runs_and_failed_lookup(self):
        scenarios = {
            "empty": (0, True, False, True), "changed": (0, False, True, True),
            "same": (0, False, True, False), "network": (128, False, False, False),
        }
        for case, (exit_code, orphan, fetch, push) in scenarios.items():
            with self.subTest(case=case), TemporaryDirectory() as tmp:
                root = Path(tmp)
                stub = root / "git"
                log = root / "commands.log"
                asset = root / "room.svg"
                stub.write_text(f"#!{sys.executable}\n" + GIT_STUB, encoding="utf-8")
                stub.chmod(0o700)
                asset.write_text("<svg/>", encoding="utf-8")
                env = os.environ | {"PATH": f"{root}{os.pathsep}{os.environ['PATH']}",
                                    "STUDIO_TEST_LOG": str(log), "STUDIO_TEST_CASE": case}
                result = subprocess.run(["bash", PUBLISH, asset], env=env, cwd=root,
                                        capture_output=True, text=True, timeout=10)
                trace = log.read_text(encoding="utf-8")
                self.assertEqual(result.returncode, exit_code, result.stderr)
                self.assertEqual(" switch --orphan " in trace, orphan)
                self.assertEqual("fetch --no-tags --depth=1" in trace, fetch)
                self.assertEqual(" push origin HEAD:refs/heads/studio-assets" in trace, push)
                self.assertEqual("worktree remove --force" in trace, case != "network")
                self.assertNotIn(" push --force ", trace)
