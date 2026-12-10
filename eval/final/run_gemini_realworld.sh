#!/bin/bash
set -e
cd "$(dirname "$0")"
source ../.venv/bin/activate

# Ensure GOOGLE_API_KEY is set in environment before running
if [ -z "$GOOGLE_API_KEY" ]; then
    echo "ERROR: GOOGLE_API_KEY environment variable is not set."
    exit 1
fi


python3 generate_and_eval_realworld_gemini.py
