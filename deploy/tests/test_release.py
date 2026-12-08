import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from deploy.release import ReleaseError, activate, inventory, seal, verify


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.releases = self.root / "releases"
        self.releases.mkdir()

    def candidate(self, digit):
        identity = digit * 40
        release = self.releases / identity
        release.mkdir()
        (release / "frontend").mkdir()
        (release / "frontend/server.js").write_text("fixture", encoding="utf-8")
        (release / "backend").mkdir()
        (release / "backend/requirements.lock").write_text("fixture", encoding="utf-8")
        (release / "backend/admin/dist").mkdir(parents=True)
        (release / "backend/admin/dist/index.html").write_text("fixture", encoding="utf-8")
        seal(release, identity, {})
        (release / ".ready").touch()
        return release

    def test_rejects_tampered_payload(self):
        candidate = self.candidate("a")
        verify(candidate, installed=True)
        (candidate / "frontend/server.js").write_text("modified", encoding="utf-8")
        with self.assertRaises(ReleaseError):
            verify(candidate, installed=True)

    def test_rejects_link_pointing_outside_artifact(self):
        root = self.root / "payload"
        root.mkdir()
        (root / "escape").symlink_to("../outside")
        with self.assertRaises(ReleaseError):
            inventory(root)

    def test_health_check_failure_restores_previous_pointer(self):
        first, second = self.candidate("a"), self.candidate("b")
        restart = Mock()
        activate(self.root, first.name, restart, lambda: True)
        health = Mock(side_effect=[False, True])
        with self.assertRaises(ReleaseError):
            activate(self.root, second.name, restart, health)
        self.assertEqual((self.root / "current").resolve(), first)
        self.assertEqual(restart.call_count, 3)
