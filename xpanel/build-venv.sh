#!/bin/bash
# Create the XPanel virtual environment (Linux) and install dependencies:
#   xpanel/requirements.txt (PySide6==6.6.3.1, numpy, pyqtgraph, PyOpenGL, lz4) and the Python
#   client library (pip install -e python), limited by xpanel/constraints.txt.
# Needs: sudo apt install python3 python3-venv python3-pip
# Usage: ./xpanel/build-venv.sh
set -e
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VENV_DIR="${SCRIPT_DIR}/venv"
APT_HINT="sudo apt install python3 python3-venv python3-pip"
echo "=========================================="
echo " Create XPanel virtual environment (venv)"
echo "=========================================="
PYTHON=$(command -v python3 || true)
if [ -z "$PYTHON" ]; then
    echo "ERROR: python3 not found. Install it with:"
    echo "    ${APT_HINT}"
    exit 1
fi
echo "Python: $PYTHON ($($PYTHON --version))"
# On Ubuntu / Debian, "python3 -m venv" needs the package python3-venv (it provides ensurepip).
if ! "$PYTHON" -c 'import venv, ensurepip' >/dev/null 2>&1; then
    echo "ERROR: the Python modules venv / ensurepip are missing. Install them with:"
    echo "    ${APT_HINT}"
    exit 1
fi
if [ -d "$VENV_DIR" ]; then
    if [ ! -x "${VENV_DIR}/bin/pip" ]; then
        # left over from an earlier run that failed half way: there is nothing to keep
        echo "The existing virtual environment is incomplete (no bin/pip), removing it: $VENV_DIR"
        rm -rf "$VENV_DIR"
    else
        echo "Virtual environment already exists: $VENV_DIR"
        confirm=""
        if [ -t 0 ]; then
            read -r -p "Delete and rebuild? [y/N] " confirm || confirm=""
        else
            echo "No terminal to ask on, answering N."
        fi
        if [ "$confirm" = "y" ] || [ "$confirm" = "Y" ]; then
            rm -rf "$VENV_DIR"
        else
            echo "Skip creation, only update dependencies..."
        fi
    fi
fi
if [ ! -d "$VENV_DIR" ]; then
    echo "Creating virtual environment..."
    if ! "$PYTHON" -m venv "$VENV_DIR" || [ ! -x "${VENV_DIR}/bin/pip" ]; then
        rm -rf "$VENV_DIR"   # do not leave a half-made environment behind
        echo "ERROR: could not create the virtual environment. Install the packages and run again:"
        echo "    ${APT_HINT}"
        exit 1
    fi
fi
echo "Installing dependencies..."
"${VENV_DIR}/bin/pip" install --upgrade pip -q
"${VENV_DIR}/bin/pip" install -r "${SCRIPT_DIR}/requirements.txt" -c "${SCRIPT_DIR}/constraints.txt"
"${VENV_DIR}/bin/pip" install -c "${SCRIPT_DIR}/constraints.txt" -e "${REPO_ROOT}/python[dev]"
echo "Generating Protobuf files..."
"${VENV_DIR}/bin/python" "${REPO_ROOT}/python/src/generate_proto.py"
echo ""
echo "=========================================="
echo " Done!"
echo " Activate: source \"${VENV_DIR}/bin/activate\""
echo " Run: python \"${SCRIPT_DIR}/main.py\""
echo " Note: the Qt xcb plugin needs libxcb-cursor0 and other system libraries, see xpanel/README.md"
echo "=========================================="
