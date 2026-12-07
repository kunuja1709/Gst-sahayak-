# GST Sahayak (Stage 3)

Terminal-based GST officer workflow automation.
Stage 1: case intake, checklist, folder capture, audit trail.
Stage 2: content-based document identification, validation, Excel extraction, Alembic migrations.
Stage 3: versioned Legal Master (interest, due dates, Section 16/17(5) rules) with sources and verification status.

## Setup (Windows, from the project root)
    python -m venv .venv
    .venv\Scripts\activate
    pip install -e ".[dev]"

## Run
    gst-sahayak start
    gst-sahayak validate SCR-202223-0001     (re-check after fixing files)
    gst-sahayak legal                        (rules, sources, what is verified / still open)
    gst-sahayak cases
    gst-sahayak show SCR-202223-0001
    gst-sahayak attach SCR-202223-0001 "F:\GSTSahayak\Documents"

## Output per case (data\cases\<case_ref>\)
    validation_report.json      every finding, per document
    extracted\*.csv             normalised tables (money kept exact, source row numbers kept in _row)

## Test
    pytest
    ruff check src tests
