"""Terminal presentation and prompting. No business logic lives here."""

from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from gst_sahayak import __version__
from gst_sahayak.db.models import AuditEvent, Case
from gst_sahayak.domain.checklist import CASE_TYPE_REGISTRY, DocumentRequirement
from gst_sahayak.domain.enums import CaseType, Necessity, Severity
from gst_sahayak.domain.validators import (
    validate_financial_year,
    validate_gstin,
    validate_non_empty,
)
from gst_sahayak.services.document_service import IngestionReport
from gst_sahayak.services.folder_inventory import FolderInventory

console = Console()
T = TypeVar("T")


def banner() -> None:
    console.print(
        Panel.fit(
            f"[bold]GST SAHAYAK[/bold]  v{__version__}\n"
            "GST Officer Workflow Automation - Scrutiny",
            border_style="cyan",
        )
    )


def _ask(label: str, validator: Callable[[str], T]) -> T:
    while True:
        raw = typer.prompt(label)
        try:
            return validator(raw)
        except ValueError as exc:
            console.print(f"[red]  {exc}[/red]")


def choose_case_type() -> CaseType:
    table = Table(title="Select case type", show_lines=False)
    table.add_column("#", justify="right")
    table.add_column("Case type")
    table.add_column("Status")
    ordered = list(CASE_TYPE_REGISTRY.values())
    for i, spec in enumerate(ordered, start=1):
        status = "[green]Available[/green]" if spec.enabled else f"[dim]{spec.disabled_reason}[/dim]"
        table.add_row(str(i), spec.label, status)
    console.print(table)

    while True:
        choice = typer.prompt("Enter number", type=int)
        if not 1 <= choice <= len(ordered):
            console.print("[red]  Please enter a number from the list.[/red]")
            continue
        spec = ordered[choice - 1]
        if not spec.enabled:
            console.print(f"[yellow]  {spec.label} is not available yet.[/yellow]")
            continue
        return spec.case_type


def collect_case_details() -> dict:
    console.print("\n[bold]Taxpayer & case details[/bold]")
    return {
        "gstin": _ask("GSTIN of taxpayer", validate_gstin),
        "legal_name": _ask("Legal name", lambda v: validate_non_empty(v, "Legal name")),
        "trade_name": typer.prompt("Trade name (press Enter to skip)", default="",
                                   show_default=False).strip() or None,
        "financial_year": _ask("Financial year (e.g. 2022-23)", validate_financial_year),
        "officer_name": _ask("Your name (officer)",
                             lambda v: validate_non_empty(v, "Officer name", 100)),
    }


def show_case(case: Case) -> None:
    console.print(
        Panel(
            f"[bold]{case.case_ref}[/bold]\n{case.legal_name}\n"
            f"GSTIN {case.gstin} | FY {case.financial_year} | Officer: {case.officer_name}",
            title="Case created", border_style="green",
        )
    )


_STYLE = {Necessity.REQUIRED: "red", Necessity.IF_APPLICABLE: "yellow", Necessity.OPTIONAL: "dim"}


def show_checklist(requirements: tuple[DocumentRequirement, ...]) -> None:
    table = Table(title="Documents required for this case", show_lines=True)
    for col in ("#", "Document", "Obtain from", "Need", "Formats", "Notes"):
        table.add_column(col)
    for i, r in enumerate(requirements, start=1):
        table.add_row(
            str(i), r.title, r.source.value,
            f"[{_STYLE[r.necessity]}]{r.necessity.value}[/{_STYLE[r.necessity]}]",
            ", ".join(r.formats), r.notes,
        )
    console.print(table)
    console.print(
        "Download the documents, save them together in [bold]one folder[/bold], "
        "and enter that folder's path below."
    )


def ask_folder() -> str:
    return typer.prompt("Folder path (press Enter to do this later)", default="",
                        show_default=False).strip()


def show_inventory(inv: FolderInventory) -> None:
    table = Table(title=f"Files found in {inv.folder}")
    table.add_column("File")
    table.add_column("Type")
    for p in inv.supported:
        table.add_row(p.name, p.suffix.lower())
    console.print(table)
    if inv.ignored:
        console.print(f"[dim]{len(inv.ignored)} unsupported file(s) will be ignored.[/dim]")


def show_cases(cases: list[Case]) -> None:
    table = Table(title="Cases")
    for col in ("Reference", "Type", "Taxpayer", "FY", "Status", "Officer"):
        table.add_column(col, no_wrap=col in {"Reference", "Type", "FY", "Status"})
    for c in cases:
        table.add_row(c.case_ref, c.case_type.value, c.legal_name, c.financial_year,
                      c.status.value, c.officer_name)
    console.print(table)


