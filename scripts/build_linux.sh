#!/usr/bin/env bash
# Build ds-tool Linux CLI binary using PyInstaller.
#
# Usage:
#   ./scripts/build_linux.sh
#
# Prerequisites:
#   pip install -e ".[dev]"
#
# Output:
#   dist/ds-tool/ds-tool
#
# IMPORTANT: The binary is linked against the build host's glibc.
# Build on the oldest target OS for maximum portability.
# Example: Ubuntu 20.04 (glibc 2.31)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_ROOT"

echo "=== ds-tool Linux Build ==="

# 1. Check Python
echo ""
echo "[1/5] Checking Python..."
python3 --version

# 2. Check PyInstaller
echo ""
echo "[2/5] Checking PyInstaller..."
if ! python3 -c "import PyInstaller" 2>/dev/null; then
    echo "  PyInstaller not found. Installing..."
    pip install pyinstaller
fi
python3 -c "import PyInstaller; print(f'  PyInstaller {PyInstaller.__version__}')"

# 3. Show glibc version (portability reference)
echo ""
echo "[3/5] System info..."
echo "  OS: $(uname -s -r -m)"
if command -v ldd &>/dev/null; then
    GLIBC_VER=$(ldd --version 2>&1 | head -1 | grep -oP '[\d.]+$' || echo "unknown")
    echo "  glibc: $GLIBC_VER"
    echo "  NOTE: Binary will require glibc >= $GLIBC_VER on target systems"
fi

# 4. Build
echo ""
echo "[4/5] Building with PyInstaller..."
pyinstaller ds_tool_linux.spec --noconfirm --clean

# 5. Verify
echo ""
echo "[5/5] Verifying build..."
BINARY="$PROJECT_ROOT/dist/ds-tool/ds-tool"
if [ -f "$BINARY" ]; then
    SIZE=$(du -sh "$BINARY" | cut -f1)
    echo "  OK: $BINARY ($SIZE)"
    echo ""
    echo "  Smoke test:"
    "$BINARY" --help
    echo ""
    echo "=== Build complete ==="
    echo "Run:  dist/ds-tool/ds-tool run --input <dir> --output <dir>"
else
    echo "  ERROR: Binary not found at $BINARY"
    exit 1
fi
