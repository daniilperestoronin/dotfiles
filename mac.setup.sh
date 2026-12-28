#!/usr/bin/env bash
set -Eeuo pipefail
stage=initialization
trap 'printf "Error: %s: %s failed at line %s (exit %s). Earlier changes have not been rolled back.\n" "$0" "$stage" "$LINENO" "$?" >&2' ERR

if (( EUID == 0 )); then
    printf '%s\n' 'Error: run this script as a regular user, without sudo.' >&2
    exit 1
fi

stage="platform checks"
if [[ $OSTYPE != darwin* ]]; then
    printf 'Error: macOS setup requires macOS, got %s.\n' "$OSTYPE" >&2
    exit 1
fi
machine_arch=$(uname -m)
case $machine_arch in
    arm64) default_brew=/opt/homebrew/bin/brew ;;
    x86_64) default_brew=/usr/local/bin/brew ;;
    *)
        printf 'Error: unsupported macOS architecture: %s. Expected x86_64 or arm64.\n' "$machine_arch" >&2
        exit 1
        ;;
esac

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
setup_tmp_dir=$(mktemp -d "${TMPDIR:-/tmp}/dotfiles.XXXXXXXX")
alacritty_mount=
cleanup() {
    if [[ -n $alacritty_mount ]]; then
        if ! hdiutil detach "$alacritty_mount"; then
            printf 'Warning: could not detach %s; temporary files kept in %s.\n' \
                "$alacritty_mount" "$setup_tmp_dir" >&2
            return
        fi
    fi
    rm -rf -- "$setup_tmp_dir"
}
trap cleanup EXIT

link_if_needed() {
    if [[ -L $2 && $1 -ef $2 ]]; then
        return
    fi
    if [[ -e $2 || -L $2 ]]; then
        printf 'Error: conflicting link destination: %s\n' "$2" >&2
        return 1
    fi
    ln -s "$1" "$2"
}

stage="Homebrew setup"
# Component installation was selected already; skip per-package confirmations.
export HOMEBREW_NO_ASK=1
brew_bin=$(command -v brew || printf '%s' "$default_brew")
if [[ ! -x $brew_bin ]]; then
    printf '%s\n' 'Installing Homebrew...'
    curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh \
        -o "$setup_tmp_dir/homebrew.sh"
    /bin/bash "$setup_tmp_dir/homebrew.sh"
else
    echo "Updating Homebrew"
    # Make sure we’re using the latest Homebrew.
    "$brew_bin" update
    # Upgrade any already-installed formulae.
    "$brew_bin" upgrade
fi

# Capture separately so a failed shellenv command cannot be hidden by eval.
brew_env=$("$brew_bin" shellenv bash)
eval "$brew_env"
unset brew_env
BREW_PREFIX=$("$brew_bin" --prefix)
export PATH="$HOME/.local/bin:$PATH"
mkdir -p "$HOME/.local/bin"
printf '%s\n' 'Homebrew setup completed.'
stage="package installation"

# Install GNU core utilities (those that come with macOS are outdated).
# Don’t forget to add `$(brew --prefix coreutils)/libexec/gnubin` to `$PATH`.
brew install coreutils
link_if_needed "${BREW_PREFIX}/bin/gsha256sum" "${BREW_PREFIX}/bin/sha256sum"

# Install GNU `find`, `locate`, `updatedb`, and `xargs`, `g`-prefixed.
brew install findutils

# Install `wget` with IRI support.
brew install wget

# Install more recent versions of some macOS tools.
brew install grep

# Install ctag
brew install ctags

# Install fzf, ripgrep and fd
brew install fzf
brew install ripgrep
brew install fd

# Install utils
brew install bat

# Install git
brew install git

# Install terminal things
stage="Alacritty installation"
alacritty_app="$HOME/Applications/Alacritty.app"
if [[ -x /Applications/Alacritty.app/Contents/MacOS/alacritty ]]; then
    alacritty_app=/Applications/Alacritty.app
elif [[ ! -x "$alacritty_app/Contents/MacOS/alacritty" ]]; then
    if [[ -e $alacritty_app || -L $alacritty_app ]]; then
        printf 'Error: incomplete Alacritty installation at %s.\n' "$alacritty_app" >&2
        exit 1
    fi
    # Official universal DMG; update the version and checksum together.
    alacritty_version=0.17.0
    alacritty_sha256=ad8d7de35fb38e43184776cac6dfee05ca325caa0b6639a06a55e54e4b026620
    curl -fsSL "https://github.com/alacritty/alacritty/releases/download/v${alacritty_version}/Alacritty-v${alacritty_version}.dmg" \
        -o "$setup_tmp_dir/alacritty.dmg"
    printf '%s  %s\n' "$alacritty_sha256" "$setup_tmp_dir/alacritty.dmg" | shasum -a 256 -c -
    mkdir -p "$HOME/Applications"
    hdiutil attach "$setup_tmp_dir/alacritty.dmg" -readonly -nobrowse \
        -mountpoint "$setup_tmp_dir/alacritty-volume"
    alacritty_mount="$setup_tmp_dir/alacritty-volume"
    ditto "$alacritty_mount/Alacritty.app" "$setup_tmp_dir/Alacritty.app"
    hdiutil detach "$alacritty_mount"
    alacritty_mount=
    mv "$setup_tmp_dir/Alacritty.app" "$alacritty_app"
    printf '%s\n' 'Alacritty installed. If macOS blocks opening it, allow it in System Settings > Privacy & Security.'
