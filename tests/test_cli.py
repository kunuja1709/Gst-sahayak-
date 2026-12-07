from typer.testing import CliRunner

from gst_sahayak.cli.app import app
from tests.conftest import VALID_GSTIN

runner = CliRunner()
NAME = "TEST TRADERS PRIVATE LIMITED"


def _inputs(folder: str) -> str:
    return "\n".join([
        "2",                    # Audit -> not available, re-prompt
        "1",                    # Scrutiny
        "BADGSTIN",             # rejected, re-prompt
        VALID_GSTIN, NAME,
        "",                     # trade name skipped
        "2022-24",              # invalid FY, re-prompt
        "2022-23", "Officer A",
        folder,
    ]) + "\n"


def test_start_happy_path_runs_validation(docs_folder):
    result = runner.invoke(app, ["start"], input=_inputs(str(docs_folder)))
    assert result.exit_code == 0, result.output
    assert "not available yet" in result.output
    assert "SCR-202223-0001" in result.output
    assert "Document checklist status" in result.output
    assert "Documents validated" in result.output
    assert "Stage 2 complete" in result.output


def test_missing_required_document_blocks_and_validate_can_be_rerun(docs_folder):
    (docs_folder / "GSTR3B.pdf").unlink()
    result = runner.invoke(app, ["start"], input=_inputs(str(docs_folder)))
    assert result.exit_code == 0
    assert "Errors must be fixed" in result.output and "DOCUMENT_MISSING" in result.output

    from tests.helpers import make_pdf, pdf_header
    make_pdf(docs_folder / "GSTR3B.pdf", pdf_header("GSTR-3B"))
    result = runner.invoke(app, ["validate", "SCR-202223-0001"])
    assert result.exit_code == 0 and "Documents validated" in result.output


def test_skip_folder_then_attach_and_show(docs_folder):
    user_input = "\n".join(["1", VALID_GSTIN, NAME, "", "2022-23", "Officer A", ""]) + "\n"
    result = runner.invoke(app, ["start"], input=user_input)
    assert result.exit_code == 0
    assert "gst-sahayak attach SCR-202223-0001" in result.output.replace("\n", "")

    result = runner.invoke(app, ["attach", "SCR-202223-0001", f'"{docs_folder}"'])
    assert result.exit_code == 0, result.output
    assert "Document checklist status" in result.output

    result = runner.invoke(app, ["show", "SCR-202223-0001"])
    assert "FOLDER_ATTACHED" in result.output and "DOCUMENTS_VALIDATED" in result.output

    result = runner.invoke(app, ["cases"])
    assert "SCR-202223-0001" in result.output


def test_show_unknown_case_returns_error():
    result = runner.invoke(app, ["show", "SCR-000000-0001"])
    assert result.exit_code == 1
    assert "No case found" in result.output


def test_legal_command_lists_rules_and_open_questions():
    result = runner.invoke(app, ["legal"])
    assert result.exit_code == 0, result.output
    assert "INT_50_1_RATE" in result.output and "needs confirmation" in result.output
    assert "Open legal questions" in result.output
