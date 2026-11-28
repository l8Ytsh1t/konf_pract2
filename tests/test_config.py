"""Тесты для модуля config: чтение и валидация YAML-конфигурации."""
import subprocess
import sys
import tempfile
import unittest
from importlib import import_module
from pathlib import Path

import yaml


PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR / "src"))
config_module = import_module("config")
PARAMETERS = config_module.PARAMETERS
load_config = config_module.load_config


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(dir=PROJECT_DIR / "tests")
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "config.yaml"
        self.config = {
            "package_name": "org.example:demo",
            "repository": "https://example.org/packages",
            "test_mode": False,
            "version": "1.0",
            "max_depth": 3,
            "filter_substring": "",
        }

    def write_config(self):
        self.path.write_text(yaml.safe_dump(self.config), encoding="utf-8")

    def run_cli(self, *args):
        return subprocess.run(
            [str(PROJECT_DIR / "run.sh"), str(self.path), *args],
            capture_output=True,
            text=True,
            cwd=PROJECT_DIR / "tests",
        )

    def test_cli_graph_and_load_order(self):
        self.config["repository"] = "../repository.yaml"
        self.config["package_name"] = "A"
        self.config["test_mode"] = True
        self.config["max_depth"] = 1
        self.config["filter_substring"] = "B"
        self.write_config()
        self.assertEqual(load_config(self.path), self.config)
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(
            result.stdout.splitlines(), ['n0: "A"', 'n1: "C"', "n0 -> n1"]
        )
        result = self.run_cli("--load-order")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["C", "A"])
        self.config["package_name"] = "G"
        self.config["filter_substring"] = ""
        self.write_config()
        result = self.run_cli("--load-order")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("цикл", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_invalid_parameter_values(self):
        invalid_values = {
            "package_name": ["", 12, "example", "group:artifact:version"],
            "repository": ["", "example.org", "https://host:bad"],
            "test_mode": ["false", 0],
            "version": ["", 1.0, "../1.0"],
            "max_depth": [-1, 1.5, True],
            "filter_substring": [3],
        }
        for name, values in invalid_values.items():
            original = self.config[name]
            for value in values:
                with self.subTest(parameter=name, value=value):
                    self.config[name] = value
                    self.write_config()
                    with self.assertRaisesRegex(ValueError, name):
                        load_config(self.path)
            self.config[name] = original
        self.config["test_mode"] = True
        self.config["package_name"] = "a"
        self.config["repository"] = str(PROJECT_DIR / "tests/repository.yaml")
        self.write_config()
        with self.assertRaisesRegex(ValueError, "package_name"):
            load_config(self.path)

    def test_missing_parameters(self):
        for name in PARAMETERS:
            with self.subTest(parameter=name):
                value = self.config.pop(name)
                self.write_config()
                with self.assertRaisesRegex(ValueError, name):
                    load_config(self.path)
                self.config[name] = value

    def test_test_repository_paths(self):
        repository = self.path.parent / "repository.txt"
        repository.write_text("", encoding="utf-8")
        self.config["test_mode"] = True
        self.config["package_name"] = "A"
        for filename in (repository.name, str(repository)):
            with self.subTest(filename=filename):
                self.config["repository"] = filename
                self.write_config()
                self.assertEqual(load_config(self.path), self.config)

    def test_unavailable_test_repository(self):
        self.config["test_mode"] = True
        self.config["package_name"] = "A"
        for filename in ("missing.txt", str(self.path.parent)):
            with self.subTest(filename=filename):
                self.config["repository"] = filename
                self.write_config()
                with self.assertRaisesRegex(ValueError, "repository"):
                    load_config(self.path)

    def test_invalid_configuration_file(self):
        with self.assertRaisesRegex(ValueError, "прочитать"):
            load_config(self.path)
        for content in ("key: [", "", "- item"):
            with self.subTest(content=content):
                self.path.write_text(content, encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_config(self.path)

    def test_cli_reports_errors_for_all_parameters(self):
        self.config = {name: None for name in PARAMETERS}
        self.write_config()
        result = self.run_cli()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertNotIn("Traceback", result.stderr)
        for name in PARAMETERS:
            self.assertIn(name + ":", result.stderr)


if __name__ == "__main__":
    unittest.main()
