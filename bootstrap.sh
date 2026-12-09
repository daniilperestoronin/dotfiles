#!/usr/bin/env bash
set -Eeuo pipefail
trap 'printf "Error: %s failed at line %s (exit %s).\n" "$0" "$LINENO" "$?" >&2' ERR

if (( EUID == 0 )); then
    printf '%s\n' 'Error: run this script as a regular user, without sudo.' >&2
    exit 1
fi

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
cd -- "$script_dir"

read -r -p "Install components? (y/n) " -n 1
echo ""

if [[ $REPLY =~ ^[Yy]$ ]]; then
	if [[ "$OSTYPE" == "linux-gnu"* ]]; then
		bash linux.setup.sh
	elif [[ "$OSTYPE" == "darwin"* ]]; then
		bash mac.setup.sh
	else
		printf '%s\n' "Error: unsupported system type: $OSTYPE" >&2
		exit 1
	fi
fi

read -r -p "Copy dotfiles to your home directory? Existing files may be overwritten. (y/n) " -n 1
echo ""
if [[ $REPLY =~ ^[Yy]$ ]]; then
	cp -a ./.config .bashrc .zshrc ~

	if [[ "$OSTYPE" == "linux-gnu"* ]]; then
		mkdir -p "$HOME/.config/Code/User"
		cp ./vscode/settings.json "$HOME/.config/Code/User/"
	elif [[ "$OSTYPE" == "darwin"* ]]; then
		mkdir -p "$HOME/Library/Application Support/Code/User"
		cp ./vscode/settings.json "$HOME/Library/Application Support/Code/User/"
	else
		printf '%s\n' "Error: unsupported system type: $OSTYPE" >&2
		exit 1
	fi
fi
