#!/usr/bin/env bash
set -Eeuo pipefail
stage=initialization
trap 'printf "Error: %s: %s failed at line %s (exit %s). Earlier changes have not been rolled back.\n" "$0" "$stage" "$LINENO" "$?" >&2' ERR

if (( EUID == 0 )); then
    printf '%s\n' 'Error: run this script as a regular user, without sudo.' >&2
    exit 1
fi

stage="platform checks"
if [[ $OSTYPE != linux-gnu* ]]; then
    printf 'Error: Linux setup requires GNU/Linux, got %s.\n' "$OSTYPE" >&2
    exit 1
fi
if [[ ! -r /etc/os-release ]]; then
    printf '%s\n' 'Error: cannot identify the Linux distribution: /etc/os-release is missing.' >&2
    exit 1
fi
# shellcheck source=/dev/null
source /etc/os-release
case ${ID:-} in
    ubuntu|debian) ;;
    *)
        printf 'Error: unsupported Linux distribution: %s. Expected Ubuntu or Debian.\n' "${ID:-unknown}" >&2
        exit 1
        ;;
esac
for required in apt-get sudo; do
    if ! command -v "$required" >/dev/null 2>&1; then
        printf 'Error: required command is missing: %s.\n' "$required" >&2
        exit 1
    fi
done
machine_arch=$(uname -m)
case $machine_arch in
    x86_64|amd64) minikube_arch=amd64 ;;
    aarch64|arm64) minikube_arch=arm64 ;;
    *)
        printf 'Error: unsupported Linux architecture: %s. Expected x86_64 or ARM64.\n' "$machine_arch" >&2
        exit 1
        ;;
esac

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
setup_tmp_dir=$(mktemp -d)
trap 'rm -rf -- "$setup_tmp_dir"' EXIT

install_system_components() {
    stage="system components"
    printf '%s\n' 'Installing system components...'
    sudo apt-get update
    sudo apt-get install -y \
        snapd grep bat fzf curl findutils dnsutils net-tools netcat-openbsd \
        fontconfig unzip openjdk-21-jdk python3 python3-pip python3-venv \
        golang-go nodejs npm make git protobuf-compiler maven zsh tmux

    sudo snap install gradle --classic
    sudo snap install yaml-language-server
    sudo snap install alacritty --classic
    sudo snap install helix --classic
    sudo snap install code --classic
    sudo snap install intellij-idea-community --classic
    sudo snap install docker
    sudo snap install kubectl --classic
    sudo snap install helm --classic
    sudo snap install keepassxc --edge
    sudo snap install telegram-desktop --edge
    sudo snap install obsidian --classic
    sudo snap install firefox

    # Download and unpack as the user; elevate only system writes.
    curl -fL --retry 3 \
        https://github.com/ryanoasis/nerd-fonts/releases/latest/download/JetBrainsMono.zip \
        -o "$setup_tmp_dir/JetBrainsMono.zip"
    unzip -q "$setup_tmp_dir/JetBrainsMono.zip" -d "$setup_tmp_dir/fonts"
    sudo install -d -m 755 /usr/local/share/fonts/JetBrainsMono
    sudo install -m 644 "$setup_tmp_dir/fonts/"*.ttf /usr/local/share/fonts/JetBrainsMono/
    sudo fc-cache -f /usr/local/share/fonts/JetBrainsMono

    curl -fL --retry 3 \
        "https://github.com/kubernetes/minikube/releases/latest/download/minikube-linux-$minikube_arch" \
        -o "$setup_tmp_dir/minikube"
    sudo install -d -m 755 /usr/local/bin
    sudo install -m 755 "$setup_tmp_dir/minikube" /usr/local/bin/minikube

    git clone https://github.com/ahmetb/kubectx "$setup_tmp_dir/kubectx"
    sudo install -m 755 "$setup_tmp_dir/kubectx/kubectx" "$setup_tmp_dir/kubectx/kubens" /usr/local/bin/
}

