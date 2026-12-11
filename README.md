```text
      _       _    __ _ _
     | |     | |  / _(_) |
   __| | ___ | |_| |_ _| | ___  ___
  / _` |/ _ \| __|  _| | |/ _ \/ __|
 | (_| | (_) | |_| | | | |  __/\__ \
  \__,_|\___/ \__|_| |_|_|\___||___/
```

Personal dotfiles for Linux and macOS with scripts to install components and apply configurations.

## Installation

Clone and run without `sudo`:

```bash
git clone https://github.com/daniilperestoronin/dotfiles.git && cd dotfiles && bash bootstrap.sh
```

Or download the archive:

```bash
mkdir dotfiles && cd dotfiles && wget https://github.com/daniilperestoronin/dotfiles/tarball/main -O - | tar -xzv --strip-components 1 && bash bootstrap.sh
```

Choose components, configuration, or both. Use arrow keys or 1–4, then Enter.
The installer asks before overwriting existing configs.
