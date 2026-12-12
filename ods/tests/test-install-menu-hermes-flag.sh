#!/usr/bin/env bash
# The install menu must not override an explicit Hermes flag.
# The Windows Pixel path passes --no-hermes; picking "Full Stack" used to turn
# Hermes back on and download it next to Pixel.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
menu_source="$(sed -n '/^show_install_menu() {/,/^}/p' "$ROOT/installers/lib/ui.sh")"
[[ -n "$menu_source" ]] || { echo "FAIL: show_install_menu not found" >&2; exit 1; }
# The menu no longer reads a choice. A leftover tty redirect is still stripped
# so an older function body can be eval'd the same way.
menu_source="${menu_source//< \/dev\/tty/}"

pass=0
fail=0
# The colors and flags below are read by the eval'd show_install_menu.
# shellcheck disable=SC2034
expect() {
    local label="$1" choice="$2" explicit="$3" initial="$4" want="$5" agent="${6:-HERMES}" existing="${7:-false}" got
    got="$(
        ai() { :; }; ai_warn() { :; }; warn() { :; }; log() { :; }; signal() { :; }
        BGRN='' AMB='' NC=''
        eval "$menu_source"
        printf -v "${agent}_EXPLICIT" '%s' "$explicit"
        printf -v "ENABLE_${agent}" '%s' "$initial"
        ODS_EXISTING_INSTALL="$existing"
        TIER=3
        show_install_menu >/dev/null <<<"$choice"
        selected_var="ENABLE_${agent}"
        printf '%s' "${!selected_var}"
    )"
    if [[ "$got" == "$want" ]]; then
        echo "PASS: $label"
        pass=$((pass + 1))
    else
        echo "FAIL: $label (ENABLE_${agent}=$got, expected $want)"
        fail=$((fail + 1))
    fi
}

expect 'Full Stack keeps explicit --no-hermes' 1 true false false
expect 'A typed choice cannot turn explicit --no-hermes back on' 2 true false false
expect 'Enter keeps explicit --no-hermes' '' true false false
expect 'Explicit --hermes stays on' 2 true true true
expect 'Full Stack enables Hermes without a flag' 1 false false true
expect 'A core-only keypress still enables Hermes' 2 false true true
expect 'Enter selects the full stack' '' false true true
expect 'An invalid keypress still selects the full stack' x false true true
expect 'A rerun enables Hermes when it was off' '' false false true HERMES true
expect 'A rerun keeps Hermes on' '' false true true HERMES true
expect 'Keep-current is no longer a choice; Hermes is enabled' 4 false false true HERMES true

chat_selection() {
    local existing="$1" webui_explicit="$2" webui="$3" libre_explicit="$4" libre="$5"
    ai() { :; }; ai_warn() { :; }; warn() { :; }; log() { :; }; signal() { :; }
    BGRN='' AMB='' NC=''
    eval "$menu_source"
    TIER=3
    ODS_EXISTING_INSTALL="$existing"
    WEBUI_EXPLICIT="$webui_explicit"
    ENABLE_OPEN_WEBUI="$webui"
    LIBRECHAT_EXPLICIT="$libre_explicit"
    ENABLE_LIBRECHAT="$libre"
    show_install_menu >/dev/null
    printf '%s %s' "$ENABLE_OPEN_WEBUI" "$ENABLE_LIBRECHAT"
}
expect_chat() {
    local label="$1" want="$2" got
    shift 2
    got="$(chat_selection "$@")"
    if [[ "$got" == "$want" ]]; then
        echo "PASS: $label"
        pass=$((pass + 1))
    else
        echo "FAIL: $label (got '$got', expected '$want')"
        fail=$((fail + 1))
    fi
}
expect_chat 'a new full stack installs LibreChat and keeps Open WebUI' 'true true' false false true false false
expect_chat 'a rerun keeps Open WebUI and does not add LibreChat' 'true false' true false true false false
expect_chat 'a rerun keeps a Portal-only install' 'false false' true false false false false
expect_chat '--with-webui on a new install keeps Open WebUI and LibreChat' 'true true' false true true false false
expect_chat '--no-webui on a new install stays off while LibreChat stays on' 'false true' false true false false false
expect_chat '--no-librechat on a new install leaves LibreChat off and keeps Open WebUI' 'true false' false false true true false

# The legacy OpenClaw extension was removed; no preset may select it.
if grep -q 'OPENCLAW' <<<"$menu_source"; then
    echo "FAIL: install menu still selects the removed legacy OpenClaw extension"
    fail=$((fail + 1))
else
    echo "PASS: install menu no longer selects the removed legacy OpenClaw extension"
    pass=$((pass + 1))
fi

echo "Results: $pass passed, $fail failed"
[[ "$fail" -eq 0 ]]