install_user_components() {
    stage="user components"
    printf '%s\n' 'Installing user components...'
    mkdir -p "$HOME/.local/bin"
    export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH:/snap/bin"

    curl -fsSL https://sh.rustup.rs -o "$setup_tmp_dir/rustup.sh"
    sh "$setup_tmp_dir/rustup.sh" -y

    # Keep Go executables in the same user-owned bin directory as other CLI tools.
    export GOBIN="$HOME/.local/bin"
    go install github.com/golangci/golangci-lint/cmd/golangci-lint@latest
    go install github.com/nametake/golangci-lint-langserver@latest
    go install golang.org/x/tools/gopls@latest
    go install golang.org/x/tools/cmd/goimports@latest
    go install github.com/go-delve/delve/cmd/dlv@latest
    go install github.com/yoheimuta/protolint/cmd/protolint@latest
    go install github.com/fullstorydev/grpcui/cmd/grpcui@latest
    go install github.com/fullstorydev/grpcurl/cmd/grpcurl@latest

    # Build from fresh sources; the EXIT trap removes the checkouts afterwards.
    stage="mitr installation"
    git clone https://github.com/daniilperestoronin/mitr.git "$setup_tmp_dir/mitr"
    make -C "$setup_tmp_dir/mitr" deps
    make -C "$setup_tmp_dir/mitr" vendor
    make -C "$setup_tmp_dir/mitr" install PREFIX="$HOME/.local"

    stage="ulmi installation"
    git clone https://github.com/daniilperestoronin/ulmi.git "$setup_tmp_dir/ulmi"
    GOBIN="$HOME/.local/bin" make -C "$setup_tmp_dir/ulmi" install
    stage="user components"

    # Share lint providers with pylsp without modifying system Python.
    local python_tools_dir="$HOME/.local/share/dotfiles/python-tools"
    python3 -m venv "$python_tools_dir"
    "$python_tools_dir/bin/python" -m pip install \
        pylint flake8 ruff jedi-language-server python-lsp-server yamllint
    local tool
    for tool in pylint pylint-config pyreverse symilar flake8 pyflakes pycodestyle \
        ruff jedi-language-server pylsp yamllint; do
        ln -sfnT "$python_tools_dir/bin/$tool" "$HOME/.local/bin/$tool"
    done

    npm install --global --prefix "$HOME/.local" yarn typescript-language-server typescript
    npm install --global --prefix "$HOME/.local" @openai/codex
    bash "$script_dir/vscode/plugin.setup.sh"

    if [[ ! -d "$HOME/.oh-my-zsh" ]]; then
        curl -fsSL https://raw.githubusercontent.com/ohmyzsh/ohmyzsh/master/tools/install.sh \
            -o "$setup_tmp_dir/oh-my-zsh.sh"
        ZSH="$HOME/.oh-my-zsh" sh "$setup_tmp_dir/oh-my-zsh.sh" --unattended --keep-zshrc
    fi
    if [[ ! -d "$HOME/.oh-my-zsh/custom/plugins/zsh-autosuggestions" ]]; then
        git clone https://github.com/zsh-users/zsh-autosuggestions \
            "$HOME/.oh-my-zsh/custom/plugins/zsh-autosuggestions"
    fi

    if [[ ! -d "$HOME/.oh-my-bash" ]]; then
        curl -fsSL https://raw.githubusercontent.com/ohmybash/oh-my-bash/master/tools/install.sh \
            -o "$setup_tmp_dir/oh-my-bash.sh"
        OSH="$HOME/.oh-my-bash" bash "$setup_tmp_dir/oh-my-bash.sh" --unattended
    fi

    # Keep session snapshots and plugin checkouts outside the dotfiles repository.
    local plugin
    for plugin in resurrect continuum; do
        if [[ ! -f "$HOME/.tmux/plugins/tmux-$plugin/$plugin.tmux" ]]; then
            git clone "https://github.com/tmux-plugins/tmux-$plugin" \
                "$HOME/.tmux/plugins/tmux-$plugin"
        fi
    done

    # Without sudo or a username, chsh changes the invoking user's shell.
    chsh -s "$(command -v zsh)"
}

# Keep these calls outside conditionals so errexit remains active inside them.
install_system_components
printf '%s\n' 'System components completed.'
install_user_components
printf '%s\n' 'Linux setup completed.'