fi
link_if_needed "$alacritty_app/Contents/MacOS/alacritty" "$HOME/.local/bin/alacritty"
stage="package installation"
brew install tmux

# Install programming languages
brew install openjdk
brew install python
brew install go
brew install node
brew install lua

brew install cmake
brew install yarn
brew install npm
brew install maven
brew install gradle
brew install luarocks
brew install protobuf

# Install language tools
# Java
brew install google-java-format
# go
brew install golangci-lint
go install golang.org/x/tools/cmd/goimports@latest
go install github.com/go-delve/delve/cmd/dlv@latest
# python
brew install pylint
brew install flake8
brew install autopep8
# lua
luarocks install luacheck
luarocks install --server=https://luarocks.org/dev luaformatter
# yaml
brew install yamllint
# spell
npm install -g cspell
# protobuf
brew tap yoheimuta/protolint
brew install protolint

# Build from fresh sources; the EXIT trap removes the checkouts afterwards.
stage="mitr installation"
git clone https://github.com/daniilperestoronin/mitr.git "$setup_tmp_dir/mitr"
make -C "$setup_tmp_dir/mitr" deps
make -C "$setup_tmp_dir/mitr" vendor
make -C "$setup_tmp_dir/mitr" install PREFIX="$HOME/.local" APPDIR="$HOME/Applications"

stage="ulmi installation"
git clone https://github.com/daniilperestoronin/ulmi.git "$setup_tmp_dir/ulmi"
GOBIN="$HOME/.local/bin" make -C "$setup_tmp_dir/ulmi" install
stage="package installation"

# Install virtualization and cloud things
brew install docker
brew install colima
brew install minikube
brew install kubectl
brew install helm

kubectx_dir="$HOME/.local/share/kubectx"
if [[ ! -f "$kubectx_dir/kubectx" || ! -f "$kubectx_dir/kubens" ]]; then
    git clone https://github.com/ahmetb/kubectx "$kubectx_dir"
fi
link_if_needed "$kubectx_dir/kubectx" "$HOME/.local/bin/kubectx"
link_if_needed "$kubectx_dir/kubens" "$HOME/.local/bin/kubens"

# Install grpcurl
brew install grpcurl

# Install Codex CLI
brew install --cask codex

# Install text editors and ide
# Install helix
brew install helix
# Install VSC
brew install --cask visual-studio-code
bash "$script_dir/vscode/plugin.setup.sh"

# Install unified IntelliJ IDEA (Community features remain free).
if ! brew install --cask intellij-idea; then
    printf '%s\n' 'Warning: optional IntelliJ IDEA installation failed; continuing setup. Retry later with: brew install --cask intellij-idea' >&2
fi

# Show system metrics in the macOS menu bar
brew install --cask stats

# Install telegram
brew install --cask telegram-desktop

# Install Obsidian
brew install --cask obsidian

# Install firefox
brew install --cask firefox

# Install macpass
brew install --cask macpass

printf '%s\n' 'Package installation completed.'
stage="shell setup"

# Install oh-my-zsh
if [[ ! -f "$HOME/.oh-my-zsh/oh-my-zsh.sh" ]]; then
    curl -fsSL https://raw.githubusercontent.com/ohmyzsh/ohmyzsh/master/tools/install.sh \
        -o "$setup_tmp_dir/oh-my-zsh.sh"
    sh "$setup_tmp_dir/oh-my-zsh.sh" --unattended --keep-zshrc
fi
if [[ ! -f "$HOME/.oh-my-zsh/custom/plugins/zsh-autosuggestions/zsh-autosuggestions.zsh" ]]; then
    git clone https://github.com/zsh-users/zsh-autosuggestions \
        "$HOME/.oh-my-zsh/custom/plugins/zsh-autosuggestions"
fi

# Install oh-my-bash
if [[ ! -f "$HOME/.oh-my-bash/oh-my-bash.sh" ]]; then
    curl -fsSL https://raw.githubusercontent.com/ohmybash/oh-my-bash/master/tools/install.sh \
        -o "$setup_tmp_dir/oh-my-bash.sh"
    bash "$setup_tmp_dir/oh-my-bash.sh" --unattended
fi
brew install bash-completion

# Install JetBrains Mono Nerd Font
brew install --cask font-jetbrains-mono-nerd-font

# Keep session snapshots and plugin checkouts outside the dotfiles repository.
for plugin in resurrect continuum; do
    if [[ ! -f "$HOME/.tmux/plugins/tmux-$plugin/$plugin.tmux" ]]; then
        git clone "https://github.com/tmux-plugins/tmux-$plugin" \
            "$HOME/.tmux/plugins/tmux-$plugin"
    fi
done

# Use zsh by default
chsh -s /bin/zsh

printf '%s\n' 'Shell setup completed.'
stage="macOS preferences"
read -r -p "Update macOS settings? (y/n) " reply || reply=n
if [[ $reply =~ ^[Yy]$ ]]; then
    bash "$script_dir/.macos"
fi
printf '%s\n' 'macOS setup completed.'
