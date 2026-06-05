#!/usr/bin/env python3
"""Prints all migration SQL files in order for manual execution in Supabase SQL Editor."""
import os
import sys
from pathlib import Path

migrations_dir = Path(__file__).parent.parent / "migrations"
sql_files = sorted(migrations_dir.glob("*.sql"))

if not sql_files:
    print("No migration files found in migrations/")
    sys.exit(1)

for sql_file in sql_files:
    print(f"\n{'='*60}")
    print(f"MIGRATION: {sql_file.name}")
    print(f"{'='*60}")
    print(sql_file.read_text())
