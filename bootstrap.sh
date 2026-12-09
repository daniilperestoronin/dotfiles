#!/usr/bin/env bash
set -Eeuo pipefail
stage=initialization
trap 'printf "Error: %s: %s failed at line %s (exit %s). Earlier changes have not been rolled back.\n" "$0" "$stage" "$LINENO" "$?" >&2' ERR

if (( EUID == 0 )); then
    printf '%s\n' 'Error: run this script as a regular user, without sudo.' >&2
    exit 1
fi

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
cd -- "$script_dir"

# Collect choices before installers can change existing shell configuration.
read -r -p "Install components? (y/n) " install_choice || exit 0
read -r -p "Copy dotfiles to your home directory? (y/n) " copy_choice || exit 0

if [[ "$OSTYPE" == "linux-gnu"* ]]; then
    setup_script=linux.setup.sh
    vscode_settings="$HOME/.config/Code/User/settings.json"
elif [[ "$OSTYPE" == "darwin"* ]]; then
    setup_script=mac.setup.sh
    vscode_settings="$HOME/Library/Application Support/Code/User/settings.json"
else
    printf '%s\n' "Error: unsupported system type: $OSTYPE" >&2
    exit 1
fi

if [[ $copy_choice =~ ^[Yy]$ ]]; then
    # Only these files are managed; unrelated configuration stays untouched.
    sources=(
        .bashrc
        .zshrc
        .config/alacritty/alacritty.toml
        .config/helix/config.toml
        .config/mitr/mitr.yml
    )
    targets=()
    for source in "${sources[@]}"; do
        targets+=("$HOME/$source")
    done
    sources+=(.config/tmux/tmux.conf vscode/settings.json)
    targets+=("$HOME/.tmux.conf" "$vscode_settings")

    has_conflicts=false
    for index in "${!sources[@]}"; do
        source=${sources[$index]}
        target=${targets[$index]}
        if [[ ! -f $source ]]; then
            printf 'Error: source configuration is missing: %s\n' "$source" >&2
            exit 1
        fi
        if [[ -d $target && ! -L $target ]]; then
            printf 'Error: expected a configuration file, found a directory: %s\n' "$target" >&2
            exit 1
        fi
        parent=$(dirname -- "$target")
        while [[ $parent != / ]]; do
            if [[ ( -e $parent || -L $parent ) && ! -d $parent ]]; then
                printf 'Error: configuration parent is not a directory: %s\n' "$parent" >&2
                exit 1
            fi
            parent=$(dirname -- "$parent")
        done
        if [[ -e $target || -L $target ]]; then
            if [[ $has_conflicts == false ]]; then
                printf '%s\n' 'Existing configuration files:'
                has_conflicts=true
            fi
            printf '  %s\n' "$target"
        fi
    done

    if [[ $has_conflicts == true ]]; then
        printf '%s\n' '1) Overwrite' '2) Stop update'
        while true; do
            printf '%s' 'Choose [1/2] (default: 2): '
            if ! read -r conflict_choice; then
                conflict_choice=2
            fi
            case $conflict_choice in
                1) break ;;
                2|'')
                    printf '%s\n' 'Update stopped. No changes were made.'
                    exit 0
                    ;;
                *) printf '%s\n' 'Invalid choice. Enter 1 or 2.' ;;
            esac
        done
    fi
fi

if [[ $install_choice =~ ^[Yy]$ ]]; then
    stage="component installation"
    bash "$setup_script"
    printf '%s\n' 'Component installation completed.'
fi

if [[ $copy_choice =~ ^[Yy]$ ]]; then
    stage="configuration copy"
    for index in "${!sources[@]}"; do
        target=${targets[$index]}
        mkdir -p -- "$(dirname -- "$target")"
        # Replace a selected symlink rather than overwriting its referent.
        if [[ -L $target ]]; then
            rm -- "$target"
        fi
        cp -- "${sources[$index]}" "$target"
    done
    printf '%s\n' 'Configuration updated.'
fi