def show_case_detail(case: Case, events: list[AuditEvent]) -> None:
    show_case(case)
    console.print(f"Status: [bold]{case.status.value}[/bold]   Folder: {case.folder_path or '-'}")
    table = Table(title="Audit trail")
    for col in ("Time (UTC)", "Event", "By"):
        table.add_column(col)
    for e in events:
        table.add_row(e.created_at.strftime("%Y-%m-%d %H:%M:%S"), e.event_type, e.actor)
    console.print(table)


def error(message: str) -> None:
    console.print(f"[bold red]Error:[/bold red] {message}")


_STATE = {"ok": "[green]OK[/green]", "warnings": "[yellow]OK with warnings[/yellow]",
          "invalid": "[red]Has errors[/red]", "missing": "[red]Missing[/red]",
          "duplicate": "[yellow]Duplicate files[/yellow]"}
_SEV = {Severity.ERROR: "[red]ERROR[/red]", Severity.WARNING: "[yellow]WARNING[/yellow]",
        Severity.INFO: "[dim]info[/dim]"}


def show_validation(report: IngestionReport, max_issues: int = 40) -> None:
    table = Table(title="Document checklist status", show_lines=True)
    for col in ("Document", "Need", "Status", "File(s)"):
        table.add_column(col)
    for c in report.coverage:
        miss = c.state == "missing"
        status = _STATE[c.state]
        if miss and c.requirement.necessity is not Necessity.REQUIRED:
            status = "[dim]Not provided[/dim]"
        table.add_row(c.requirement.title, c.requirement.necessity.value, status,
                      "\n".join(c.files) or "-")
    console.print(table)

    issues = [(src, i) for src, i in report.all_issues() if i.severity is not Severity.INFO]
    info_count = len(report.all_issues()) - len(issues)
    if issues:
        t = Table(title="Findings", show_lines=True)
        for col in ("Level", "Source", "Code", "Message"):
            t.add_column(col)
        for src, i in issues[:max_issues]:
            msg = i.message + (f"\n[dim]{i.location}[/dim]" if i.location else "")
            t.add_row(_SEV[i.severity], src, i.code, msg)
        console.print(t)
        if len(issues) > max_issues:
            console.print(f"[dim]{len(issues) - max_issues} more in the report file.[/dim]")
    console.print(f"[dim]{info_count} informational note(s). Full report: {report.report_path}[/dim]")
    if report.blocking:
        console.print(Panel("[bold red]Errors must be fixed before processing.[/bold red]\n"
                            "Correct the files, then run: [bold]gst-sahayak validate "
                            f"{report.case_ref}[/bold]", border_style="red"))
    else:
        console.print(Panel("[bold green]Documents validated.[/bold green] Warnings are recorded for "
                            "officer review.", border_style="green"))


def next_steps(case: Case) -> None:
    console.print(
        Panel(
            "Stage 2 complete: documents identified, validated and extracted.\n"
            "Next: the 10 scrutiny processes, working paper, officer review, draft notices.",
            title=case.case_ref, border_style="cyan",
        )
    )


def path_or_none(raw: str) -> Path | None:
    return Path(raw) if raw else None


_VERIFY_STYLE = {"verified_primary": "[green]verified (official)[/green]",
                 "verified_secondary": "[yellow]verified (secondary)[/yellow]",
                 "needs_confirmation": "[red]needs confirmation[/red]"}


def show_legal(master) -> None:
    summary = master.verification_summary()
    console.print(Panel(
        f"Legal Master covers financial years from 2022-23.\n"
        f"{summary['verified_primary']} rule(s) verified from official documents, "
        f"{summary['verified_secondary']} from secondary sources, "
        f"[red]{summary['needs_confirmation']} need confirmation[/red]; "
        f"{len(master.pending)} open question(s) listed below.",
        title="Legal Master", border_style="cyan"))
    table = Table(title="Encoded rules", show_lines=False)
    for col in ("Rule", "Provision", "From", "Status"):
        table.add_column(col)
    for rule in master.all_rules():
        table.add_row(rule.id, rule.provision, str(rule.effective_from),
                      _VERIFY_STYLE[rule.provenance.verification.value])
    for ext in master.extensions:
        table.add_row(ext.id, f"Due-date extension {ext.tax_period:%b %Y}", str(ext.tax_period),
                      _VERIFY_STYLE[ext.provenance.verification.value])
    console.print(table)
    pending = Table(title="Open legal questions (not treated as settled)", show_lines=True)
    for col in ("Topic", "Question"):
        pending.add_column(col)
    for item in master.pending:
        pending.add_row(item.topic, item.question)
    console.print(pending)
