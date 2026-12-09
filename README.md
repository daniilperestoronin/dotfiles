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

Bootstrap uses the local checkout without updating it. Run `git pull --ff-only`
in the repository separately when you want to update your dotfiles.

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
