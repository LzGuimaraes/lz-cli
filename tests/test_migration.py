import tempfile
import unittest
from pathlib import Path

from lz.migration import Journal, new_shortcut


class Migration(unittest.TestCase):
    def test_move_and_text_update_can_be_reverted(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            old, new = root / "original", root / "lz"
            old.write_text("configuração do usuário")
            old.chmod(0o600)
            journal = Journal()
            self.assertTrue(journal.move(old, new))
            journal.text(new, "texto migrado")
            self.assertFalse(old.exists())
            self.assertEqual(new.stat().st_mode & 0o777, 0o600)
            journal.rollback()
            self.assertEqual(old.read_text(), "configuração do usuário")
            self.assertFalse(new.exists())

    def test_only_managed_prefix_is_renamed(self):
        prefix = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/"
        self.assertEqual(new_shortcut(prefix + "basalto-terminal/"), prefix + "lz-terminal/")
        self.assertEqual(new_shortcut(prefix + "custom0/"), prefix + "custom0/")
