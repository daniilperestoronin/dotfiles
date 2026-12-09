#!/usr/bin/env bash
set -Eeuo pipefail
stage=initialization
trap 'printf "Error: %s: %s failed at line %s (exit %s). Earlier changes have not been rolled back.\n" "$0" "$stage" "$LINENO" "$?" >&2' ERR

if (( EUID == 0 )); then
    printf '%s\n' 'Error: run this script as a regular user, without sudo.' >&2
    exit 1
fi

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
setup_tmp_dir=$(mktemp -d)
trap 'rm -rf -- "$setup_tmp_dir"' EXIT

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
if ! command -v brew >/dev/null 2>&1; then
    printf '%s\n' 'Installing Homebrew...'
    curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh \
        -o "$setup_tmp_dir/homebrew.sh"
    /bin/bash "$setup_tmp_dir/homebrew.sh"
else
    echo "Updating Homebrew"
    # Make sure we’re using the latest Homebrew.
    brew update
    # Upgrade any already-installed formulae.
    brew upgrade
fi

# Resolve the prefix before reporting Homebrew setup as complete.
BREW_PREFIX=$(brew --prefix)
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
brew install --cask alacritty
brew install zellij
brew install yazi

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
pip3 install pylint
pip3 install flake8
brew install autopep8
# lua
luarocks install luacheck
luarocks install --server=https://luarocks.org/dev luaformatter
# yaml
pip3 install yamllint
# spell
npm install -g cspel
# protobuf
brew tap yoheimuta/protolint
brew install protolint

# Install static site generators
brew install hugo

# Install virtualization and cloud things
brew install podman
brew install minikube
brew install kubectl
brew install helm

if [[ ! -f /opt/kubectx/kubectx || ! -f /opt/kubectx/kubens ]]; then
    git clone https://github.com/ahmetb/kubectx /opt/kubectx
fi
link_if_needed /opt/kubectx/kubectx /usr/local/bin/kubectx
link_if_needed /opt/kubectx/kubens /usr/local/bin/kubens

# Install lens
brew install --cask lens

# Install API platforms
# Install postman
brew install --cask postman
# Install grpcurl
brew install grpcurl

# Install text editors and ide
# Install helix
brew install helix
# Install VSC
brew install --cask visual-studio-code
bash "$script_dir/vscode/plugin.setup.sh"

# Install Idea CE
brew install --cask intellij-idea-ce

# Install telegram
brew install --cask telegram-desktop

# Install chromium
brew install --cask chromium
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
echo "[ -f /usr/local/etc/bash_completion ] && . /usr/local/etc/bash_completion" >>~/.bash_profile

# Install JetBrains Mono Nerd Font
brew install --cask font-jetbrains-mono-nerd-font

# Use zsh by default
chsh -s /bin/zsh

printf '%s\n' 'Shell setup completed.'
stage="macOS preferences"
read -r -p "Update macOS settings? (y/n) " reply || reply=n
if [[ $reply =~ ^[Yy]$ ]]; then
    bash "$script_dir/.macos"
fi
printf '%s\n' 'macOS setup completed.'
