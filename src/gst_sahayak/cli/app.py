"""Command-line entry point.  Run `gst-sahayak start`."""

import typer
from pydantic import ValidationError

from gst_sahayak.cli import ui
from gst_sahayak.core.config import get_settings
from gst_sahayak.core.exceptions import GSTSahayakError
from gst_sahayak.core.logging import configure_logging
from gst_sahayak.db.migrate import upgrade_to_head
from gst_sahayak.db.session import make_engine, session_scope
from gst_sahayak.domain.case import NewCase
from gst_sahayak.legal.master import LegalMaster, LegalMasterError
from gst_sahayak.services.case_service import CaseService
from gst_sahayak.services.folder_inventory import clean_path_input
from gst_sahayak.workflow.intake import IntakeWorkflow

app = typer.Typer(
    name="gst-sahayak",
    help="GST Sahayak - GST officer workflow automation (scrutiny).",
    add_completion=False,
)


def _bootstrap():
    settings = get_settings()
    settings.ensure_dirs()
    configure_logging(settings.logs_dir, settings.log_level)
    engine = make_engine(settings)
    upgrade_to_head(engine)
    return settings, engine


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context) -> None:
    """Running with no sub-command starts a new case."""
    if ctx.invoked_subcommand is None:
        start()


@app.command()
def start() -> None:
    """Start a new case: select type, enter details, see checklist, give folder."""
    settings, engine = _bootstrap()
    ui.banner()
    try:
        case_type = ui.choose_case_type()
        details = ui.collect_case_details()
        data = NewCase(case_type=case_type, **details)
    except ValidationError as exc:  # defensive: prompts already validate each field
        ui.error(str(exc))
        raise typer.Exit(1) from exc

    try:
        with session_scope(engine) as session:
            workflow = IntakeWorkflow(session, settings)
            case, requirements = workflow.open_case(data)
            ui.show_case(case)
            ui.show_checklist(requirements)

            while True:
                raw = ui.ask_folder()
                if not raw:
                    ui.console.print(
                        f"Saved. Add documents later with: "
                        f"[bold]gst-sahayak attach {case.case_ref} <folder>[/bold]"
                    )
                    return
                try:
                    inventory = workflow.submit_folder(case.case_ref, clean_path_input(raw))
                except GSTSahayakError as exc:
                    ui.error(str(exc))
                    continue
                ui.show_inventory(inventory)
                report = workflow.validate_documents(case.case_ref)
                ui.show_validation(report)
                if not report.blocking:
                    ui.next_steps(case)
                return
    except GSTSahayakError as exc:
        ui.error(str(exc))
        raise typer.Exit(1) from exc


@app.command()
def attach(case_ref: str, folder: str) -> None:
    """Attach or replace the document folder of an existing case."""
    settings, engine = _bootstrap()
    try:
        with session_scope(engine) as session:
            workflow = IntakeWorkflow(session, settings)
            inventory = workflow.submit_folder(case_ref, clean_path_input(folder))
            ui.show_inventory(inventory)
            ui.show_validation(workflow.validate_documents(case_ref))
    except GSTSahayakError as exc:
        ui.error(str(exc))
        raise typer.Exit(1) from exc


@app.command()
def cases() -> None:
    """List recent cases."""
    settings, engine = _bootstrap()
    with session_scope(engine) as session:
        ui.show_cases(CaseService(session).list_cases())


@app.command()
def show(case_ref: str) -> None:
    """Show one case with its audit trail."""
    settings, engine = _bootstrap()
    try:
        with session_scope(engine) as session:
            svc = CaseService(session)
            ui.show_case_detail(svc.get_case(case_ref), svc.audit_trail(case_ref))
    except GSTSahayakError as exc:
        ui.error(str(exc))
        raise typer.Exit(1) from exc


@app.command()
def validate(case_ref: str) -> None:
    """Re-run document identification and validation for a case."""
    settings, engine = _bootstrap()
    try:
        with session_scope(engine) as session:
            ui.show_validation(IntakeWorkflow(session, settings).validate_documents(case_ref))
    except GSTSahayakError as exc:
        ui.error(str(exc))
        raise typer.Exit(1) from exc


@app.command()
def legal() -> None:
    """Show the encoded legal rules, their sources and verification status."""
    try:
        ui.show_legal(LegalMaster.load())
    except LegalMasterError as exc:
        ui.error(str(exc))
        raise typer.Exit(1) from exc
