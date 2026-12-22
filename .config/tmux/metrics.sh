#!/bin/sh
# tmux runs each metric asynchronously and keeps its last completed value.
export LC_ALL=C

linux_cpu() {
    # Two aggregate samples, excluding guest time already counted in user/nice.
    for sample in 1 2; do
        [ "$sample" = 1 ] || sleep 1
        head -n 1 /proc/stat
    done | awk '/^cpu / {
        total = $2+$3+$4+$5+$6+$7+$8+$9
        idle = $5+$6
        if (NR == 2 && total > prev)
            printf "%.0f%%", 100 * (1 - (idle - prev_idle)/(total - prev))
        prev = total
        prev_idle = idle
    }'
}

metric() {
    case "$(uname -s):$1" in
        Darwin:bat)
            pmset -g batt | awk 'match($0, /[0-9]+%/) {print substr($0, RSTART, RLENGTH); exit}'
            ;;
        Darwin:cpu)
            # The first row averages CPU usage since boot.
            iostat -n 0 -c 2 -w 1 | awk '$3 ~ /^[0-9]+$/ && ++n == 2 {print (100 - $3) "%"}'
            ;;
        Darwin:mem)
            vm_stat | awk -v total="$(sysctl -n hw.memsize)" '
                /page size of/ {size = $8}
                /^(Anonymous pages|Pages wired down|Pages occupied by compressor):/ {pages += $NF}
                END {if (size && pages && total > 0)
                    printf "%.1f/%.1fG", pages * size / 1073741824, total / 1073741824}'
            ;;
        Linux:bat)
            for battery in /sys/class/power_supply/*; do
                [ -r "$battery/capacity" ] || continue
                [ "$(cat "$battery/type")" = Battery ] || continue
                awk '/^[0-9]+$/ {print $1 "%"}' "$battery/capacity"
                break
            done
            ;;
        Linux:cpu) linux_cpu ;;
        Linux:mem)
            awk '/^MemTotal:/ {total = $2}
                 /^MemAvailable:/ {available = $2; found = 1}
                 END {if (total && found)
                     printf "%.1f/%.1fG", (total - available) / 1048576, total / 1048576}' /proc/meminfo
            ;;
    esac
}

value=$(metric "$1" 2>/dev/null)
printf '%s\n' "${value:-N/A}"
