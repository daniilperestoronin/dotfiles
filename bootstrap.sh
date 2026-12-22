#!/usr/bin/env bash
set -Eeuo pipefail
stage=initialization
trap 'printf "Error: %s: %s failed at line %s (exit %s). Earlier changes have not been rolled back.\n" "$0" "$stage" "$LINENO" "$?" >&2' ERR

cat <<'LOGO'
      _       _    __ _ _
     | |     | |  / _(_) |
   __| | ___ | |_| |_ _| | ___  ___
  / _` |/ _ \| __|  _| | |/ _ \/ __|
 | (_| | (_) | |_| | | | |  __/\__ \
  \__,_|\___/ \__|_| |_|_|\___||___/

LOGO

if (( EUID == 0 )); then
    printf '%s\n' 'Error: run this script as a regular user, without sudo.' >&2
    exit 1
fi

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
cd -- "$script_dir"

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

choose_action() {
    local options=(
        'Install components and copy configuration'
        'Install components only'
        'Copy configuration only'
        'Exit'
    )
    local selected=0 key sequence index

    printf '%s\n' 'What would you like to do?'
    for index in "${!options[@]}"; do
        printf '  %s) %s\n' "$((index + 1))" "${options[$index]}"
    done

    # Keep redirected input/output and basic terminals free of escape sequences.
    if [[ ! -t 0 || ! -t 1 || ${TERM:-dumb} == dumb ]]; then
        while true; do
            printf '%s' 'Choose [1-4] (empty: exit): '
            IFS= read -r action || exit 0
            case $action in
                1|2|3|4) return ;;
                '') action=4; return ;;
                *) printf '%s\n' 'Invalid choice. Enter 1, 2, 3 or 4.' ;;
            esac
        done
    fi

    printf '%s\n' 'Use Up/Down or 1-4 to select, Enter to confirm, q to exit.'
    while true; do
        printf '\r\033[2K> %s' "${options[$selected]}"
        if ! IFS= read -rsn 1 key; then
            printf '\n'
            exit 0
        fi
        case $key in
            '') action=$((selected + 1)); printf '\n'; return ;;
            [1-4]) selected=$((key - 1)) ;;
            q|Q) action=4; printf '\n'; return ;;
            $'\033')
                # Bound the wait for an incomplete escape sequence (Bash 3.2 compatible).
                sequence=''
                if IFS= read -rsn 2 -t 1 sequence; then
                    case $sequence in
                        '[A'|'OA') selected=$(((selected + 3) % 4)) ;;
                        '[B'|'OB') selected=$(((selected + 1) % 4)) ;;
                    esac
                fi
                ;;
        esac
    done
}

# Collect the choice before installers can change existing shell configuration.
choose_action
install_components=false
copy_configuration=false
case $action in
    1) install_components=true; copy_configuration=true ;;
    2) install_components=true ;;
    3) copy_configuration=true ;;
    4) exit 0 ;;
esac

if [[ $copy_configuration == true ]]; then
    # Only these files are managed; unrelated configuration stays untouched.
    sources=(
        .bashrc
        .zshrc
        .config/alacritty/alacritty.toml
        .config/helix/config.toml
        .config/mitr/mitr.yml
        .config/tmux/metrics.sh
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

if [[ $install_components == true ]]; then
    stage="component installation"
    bash "$setup_script"
    printf '%s\n' 'Component installation completed.'
fi

if [[ $copy_configuration == true ]]; then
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
