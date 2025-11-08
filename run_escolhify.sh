#!/bin/bash

# Escolhify - Easy Launch Script for Linux
echo -e "\033[0;32mStarting Escolhify with Google Gemini...\033[0m"

# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Change to project directory
cd "$SCRIPT_DIR"

# Run chainlit using the local Python environment
"$SCRIPT_DIR/.venv/bin/python" -m chainlit run app.py

# Keep the terminal open
echo "Press Enter to exit..."
read