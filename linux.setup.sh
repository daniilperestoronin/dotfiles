#!/usr/bin/env bash

# Update packages and install snap
apt update
apt install snapd

########################################################
# Install tools
########################################################

apt -y install \
    grep \
    bat \
    fzf \
    curl \
    findutils \
    dnsutils \
    net-tools \
    netcat

# Install JetBrains Mono Nerd Font system-wide (this script runs via sudo).
(
    font_tmp_dir=$(mktemp -d) || exit 1
    trap 'rm -rf -- "$font_tmp_dir"' EXIT
    font_install_dir=/usr/local/share/fonts/JetBrainsMono

    apt -y install fontconfig unzip || exit 1
    curl -fL --retry 3 \
        https://github.com/ryanoasis/nerd-fonts/releases/latest/download/JetBrainsMono.zip \
        -o "$font_tmp_dir/JetBrainsMono.zip" || exit 1
    unzip -q "$font_tmp_dir/JetBrainsMono.zip" -d "$font_tmp_dir/fonts" || exit 1
    install -d -m 755 "$font_install_dir" || exit 1
    install -m 644 "$font_tmp_dir/fonts/"*.ttf "$font_install_dir/" || exit 1
    fc-cache -f "$font_install_dir" || exit 1
) || exit 1

########################################################
# Install programming languages
########################################################

# java, python, go, js
apt -y install \
    openjdk-21-jdk \
    python3 python3-pip python3-venv\
    golang-go \
    nodejs

# Install rust
curl https://sh.rustup.rs -sSf | sh
export PATH=$PATH:$HOME/.cargo/bin

########################################################
# Install dev tools
########################################################

apt -y install make \
    git \
    protobuf-compiler

# java
apt install maven
snap install gradle --classic

# golang
go install github.com/golangci/golangci-lint/cmd/golangci-lint@latest
go install github.com/nametake/golangci-lint-langserver@latest
go install golang.org/x/tools/gopls@latest
go install golang.org/x/tools/cmd/goimports@latest
go install github.com/go-delve/delve/cmd/dlv@latest
go install github.com/yoheimuta/protolint/cmd/protolint@latest
go install github.com/fullstorydev/grpcui/cmd/grpcui@latest

# python
pip3 install \
    pylint \
    flake8 \
    ruff \
    jedi-language-server \
    python-lsp-server

# yaml
pip3 install yamllint
snap install yaml-language-server

# js
apt install npm
npm install -g yarn
npm install -g typescript-language-server typescript

# terminal, code editors
snap install alacritty --classic
snap install zellij --classic
snap install helix --classic

snap install --classic code # vsc
bash ./vscode/plugin.setup.sh

snap install intellij-idea-community --classic

########################################################
# Install utils
########################################################
snap install docker

# k8s
snap install kubectl --classic
snap install helm --classic

curl -LO https://github.com/kubernetes/minikube/releases/latest/download/minikube-linux-amd64
sudo install minikube-linux-amd64 /usr/local/bin/minikube && rm minikube-linux-amd64

git clone https://github.com/ahmetb/kubectx /opt/kubectx
ln -s /opt/kubectx/kubectx /usr/local/bin/kubectx
ln -s /opt/kubectx/kubens /usr/local/bin/kubens

go install github.com/fullstorydev/grpcurl/cmd/grpcurl@latest

snap install hugo

snap install postman

snap install keepassxc --edge
snap install telegram-desktop --edge
snap install obsidian --classic
snap install firefox

# Install oh-my-zsh
apt -y install zsh
bash -c "$(curl -fsSL https://raw.github.com/ohmyzsh/ohmyzsh/master/tools/install.sh)"
git clone https://github.com/zsh-users/zsh-autosuggestions ~/.oh-my-zsh/custom/plugins/zsh-autosuggestions

# Install oh-my-bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/ohmybash/oh-my-bash/master/tools/install.sh)"

chsh -s $(which zsh)
