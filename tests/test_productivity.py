import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from lz import notes, versions
from lz.core import LzError
from lz.smartsearch import scan
from lz.windows import restored_geometry


class SmartSearch(unittest.TestCase):
    def test_searches_contents_and_filters_without_following_sensitive_paths(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "public.txt").write_text("Relatório de orçamento")
            (root / "excluded").mkdir()
            (root / "excluded/copy.txt").write_text("orçamento")
            (root / "secrets").mkdir()
            (root / "secrets/file.txt").write_text("orçamento")
            (root / "link.txt").symlink_to(root / "public.txt")
            results = scan("orcamento", roots=[root], content=True, extensions=["txt"],
                           exclusions=["excluded"], days=1)
            self.assertEqual([item["path"] for item in results["results"]], [str(root / "public.txt")])
            self.assertEqual(scan("public", roots=[root], minimum=1000)["results"], [])


class LocalState(unittest.TestCase):
    def test_version_history_deduplicates_diffs_and_recovers_to_new_path(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "document.txt"
            target.write_text("linha original\n")
            with patch.object(versions, "ROOT", root / "versions"):
                first = versions.save(target)
                self.assertEqual(versions.save(target), first)
                target.write_text("linha atualizada\n")
                second = versions.save(target)
                self.assertIn("+linha atualizada", versions.compare(target, first, second))
                self.assertEqual(len(versions.list_versions(target)), 2)
                recovered = root / "recovered.txt"
                versions.restore(target, first, recovered)
                self.assertEqual(recovered.read_text(), "linha original\n")
                with self.assertRaises(FileExistsError):
                    versions.restore(target, first, recovered)
                self.assertEqual(target.read_text(), "linha atualizada\n")

    def test_notes_pin_search_and_detect_concurrent_save(self):
        with TemporaryDirectory() as directory, patch.object(notes, "ROOT", Path(directory) / "notes"):
            first = notes.save(None, "# Anotação")
            pinned = notes.save(first["id"], "# Anotação\nParágrafo", True, first)
            self.assertEqual(notes.find("paragrafo"), [pinned])
            with self.assertRaisesRegex(LzError, "outra janela"):
                notes.save(first["id"], "versão concorrente", False, first)
            dest = Path(directory) / "note.md"
            notes.export(pinned, dest)
            self.assertEqual(dest.stat().st_mode & 0o777, 0o600)


class Session(unittest.TestCase):
    def test_geometry_adapts_to_disconnected_monitor_and_resolution(self):
        self.assertEqual(restored_geometry((2020, 100, 900, 400), (1920, 0, 1920, 1080),
                                          (0, 0, 1280, 720)), (67, 67, 600, 267))
        self.assertEqual(restored_geometry((10, 20, 900, 400), (0, 0, 1920, 1080),
                                          (0, 0, 1920, 1080)), (10, 20, 900, 400))
