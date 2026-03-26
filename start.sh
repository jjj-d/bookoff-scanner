#!/bin/bash
cd "$(dirname "$0")"
exec .venv/bin/uvicorn backend.main:app --reload --port 8000 --host 0.0.0.0
