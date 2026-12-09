"""Exercise privilege boundaries without installing anything on the host."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


REPO = Path(__file__).resolve().parents[1]
MOCK = r'''
import json, os, pathlib, subprocess, sys
name = pathlib.Path(sys.argv[0]).name
args = sys.argv[1:]
with open(os.environ["TEST_LOG"], "a") as log:
    log.write(json.dumps({"name": name, "args": args,
                          "elevated": os.environ.get("MOCK_SUDO") == "1",
                          "gobin": os.environ.get("GOBIN"),
                          "path": os.environ["PATH"]}) + "\n")
if name == os.environ.get("FAIL_COMMAND"):
    sys.exit(17)
if name == "sudo":
    if args[0] not in {"apt-get", "snap", "install", "fc-cache"}:
        sys.exit("Unexpected privileged command: " + repr(args))
    sys.exit(subprocess.call(args, env={**os.environ, "MOCK_SUDO": "1"}))
if name == "curl":
    target = pathlib.Path(args[args.index("-o") + 1])
    target.write_text("#!/bin/sh\nexit 0\n")
if name == "unzip":
    target = pathlib.Path(args[args.index("-d") + 1])
    target.mkdir()
    (target / "font.ttf").touch()
if name == "git" and args[0] == "clone":
    target = pathlib.Path(args[-1])
    target.mkdir(parents=True)
    for binary in ("kubectx", "kubens"):
        (target / binary).touch()
if name == "python3" and args[:2] == ["-m", "venv"]:
    target = pathlib.Path(args[2]) / "bin"
    target.mkdir(parents=True, exist_ok=True)
    interpreter = target / "python"
    interpreter.write_text(pathlib.Path(__file__).read_text())
    interpreter.chmod(0o755)
if name == "python" and args[:3] == ["-m", "pip", "install"]:
    for tool in ("pylint", "pylint-config", "pyreverse", "symilar", "flake8",
                 "pyflakes", "pycodestyle", "ruff", "jedi-language-server",
                 "pylsp", "yamllint"):
        command = pathlib.Path(__file__).parent / tool
        command.write_text("#!/bin/sh\nexit 0\n")
        command.chmod(0o755)
'''


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="dotfiles-test-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.home = self.base / "home with spaces"
        self.bin = self.base / "bin"
        self.tmp = self.base / "tmp"
        for directory in (self.home, self.bin, self.tmp):
            directory.mkdir()
        self.log = self.base / "commands.jsonl"
        for name in ("sudo", "apt-get", "snap", "curl", "unzip", "install",
                     "fc-cache", "git", "go", "python3", "npm", "code", "chsh"):
            command = self.bin / name
            command.write_text("#!" + sys.executable + "\n" + MOCK)
            command.chmod(0o755)
        self.env = {
            "HOME": str(self.home),
            "PATH": str(self.bin) + ":/usr/bin:/bin",
            "TMPDIR": str(self.tmp),
            "TEST_LOG": str(self.log),
        }

    def run_script(self, name, answer="", fail=""):
        return subprocess.run(
            ["/bin/bash", str(REPO / name)], cwd=self.base,
            env={**self.env, "FAIL_COMMAND": fail}, input=answer,
            capture_output=True, text=True, timeout=30,
        )

    def commands(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_linux_privilege_boundaries(self):
        result = self.run_script("linux.setup.sh")
        self.assertEqual(result.returncode, 0, result.stderr)
        commands = self.commands()
        privileged = {"apt-get", "snap", "install", "fc-cache"}
        for command in commands:
            if command["name"] != "sudo":
                self.assertEqual(command["elevated"], command["name"] in privileged, command)
            if command["name"] == "go":
                self.assertEqual(command["gobin"], str(self.home / ".local/bin"))
            if command["name"] == "npm":
                self.assertIn(str(self.home / ".local"), command["args"])
        self.assertFalse(any("pipx" in c["args"] for c in commands))
        pip_installs = [c for c in commands if c["name"] == "python"]
        self.assertEqual(len(pip_installs), 1)
        self.assertEqual(pip_installs[0]["args"], ["-m", "pip", "install",
                         "pylint", "flake8", "ruff", "jedi-language-server",
                         "python-lsp-server", "yamllint"])
        for tool in ("pylint", "pylint-config", "pyreverse", "symilar", "flake8",
                     "pyflakes", "pycodestyle", "ruff", "jedi-language-server",
                     "pylsp", "yamllint"):
            link = self.home / ".local/bin" / tool
            self.assertTrue(link.is_symlink())
            self.assertTrue(os.access(link, os.X_OK))
        self.assertFalse((self.home / ".local/bin/python").exists())
        self.assertFalse((self.home / ".local/bin/pip").exists())
        self.assertTrue(any(c["name"] == "code" for c in commands))
        self.assertNotIn("/snap/bin", self.env["PATH"].split(":"))
        for command in commands:
            if command["name"] == "code":
                self.assertIn("/snap/bin", command["path"].split(":"))
        self.assertEqual(commands[-1]["name"], "chsh")
        self.assertEqual(len(commands[-1]["args"]), 2)
        self.assertEqual(list(self.tmp.iterdir()), [])

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_failures_stop_setup_and_clean_temporary_files(self):
        for command in ("apt-get", "curl", "python", "code"):
            with self.subTest(command=command):
                self.log.write_text("")
                result = self.run_script("linux.setup.sh", fail=command)
                self.assertEqual(result.returncode, 17, result.stderr)
                self.assertIn("Error:", result.stderr)
                commands = self.commands()
                self.assertEqual(commands[-1]["name"], command)
                self.assertFalse(any(c["name"] == "chsh" for c in commands))
                self.assertEqual(list(self.tmp.iterdir()), [])

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_bootstrap_propagates_setup_failure(self):
        result = self.run_script("bootstrap.sh", answer="yn", fail="apt-get")
        self.assertEqual(result.returncode, 17, result.stderr)
        self.assertFalse((self.home / ".bashrc").exists())
        self.assertFalse(any(c["name"] == "go" for c in self.commands()))

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_local_configs_do_not_require_a_reachable_git_remote(self):
        result = self.run_script("bootstrap.sh", answer="ny", fail="git")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.home / ".bashrc").read_bytes(),
                         (REPO / ".bashrc").read_bytes())
        self.assertFalse(self.log.exists(), "Copy-only bootstrap must not run Git")

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_archive_bootstrap_from_another_directory(self):
        archive = self.base / "archive"
        archive.mkdir()
        for name in ("bootstrap.sh", ".bashrc", ".zshrc"):
            shutil.copy2(REPO / name, archive)
        for name in (".config", "vscode"):
            shutil.copytree(REPO / name, archive / name)
        result = self.run_script(archive / "bootstrap.sh", answer="ny")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.home / ".config/Code/User/settings.json").read_bytes(),
                         (REPO / "vscode/settings.json").read_bytes())
        self.assertFalse(self.log.exists(), "Archive bootstrap must not run git pull")

    @unittest.skipUnless(os.geteuid() == 0, "Requires an existing root test environment")
    def test_root_is_rejected_before_external_commands(self):
        for script in ("bootstrap.sh", "linux.setup.sh", "mac.setup.sh",
                       "vscode/plugin.setup.sh"):
            with self.subTest(script=script):
                result = self.run_script(script)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("without sudo", result.stderr)
                self.assertFalse(self.log.exists())
                self.assertEqual(list(self.home.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
