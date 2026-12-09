# dotfiles

My dotfiles

## Installation

Run the bootstrap as your regular user, without `sudo`. Direct setup scripts
also reject root. The Linux installer uses `sudo` only for system packages,
system-wide binaries and fonts. Downloads, archive extraction, shell plugins
and editor extensions run as your user.

Linux setup installs system dependencies before user tools and stops on failure.
Go binaries and npm CLI tools are installed under `~/.local`. The existing Python
CLI tools share a user-owned virtual environment under
`~/.local/share/dotfiles/python-tools`, with command links in `~/.local/bin`.
This keeps the Python language server and its lint providers together without
changing system Python or adding another package manager. The shell configs add
`~/.local/bin` to `PATH`. If you skip applying the configs, add that directory
to your shell's `PATH` yourself. Changing your login shell may request your
password separately.

Existing root-owned files from earlier installations are not changed automatically.
Inspect and repair only the affected files before rerunning setup.

Setup scripts stop on required command failures and return a nonzero exit code.
Errors identify the script, stage and line; completion messages show which stages
finished. Earlier changes are not rolled back. Downloaded installers are executed
only after a successful download. Failure to restart macOS GUI applications is
reported as a warning because an application may not be running.

Bootstrap uses the local checkout without updating it. Run `git pull --ff-only`
in the repository separately when you want to update your dotfiles.

Bootstrap collects your choices before installing components or copying configs.
If any managed configuration files already exist, it lists their paths and offers
`1) Overwrite` or `2) Stop update`. Overwrite applies to all listed files; stopping,
pressing Enter or closing input cancels the entire run before changes are made.
Invalid choices are requested again. With no existing files, copying proceeds
without an overwrite prompt.

Only the managed files are copied; unrelated files under `~/.config` are retained.
Existing symlinks are listed too. Overwriting replaces the link with a regular
file without modifying its previous target. A directory where a configuration
file should be, or a non-directory parent, stops the run before installation.
Overwrite does not create backups.

The repository stores the tmux configuration in `.config/tmux/tmux.conf` and
installs it as `~/.tmux.conf`, preserving its existing location. The mitr
configuration is installed as `~/.config/mitr/mitr.yml`. Both participate in the
overwrite confirmation. These files do not add tmux or mitr to the package lists.

### Using git

```bash
git clone https://github.com/daniilperestoronin/dotfiles.git && cd dotfiles && bash bootstrap.sh
```

### Using wget

```bash
mkdir ditfiles && cd ditfiles && wget http://github.com/daniilperestoronin/dotfiles/tarball/main -O - | tar -xzv --strip-components 1 && bash bootstrap.sh
```

## Checks

Run `python3 -B -m unittest discover -s tests -v` as a regular user. These tests use
temporary directories and fake external commands; they do not install packages,
download installers or change your login shell. Root-rejection tests run only
when the test process is already root.
