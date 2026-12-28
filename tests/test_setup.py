"""Exercise privilege boundaries without installing anything on the host."""

import json
import os
import pty
import select
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest


REPO = Path(__file__).resolve().parents[1]
MOCK = r'''
import json, os, pathlib, shlex, subprocess, sys
name = pathlib.Path(sys.argv[0]).name
args = sys.argv[1:]
with open(os.environ["TEST_LOG"], "a") as log:
    log.write(json.dumps({"name": name, "args": args,
                          "elevated": os.environ.get("MOCK_SUDO") == "1",
                          "gobin": os.environ.get("GOBIN"),
                          "path": os.environ["PATH"]}) + "\n")
if name == os.environ.get("FAIL_COMMAND"):
    sys.exit(17)
if name == "brew" and args == ["install", "--cask", os.environ.get("FAIL_CASK")]:
    sys.exit(17)
if name == "make" and os.environ.get("FAIL_MAKE") == pathlib.Path(args[1]).name + ":" + args[2]:
    sys.exit(17)
if name == "sudo":
    if args == ["-v"]:
        sys.exit(0)
    if args[0] not in {"apt-get", "snap", "install", "fc-cache", "nvram"}:
        sys.exit("Unexpected privileged command: " + repr(args))
    sys.exit(subprocess.call(args, env={**os.environ, "MOCK_SUDO": "1"}))
if name == "curl":
    target = pathlib.Path(args[args.index("-o") + 1])
    status = 19 if target.name == os.environ.get("FAIL_INSTALLER") else 0
    target.write_text("#!/bin/sh\nexit " + str(status) + "\n")
    if target.name == "homebrew.sh" and os.environ.get("TEST_BREW_TEMPLATE") and not status:
        target.write_text('#!/bin/sh\nset -e\nmkdir -p "$TEST_BREW_PREFIX/bin"\n'
                          'cp "$TEST_BREW_TEMPLATE" "$TEST_BREW_PREFIX/bin/brew"\n'
                          'chmod +x "$TEST_BREW_PREFIX/bin/brew"\n')
if name == "brew" and args == ["--prefix"]:
    print(os.environ["TEST_BREW_PREFIX"])
if name == "brew" and args[:1] == ["shellenv"]:
    prefix = os.environ["TEST_BREW_PREFIX"]
    print("export HOMEBREW_PREFIX=" + shlex.quote(prefix))
    print("export PATH=" + shlex.quote(prefix + "/bin:" + prefix + "/sbin:" + os.environ["PATH"]))
if name == "uname" and args == ["-m"]:
    print(os.environ.get("TEST_ARCH", "x86_64"))
if name == "hdiutil" and args[0] == "attach":
    target = pathlib.Path(args[args.index("-mountpoint") + 1]) / "Alacritty.app/Contents/MacOS/alacritty"
    target.parent.mkdir(parents=True)
    target.write_text("#!/bin/sh\nexit 0\n")
    target.chmod(0o755)
if name == "ditto":
    import shutil
    shutil.copytree(args[0], args[1])
if name == "unzip":
    target = pathlib.Path(args[args.index("-d") + 1])
    target.mkdir()
    (target / "font.ttf").touch()
if name == "git" and args[0] == "clone":
    target = pathlib.Path(args[-1])
    target.mkdir(parents=True)
    for binary in ("kubectx", "kubens"):
        (target / binary).touch()
    if target.name in ("tmux-resurrect", "tmux-continuum"):
        (target / (target.name.removeprefix("tmux-") + ".tmux")).touch()
if name == "tmux" and args == ["has-session"]:
    sys.exit(0 if os.environ.get("TEST_TMUX_SESSION") == "1" else 1)
if name == "tmux" and args == ["attach-session"]:
    sys.exit(int(os.environ.get("TEST_TMUX_ATTACH_STATUS", "0")))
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
                     "fc-cache", "git", "go", "make", "python3", "npm", "code", "chsh", "uname", "tmux"):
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

    def test_tmux_wrapper_in_bash_and_zsh(self):
        for name in (".oh-my-bash/oh-my-bash.sh", ".oh-my-zsh/oh-my-zsh.sh"):
            path = self.home / name
            path.parent.mkdir(parents=True)
            path.touch()
        cases = (
            ("tmux", {}, [["has-session"], ["new-session"]], 0),
            ("tmux", {"TEST_TMUX_SESSION": "1"}, [["has-session"], ["attach-session"]], 0),
            ('tmux new-session -s "other session"', {}, [["new-session", "-s", "other session"]], 0),
            ("tmux ls", {}, [["ls"]], 0),
            ("tmux", {"TMUX": "/tmp/example,123,0"}, [[]], 0),
            ("tmux", {"TEST_TMUX_SESSION": "1", "TEST_TMUX_ATTACH_STATUS": "17"},
             [["has-session"], ["attach-session"]], 17),
        )
        for shell, config in (("/bin/bash", ".bashrc"), ("/usr/bin/zsh", ".zshrc")):
            if not Path(shell).exists():
                continue
            for invocation, extra_env, expected, status in cases:
                with self.subTest(shell=shell, invocation=invocation, env=extra_env):
                    self.log.write_text("")
                    result = subprocess.run(
                        [shell, "-fic", 'source "$TEST_CONFIG"; ' + invocation],
                        env={**self.env, "TEST_CONFIG": str(REPO / config), **extra_env},
                        cwd=self.base, capture_output=True, text=True, timeout=10,
                    )
                    self.assertEqual(result.returncode, status, result.stderr)
                    calls = [c["args"] for c in self.commands() if c["name"] == "tmux"]
                    self.assertEqual(calls, expected)

    def assert_source_installations(self, macos=False):
        commands = self.commands()
        builds = [c for c in commands if c["name"] == "make"]
        expected = [("mitr", "deps"), ("mitr", "vendor"),
                    ("mitr", "install"), ("ulmi", "install")]
        self.assertEqual([(Path(c["args"][1]).name, c["args"][2]) for c in builds],
                         expected * (len(builds) // len(expected)))
        self.assertGreaterEqual(len(builds), 4)
        for command in builds:
            self.assertFalse(command["elevated"])
            args = command["args"]
            checkout = Path(args[1])
            self.assertTrue(checkout.is_relative_to(self.tmp))
            self.assertFalse(checkout.exists(), "Temporary sources must be cleaned up")
            if checkout.name == "ulmi":
                self.assertEqual(command["gobin"], str(self.home / ".local/bin"))
            elif args[2] == "install":
                self.assertIn("PREFIX=" + str(self.home / ".local"), args)
                if macos:
                    self.assertIn("APPDIR=" + str(self.home / "Applications"), args)

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_source_build_failure_stops_installation_and_cleans_up(self):
        for script in ("linux.setup.sh", "mac.setup.sh"):
            if script == "mac.setup.sh":
                self.prepare_mac_commands()
            for step in ("mitr:deps", "mitr:vendor", "mitr:install", "ulmi:install"):
                with self.subTest(script=script, step=step):
                    self.log.write_text("")
                    self.env["FAIL_MAKE"] = step
                    result = self.run_script(script)
                    self.assertEqual(result.returncode, 17, result.stderr)
                    self.assertIn(step.split(":")[0] + " installation", result.stderr)
                    last = self.commands()[-1]
                    self.assertEqual(last["name"], "make")
                    self.assertEqual(Path(last["args"][1]).name + ":" + last["args"][2], step)
                    self.assertEqual(list(self.tmp.iterdir()), [])

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_menu_exit_and_invalid_input(self):
        for answer in ("", "\n", "4\n", "invalid\n4\n"):
            with self.subTest(answer=answer):
                result = self.run_script("bootstrap.sh", answer=answer)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn("\033", result.stdout)
                self.assertEqual(list(self.home.iterdir()), [])
                self.assertFalse(self.log.exists())
        result = self.run_script("bootstrap.sh", answer="invalid\n3\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Invalid choice", result.stdout)
        self.assertTrue((self.home / ".bashrc").exists())
        self.assertFalse(self.log.exists())

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_menu_combined_action(self):
        self.prepare_mac_commands()
        result = self.run_script("bootstrap.sh", answer="1\nn\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Component installation completed.", result.stdout)
        self.assertIn("Configuration updated.", result.stdout)
        self.assertTrue((self.home / ".bashrc").exists())
        self.assertTrue(any(c["name"] == "brew" for c in self.commands()))

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_menu_terminal_navigation(self):
        # Exercise the real TTY branch without invoking an installer on the host.
        for keys, copies in ((b"\x1b[A\n", False), (b"q", False),
                             (b"\x1b[B\x1b[B\n", True)):
            with self.subTest(keys=keys):
                master, slave = pty.openpty()
                process = subprocess.Popen(
                    ["/bin/bash", str(REPO / "bootstrap.sh")], cwd=self.base,
                    env={**self.env, "TERM": "xterm"},
                    stdin=slave, stdout=slave, stderr=slave,
                )
                output = b""
                try:
                    deadline = time.monotonic() + 10
                    while b"\r\x1b[2K> " not in output:
                        remaining = deadline - time.monotonic()
                        self.assertGreater(remaining, 0, output)
                        ready, _, _ = select.select([master], [], [], remaining)
                        self.assertTrue(ready, output)
                        output += os.read(master, 4096)
                    os.write(master, keys)
                    self.assertEqual(process.wait(timeout=10), 0, output)
                finally:
                    if process.poll() is None:
                        process.kill()
                    process.wait()
                    os.close(master)
                    os.close(slave)
                self.assertEqual((self.home / ".bashrc").exists(), copies)
                self.assertFalse(self.log.exists())

    def prepare_mac_commands(self):
        # Never invoke host package managers, system settings or process signals.
        for name in ("brew", "pip3", "luarocks", "ln", "defaults", "nvram", "killall",
                     "hdiutil", "ditto", "shasum"):
            command = self.bin / name
            command.write_text("#!" + sys.executable + "\n" + MOCK)
            command.chmod(0o755)
        self.env["TEST_BREW_PREFIX"] = str(self.base / "brew")
        self.env["OSTYPE"] = "darwin"

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_optional_idea_failure_continues_but_required_cask_failure_stops(self):
        self.prepare_mac_commands()
        for cask, expected_status in (("intellij-idea", 0), ("telegram-desktop", 17)):
            with self.subTest(cask=cask):
                self.env["FAIL_CASK"] = cask
                self.log.write_text("")
                result = self.run_script("mac.setup.sh", answer="n\n")
                self.assertEqual(result.returncode, expected_status, result.stderr)
                if cask == "intellij-idea":
                    self.assertIn("Warning: optional IntelliJ IDEA installation failed", result.stderr)
                    self.assertIn("macOS setup completed.", result.stdout)
                    self.assertTrue(any(c["name"] == "brew" and
                                        c["args"] == ["install", "--cask", "telegram-desktop"]
                                        for c in self.commands()))
                else:
                    self.assertNotIn("macOS setup completed.", result.stdout)
                    self.assertEqual(self.commands()[-1]["args"], ["install", "--cask", cask])
                self.assertEqual(list(self.tmp.iterdir()), [])

    def prepare_installed_mac(self):
        self.prepare_mac_commands()
        alacritty = self.home / "Applications/Alacritty.app/Contents/MacOS/alacritty"
        alacritty.parent.mkdir(parents=True)
        alacritty.write_text("#!/bin/sh\nexit 0\n")
        alacritty.chmod(0o755)
        (self.bin / "ln").unlink()  # Exercise real symlink behavior in temporary paths.
        prefix_bin = Path(self.env["TEST_BREW_PREFIX"]) / "bin"
        prefix_bin.mkdir(parents=True)
        (prefix_bin / "gsha256sum").touch()
        (prefix_bin / "sha256sum").symlink_to(prefix_bin / "gsha256sum")
        kubectx = self.home / ".local/share/kubectx"
        (kubectx / ".git").mkdir(parents=True)
        local_bin = self.home / ".local/bin"
        local_bin.mkdir(parents=True)
        for tool in ("kubectx", "kubens"):
            (kubectx / tool).write_text("#!/bin/sh\nexit 0\n")
            (local_bin / tool).symlink_to(kubectx / tool)
        for name in (".oh-my-zsh/oh-my-zsh.sh", ".oh-my-bash/oh-my-bash.sh",
                     ".oh-my-zsh/custom/plugins/zsh-autosuggestions/zsh-autosuggestions.zsh"):
            path = self.home / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# Already installed\n")
        return REPO / "mac.setup.sh", prefix_bin

    def script_with_paths(self, name, replacements):
        # Substitute system paths only in a test copy, without production test switches.
        directory = self.base / "scripts"
        directory.mkdir(exist_ok=True)
        for resource in ("vscode", ".macos"):
            path = directory / resource
            if not path.exists():
                path.symlink_to(REPO / resource)
        content = (REPO / name).read_text()
        for old, new in replacements.items():
            content = content.replace(old, str(new))
        script = directory / name
        script.write_text(content)
        return script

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
        self.assert_source_installations()
        for plugin in ("resurrect", "continuum"):
            self.assertTrue((self.home / f".tmux/plugins/tmux-{plugin}/{plugin}.tmux").exists())

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_failures_stop_setup_and_clean_temporary_files(self):
        for command in ("apt-get", "curl", "python", "code"):
            with self.subTest(command=command):
                self.log.write_text("")
                result = self.run_script("linux.setup.sh", fail=command)
                self.assertEqual(result.returncode, 17, result.stderr)
                self.assertIn("Error:", result.stderr)
                if command in ("python", "code"):
                    self.assertIn("System components completed.", result.stdout)
                    self.assertIn("user components", result.stderr)
                else:
                    self.assertNotIn("System components completed.", result.stdout)
                    self.assertIn("system components", result.stderr)
                commands = self.commands()
                self.assertEqual(commands[-1]["name"], command)
                self.assertFalse(any(c["name"] == "chsh" for c in commands))
                self.assertEqual(list(self.tmp.iterdir()), [])

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_bootstrap_propagates_setup_failure(self):
        result = self.run_script("bootstrap.sh", answer="2\n", fail="apt-get")
        self.assertEqual(result.returncode, 17, result.stderr)
        self.assertFalse((self.home / ".bashrc").exists())
        self.assertFalse(any(c["name"] == "go" for c in self.commands()))

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_local_configs_do_not_require_a_reachable_git_remote(self):
        result = self.run_script("bootstrap.sh", answer="3\n", fail="git")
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
        result = self.run_script(archive / "bootstrap.sh", answer="3\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.home / ".config/Code/User/settings.json").read_bytes(),
                         (REPO / "vscode/settings.json").read_bytes())
        self.assertFalse(self.log.exists(), "Archive bootstrap must not run git pull")

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_conflicts_are_listed_before_stopping_the_entire_update(self):
        existing = (".bashrc", ".tmux.conf", ".config/helix/config.toml",
                    ".config/mitr/mitr.yml", ".config/Code/User/settings.json")
        for name in existing:
            path = self.home / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("original " + name)
        result = self.run_script("bootstrap.sh", answer="1\n2\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        for name in existing:
            self.assertIn(str(self.home / name), result.stdout)
            self.assertEqual((self.home / name).read_text(), "original " + name)
        self.assertIn("1) Overwrite", result.stdout)
        self.assertIn("2) Stop update", result.stdout)
        self.assertIn("No changes were made", result.stdout)
        self.assertFalse((self.home / ".zshrc").exists())
        self.assertFalse(self.log.exists(), "Cancellation must precede component installation")

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_overwrite_replaces_only_managed_configuration(self):
        existing = self.home / ".bashrc"
        existing.write_text("original")
        unrelated = self.home / ".config/bat/local-notes"
        unrelated.parent.mkdir(parents=True)
        unrelated.write_text("keep this")
        result = self.run_script("bootstrap.sh", answer="3\n1\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(existing.read_bytes(), (REPO / ".bashrc").read_bytes())
        self.assertEqual(unrelated.read_text(), "keep this")
        for path in (REPO / ".config").rglob("*"):
            if path.is_file():
                relative = path.relative_to(REPO)
                target = self.home / (".tmux.conf" if relative == Path(".config/tmux/tmux.conf")
                                      else relative)
                self.assertEqual(target.read_bytes(), path.read_bytes())
        self.assertEqual((self.home / ".config/Code/User/settings.json").read_bytes(),
                         (REPO / "vscode/settings.json").read_bytes())

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_empty_input_eof_and_invalid_choice_do_not_authorize_overwrite(self):
        existing = self.home / ".bashrc"
        existing.write_text("original")
        for choice in ("", "\n", "invalid\n2\n"):
            with self.subTest(choice=choice):
                result = self.run_script("bootstrap.sh", answer="3\n" + choice)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(existing.read_text(), "original")
                self.assertFalse((self.home / ".zshrc").exists())
                self.assertIn("Update stopped", result.stdout)

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_overwrite_replaces_links_without_changing_their_targets(self):
        referent = self.base / "external-config"
        referent.write_text("keep external config")
        (self.home / ".bashrc").symlink_to(referent)
        missing = self.base / "missing-config"
        (self.home / ".zshrc").symlink_to(missing)
        result = self.run_script("bootstrap.sh", answer="3\n1\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        for name in (".bashrc", ".zshrc"):
            self.assertIn(str(self.home / name), result.stdout)
            self.assertFalse((self.home / name).is_symlink())
            self.assertEqual((self.home / name).read_bytes(), (REPO / name).read_bytes())
        self.assertEqual(referent.read_text(), "keep external config")
        self.assertFalse(missing.exists())

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_invalid_destination_stops_before_writing_any_configs(self):
        blocked = self.home / ".config"
        blocked.write_text("not a directory")
        result = self.run_script("bootstrap.sh", answer="1\n1\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not a directory", result.stderr)
        self.assertEqual(blocked.read_text(), "not a directory")
        self.assertFalse((self.home / ".bashrc").exists())
        self.assertFalse(self.log.exists())

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_macos_vscode_settings_participate_in_conflict_confirmation(self):
        self.env["OSTYPE"] = "darwin"
        settings = self.home / "Library/Application Support/Code/User/settings.json"
        settings.parent.mkdir(parents=True)
        settings.write_text("original")
        result = self.run_script("bootstrap.sh", answer="3\n2\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(str(settings), result.stdout)
        self.assertEqual(settings.read_text(), "original")
        self.assertFalse((self.home / ".bashrc").exists())
        result = self.run_script("bootstrap.sh", answer="3\n1\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(settings.read_bytes(), (REPO / "vscode/settings.json").read_bytes())
        self.assertFalse((self.home / ".config/Code").exists())

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_directory_at_file_destination_is_not_overwritten(self):
        directory = self.home / ".zshrc"
        directory.mkdir()
        (directory / "keep").write_text("original")
        result = self.run_script("bootstrap.sh", answer="1\n1\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("found a directory", result.stderr)
        self.assertEqual((directory / "keep").read_text(), "original")
        self.assertFalse((self.home / ".bashrc").exists())
        self.assertFalse(self.log.exists())

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_mac_setup_stops_at_failed_required_commands(self):
        self.prepare_mac_commands()
        for command, stage in (("brew", "Homebrew setup"),
                               ("luarocks", "package installation"),
                               ("code", "VS Code extensions"),
                               ("curl", "Alacritty installation")):
            with self.subTest(command=command):
                shutil.rmtree(self.home / "Applications", ignore_errors=True)
                self.log.write_text("")
                result = self.run_script("mac.setup.sh", fail=command)
                self.assertEqual(result.returncode, 17, result.stderr)
                self.assertIn(stage, result.stderr)
                self.assertEqual(self.commands()[-1]["name"], command)
                self.assertNotIn("macOS setup completed.", result.stdout)
                self.assertEqual(list(self.tmp.iterdir()), [])

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_alacritty_dmg_installation_and_repeat(self):
        self.prepare_mac_commands()
        for _ in range(2):
            result = self.run_script("mac.setup.sh", fail="luarocks")
            self.assertEqual(result.returncode, 17, result.stderr)
            self.assertIn("package installation", result.stderr)
            self.assertEqual(list(self.tmp.iterdir()), [])
        self.assertTrue(os.access(self.home / "Applications/Alacritty.app/Contents/MacOS/alacritty", os.X_OK))
        commands = self.commands()
        self.assertEqual(sum(c["name"] == "ditto" for c in commands), 1)
        self.assertEqual([c["args"][0] for c in commands if c["name"] == "hdiutil"],
                         ["attach", "detach"])
        self.assertFalse(any(c["name"] == "brew" and "alacritty" in c["args"] for c in commands))

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_alacritty_failures_clean_up(self):
        self.prepare_mac_commands()
        for command in ("curl", "shasum", "hdiutil", "ditto"):
            with self.subTest(command=command):
                self.log.write_text("")
                result = self.run_script("mac.setup.sh", fail=command)
                self.assertEqual(result.returncode, 17, result.stderr)
                self.assertIn("Alacritty installation", result.stderr)
                self.assertFalse((self.home / "Applications/Alacritty.app").exists())
                self.assertEqual(list(self.tmp.iterdir()), [])
                mounts = [c["args"][0] for c in self.commands() if c["name"] == "hdiutil"]
                if command == "ditto":
                    self.assertEqual(mounts, ["attach", "detach"])
                elif command in ("curl", "shasum"):
                    self.assertEqual(mounts, [])

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_failed_homebrew_download_is_not_executed_as_empty_script(self):
        self.prepare_mac_commands()
        (self.bin / "brew").unlink()
        if shutil.which("brew", path=self.env["PATH"]):
            self.skipTest("Host Homebrew would interfere with missing-Homebrew scenario")
        result = self.run_script("mac.setup.sh", fail="curl")
        self.assertEqual(result.returncode, 17, result.stderr)
        self.assertIn("Homebrew setup", result.stderr)
        self.assertEqual([c["name"] for c in self.commands()], ["uname", "curl"])
        self.assertNotIn("completed", result.stdout)
        self.assertEqual(list(self.tmp.iterdir()), [])

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_mac_downloaded_installer_failure_is_propagated(self):
        self.prepare_mac_commands()
        self.env["FAIL_INSTALLER"] = "oh-my-zsh.sh"
        result = self.run_script("mac.setup.sh")
        self.assertEqual(result.returncode, 19, result.stderr)
        self.assertIn("shell setup", result.stderr)
        self.assertIn("Package installation completed.", result.stdout)
        self.assertNotIn("Shell setup completed.", result.stdout)
        self.assertEqual(self.commands()[-1]["name"], "curl")
        self.assertEqual(list(self.tmp.iterdir()), [])

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_mac_setup_accepts_correct_existing_installations(self):
        script, prefix_bin = self.prepare_installed_mac()
        for _ in range(2):
            result = self.run_script(script, answer="n\n")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("macOS setup completed.", result.stdout)
        self.assertTrue((prefix_bin / "sha256sum").samefile(prefix_bin / "gsha256sum"))
        self.assertFalse(any(c["name"] == "curl" for c in self.commands()))
        clones = [c["args"][1] for c in self.commands() if c["name"] == "git"]
        source_repos = ["https://github.com/daniilperestoronin/mitr.git",
                        "https://github.com/daniilperestoronin/ulmi.git"]
        self.assertEqual(clones, source_repos + ["https://github.com/tmux-plugins/tmux-resurrect",
                                                "https://github.com/tmux-plugins/tmux-continuum"]
                         + source_repos)
        self.assertFalse(any(c["name"] in ("pip3", "python", "python3")
                             for c in self.commands()))
        installed = [c["args"] for c in self.commands() if c["name"] == "brew"]
        self.assertIn(["install", "--cask", "stats"], installed)
        self.assertEqual(installed.count(["install", "--cask", "obsidian"]), 2)
        for package in ("pylint", "flake8", "yamllint", "autopep8"):
            self.assertIn(["install", package], installed)
        self.assertEqual(list(self.tmp.iterdir()), [])
        self.assert_source_installations(macos=True)

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_mac_setup_rejects_conflicting_link_destinations(self):
        script, prefix_bin = self.prepare_installed_mac()
        destination = prefix_bin / "sha256sum"
        other = self.base / "other-checksum"
        other.write_text("keep this")
        for kind in ("file", "link"):
            with self.subTest(kind=kind):
                destination.unlink()
                if kind == "file":
                    destination.write_text("keep this")
                else:
                    destination.symlink_to(other)
                self.log.write_text("")
                result = self.run_script(script)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("conflicting link destination", result.stderr)
                self.assertEqual(destination.read_text(), "keep this")
                self.assertEqual(self.commands()[-1]["args"], ["install", "coreutils"])

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_mac_setup_does_not_skip_incomplete_installations(self):
        script, _ = self.prepare_installed_mac()
        (self.home / ".oh-my-zsh/oh-my-zsh.sh").unlink()
        self.env["FAIL_INSTALLER"] = "oh-my-zsh.sh"
        result = self.run_script(script)
        self.assertEqual(result.returncode, 19, result.stderr)
        self.assertIn("shell setup", result.stderr)
        self.assertEqual(self.commands()[-1]["name"], "curl")

        (self.home / ".local/share/kubectx/kubens").unlink()
        self.log.write_text("")
        result = self.run_script(script)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("package installation", result.stderr)
        self.assertEqual(self.commands()[-1]["name"], "git")

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_mac_preferences_failure_reaches_bootstrap(self):
        self.prepare_mac_commands()
        self.env["OSTYPE"] = "darwin"
        result = self.run_script("bootstrap.sh", answer="2\ny\n", fail="defaults")
        self.assertEqual(result.returncode, 17, result.stderr)
        self.assertIn("macOS preferences", result.stderr)
        self.assertIn("component installation", result.stderr)
        self.assertIn("Shell setup completed.", result.stdout)
        self.assertNotIn("macOS setup completed.", result.stdout)
        self.assertEqual(self.commands()[-1]["name"], "defaults")
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_mac_preferences_allow_missing_gui_processes(self):
        self.prepare_mac_commands()
        result = self.run_script(".macos", fail="killall")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("macOS preferences completed.", result.stdout)
        self.assertEqual(result.stderr.count("Warning:"), 3)

    def test_mac_preferences_stop_when_sudo_fails(self):
        self.prepare_mac_commands()
        result = self.run_script(".macos", fail="sudo")
        self.assertEqual(result.returncode, 17, result.stderr)
        self.assertEqual([c["name"] for c in self.commands()], ["sudo"])

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_linux_distribution_checks_precede_changes(self):
        release = self.base / "os-release"
        script = self.script_with_paths("linux.setup.sh", {"/etc/os-release": release})
        for contents in ("ID=fedora\n", "NAME=Unknown\n", None):
            with self.subTest(contents=contents):
                if contents is None:
                    release.unlink()
                else:
                    release.write_text(contents)
                result = self.run_script(script)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Error:", result.stderr)
                self.assertFalse(self.log.exists())
                self.assertEqual(list(self.home.iterdir()), [])
                self.assertEqual(list(self.tmp.iterdir()), [])

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_linux_architecture_selects_minikube_binary(self):
        self.env["OSTYPE"] = "linux-gnu"
        release = self.base / "os-release"
        script = self.script_with_paths("linux.setup.sh", {"/etc/os-release": release})
        for distro, arch, binary in (("ubuntu", "x86_64", "amd64"),
                                     ("debian", "aarch64", "arm64")):
            with self.subTest(distro=distro, arch=arch):
                release.write_text("ID=" + distro + "\n")
                self.env["TEST_ARCH"] = arch
                self.log.write_text("")
                result = self.run_script(script, fail="go")
                self.assertEqual(result.returncode, 17, result.stderr)
                snaps = [c["args"] for c in self.commands() if c["name"] == "snap"]
                self.assertEqual(snaps.count(["install", "obsidian", "--classic"]), 1)
                downloads = [a for c in self.commands() if c["name"] == "curl"
                             for a in c["args"] if "minikube-linux-" in a]
                self.assertEqual(len(downloads), 1)
                self.assertTrue(downloads[0].endswith("minikube-linux-" + binary))
                self.assertEqual(list(self.tmp.iterdir()), [])

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_linux_missing_package_manager_stops_before_changes(self):
        (self.bin / "apt-get").unlink()
        self.env["PATH"] = str(self.bin)
        result = self.run_script("linux.setup.sh")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("required command is missing: apt-get", result.stderr)
        self.assertFalse(self.log.exists())
        self.assertEqual(list(self.tmp.iterdir()), [])

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_platform_and_architecture_rejection_precedes_changes(self):
        for script, os_type, arch in (("linux.setup.sh", "darwin", "x86_64"),
                                      ("mac.setup.sh", "linux-gnu", "x86_64"),
                                      (".macos", "linux-gnu", "x86_64"),
                                      ("bootstrap.sh", "freebsd", "x86_64"),
                                      ("linux.setup.sh", "linux-gnu", "riscv64"),
                                      ("mac.setup.sh", "darwin", "ppc64")):
            with self.subTest(script=script, os_type=os_type, arch=arch):
                self.env.update(OSTYPE=os_type, TEST_ARCH=arch)
                self.log.write_text("")
                result = self.run_script(script, answer="1\n")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Error:", result.stderr)
                self.assertTrue(all(c["name"] == "uname" for c in self.commands()))
                self.assertEqual(list(self.home.iterdir()), [])
                self.assertEqual(list(self.tmp.iterdir()), [])

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_fresh_homebrew_is_available_in_the_current_process(self):
        self.prepare_mac_commands()
        template = self.base / "brew-template"
        shutil.copy2(self.bin / "brew", template)
        (self.bin / "brew").unlink()
        self.env["TEST_BREW_TEMPLATE"] = str(template)
        intel = self.base / "intel-prefix"
        arm = self.base / "arm-prefix"
        script = self.script_with_paths("mac.setup.sh", {
            "/usr/local/bin/brew": intel / "bin/brew",
            "/opt/homebrew/bin/brew": arm / "bin/brew",
        })
        for arch, prefix in (("x86_64", intel), ("arm64", arm)):
            with self.subTest(arch=arch):
                self.env.update(TEST_ARCH=arch, TEST_BREW_PREFIX=str(prefix))
                self.log.write_text("")
                # Stop after checking that installed brew serves later package commands.
                result = self.run_script(script, fail="luarocks")
                self.assertEqual(result.returncode, 17, result.stderr)
                self.assertIn("Homebrew setup completed.", result.stdout)
                commands = self.commands()
                self.assertTrue(any(c["name"] == "brew" and c["args"] == ["shellenv", "bash"]
                                    for c in commands))
                self.assertTrue(any(c["name"] == "brew" and c["args"] == ["install", "coreutils"]
                                    for c in commands))
                self.assertTrue((prefix / "bin/brew").exists())
                self.assertEqual(list(self.tmp.iterdir()), [])

    @unittest.skipIf(os.geteuid() == 0, "Requires a regular user")
    def test_shell_configs_load_homebrew_and_prefix_relative_completion(self):
        self.prepare_mac_commands()
        prefix = Path(self.env["TEST_BREW_PREFIX"])
        (prefix / "bin").mkdir(parents=True)
        shutil.move(self.bin / "brew", prefix / "bin/brew")
        (prefix / "etc").mkdir()
        (prefix / "etc/bash_completion").write_text("export COMPLETION_LOADED=yes\n")
        for name in (".oh-my-bash/oh-my-bash.sh", ".oh-my-zsh/oh-my-zsh.sh"):
            path = self.home / name
            path.parent.mkdir(parents=True)
            path.write_text('printf "PLUGIN_PREFIX=%s\\n" "$HOMEBREW_PREFIX"\n')
        for name, shell in ((".bashrc", "/bin/bash"), (".zshrc", "/usr/bin/zsh")):
            with self.subTest(shell=shell):
                if not Path(shell).exists():
                    continue
                config = self.script_with_paths(name, {
                    "/usr/local/bin/brew": prefix / "bin/brew",
                })
                result = subprocess.run(
                    # Zsh resets OSTYPE at startup, so simulate macOS inside the shell.
                    [shell, "-fic", 'OSTYPE=darwin; source "$TEST_CONFIG"; command -v brew; '
                     'printf "COMPLETION=%s\\n" "${COMPLETION_LOADED:-no}"'],
                    env={**self.env, "TEST_CONFIG": str(config)}, cwd=self.base,
                    capture_output=True, text=True, timeout=30,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("PLUGIN_PREFIX=" + str(prefix), result.stdout)
                self.assertIn(str(prefix / "bin/brew"), result.stdout)
                if name == ".bashrc":
                    self.assertIn("COMPLETION=yes", result.stdout)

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
