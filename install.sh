#!/bin/bash
# install.sh — idempotent installer for the Xahau Hooks Skill.
#
# What it does:
#   1. Checks for python3 (>= 3.9). The CLI is stdlib-only — there is
#      nothing to pip-install.
#   2. Exposes xahau-hooks in ~/.local/bin as a symlink. Never
#      overwrites a file or symlink it did not create.
#   3. Runs the test suite as a self-check.
#
# Node tooling (hooks-compiler for `build`, xahau.js for the
# testnet installer) is separate and optional for reads:
#   cd tools && npm install
#
# Safe to re-run: every step detects existing state and skips
# cleanly. The installer never touches any wallet config — this
# skill holds no keys and no config at all.
set -u

SRC="$(cd "$(dirname "$0")" && pwd)"
BIN_DST="$HOME/.local/bin"
MARKER="# installed by xahau-hooks-skill install.sh"
PASS=0
FAIL=0

say() { printf '%s\n' "$*"; }
die() { say "ERROR: $*" >&2; exit 1; }

say "== Xahau Hooks Skill installer =="
say "   source: $SRC"
say ""

# ---- 1. python3 -----------------------------------------------------------
say "-- checking python3"
command -v python3 >/dev/null 2>&1 || die "python3 not found. Install Python 3.9+ (https://www.python.org/downloads/) and re-run."
PYVER="$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)'; then
    die "python3 is $PYVER; this skill needs Python 3.9 or newer."
fi
say "   ok: python3 $PYVER (stdlib only — nothing to install)"

# ---- 2. node (optional, for build/install tools) ---------------------------
say "-- checking node (optional)"
if command -v node >/dev/null 2>&1; then
    say "   ok: node $(node --version) — run 'cd tools && npm install' to enable build + testnet installs"
else
    say "   NOTE: node not found. Reads (inspect/verify/explain) work without it;"
    say "         install Node >= 20.12 to build hooks or use the testnet installer."
fi

# ---- 3. expose the command -------------------------------------------------
say "-- wiring up commands in $BIN_DST"
mkdir -p "$BIN_DST"
chmod +x "$SRC"/bin/xahau-hooks

# Ours to manage? Missing, our symlink, or our wrapper (marker line).
ours() { # $1 = dst, $2 = src
    local dst="$1" src="$2"
    [ -e "$dst" ] || [ -L "$dst" ] || return 0
    if [ -L "$dst" ]; then
        [ "$(readlink "$dst")" = "$src" ] && return 0 || return 1
    fi
    head -n 2 "$dst" 2>/dev/null | grep -qF "$MARKER" && return 0
    return 1
}

src="$SRC/bin/xahau-hooks"
dst="$BIN_DST/xahau-hooks"
if ! ours "$dst" "$src"; then
    if [ -L "$dst" ]; then
        say "   SKIP $dst is a symlink to $(readlink "$dst") — left untouched"
    else
        say "   SKIP $dst exists as a real file (not ours) — left untouched"
    fi
else
    ln -sf "$src" "$dst"
    say "   LINK $dst -> $src"
fi
case ":$PATH:" in
    *":$BIN_DST:"*) say "   ok: $BIN_DST is on your PATH" ;;
    *) say "   NOTE: $BIN_DST is not on your PATH yet."
       say "   Add this line to your shell profile (~/.bashrc, ~/.zshrc):"
       say "       export PATH=\"\$HOME/.local/bin:\$PATH\"" ;;
esac

# ---- 4. self-check ----------------------------------------------------------
say ""
say "-- self-check: running test suite"
for t in "$SRC"/tests/test_*.py; do
    name="$(basename "$t")"
    if python3 "$t" >/tmp/xahau-hooks-install-test.log 2>&1; then
        say "   PASS $name"
        PASS=$((PASS + 1))
    else
        say "   FAIL $name (last lines):"
        tail -5 /tmp/xahau-hooks-install-test.log | sed 's/^/        /'
        FAIL=$((FAIL + 1))
    fi
done

say ""
[ "$FAIL" -gt 0 ] && die "self-check: $PASS passed, $FAIL failed. Do not use this install until it is green."
say "self-check: all $PASS suites passed."
say ""
say "Installed. Next steps:"
say "  1. xahau-hooks inspect rRLPRi86xXjq8QmuvcpUfN6dg3etmCNHT   # a real hooked account, read-only"
say "  2. cd tools && npm install                                 # enable build + testnet installs"
say "  3. See QUICKSTART.md to scaffold and build your first hook."
say "Or tell your agent: 'inspect the hooks on this Xahau account'"
