from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from io import BytesIO

from flask import Blueprint, jsonify, request, send_file
from flask_login import login_required, current_user
from fpdf import FPDF

from ..extensions import db
from ..models import Movement, CaixaAccount, User

bp = Blueprint("reports", __name__)

BASIS_LABELS = {
    "movement_date": "Lançamento",
    "payment_date": "Pagamento",
    "due_date": "Vencimento",
}
STATUS_LABELS = {
    "all": "Geral",
    "pending": "Pendente",
    "settled": "Consolidado",
}
SCOPE_LABELS = {
    "individual": "Unitário (usuário logado)",
    "general": "Geral (todos os usuários)",
}

INK = (15, 27, 45)
MUTED = (100, 116, 139)
BRAND = (31, 122, 92)
GREEN = (21, 128, 93)
AMBER = (180, 83, 9)
DANGER = (220, 38, 38)
LINE = (228, 233, 240)
SOFT = (246, 248, 251)


def _format_brl(value: Decimal | float | None) -> str:
    amount = Decimal(value or 0).quantize(Decimal("0.01"))
    negative = amount < 0
    body = f"{abs(amount):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{'- ' if negative else ''}R$ {body}"


def _parse_date(value: str | None, label: str) -> date:
    if not value:
        raise ValueError("Informe o período (data inicial e data final).")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{label} inválida. Use YYYY-MM-DD.") from exc


def _fetch_movements(*, start: date, end: date, basis: str, status: str, user_id: int | None = None):
    query = (
        db.session.query(Movement, CaixaAccount, User)
        .join(CaixaAccount, Movement.caixa_account_id == CaixaAccount.id)
        .join(User, Movement.user_id == User.id)
    )

    if user_id is not None:
        query = query.filter(Movement.user_id == user_id)

    if basis == "payment_date":
        start_dt = datetime.combine(start, time.min)
        end_dt = datetime.combine(end + timedelta(days=1), time.min)
        query = query.filter(
            Movement.realized_at.isnot(None),
            Movement.realized_at >= start_dt,
            Movement.realized_at < end_dt,
        )
    elif basis == "due_date":
        query = query.filter(Movement.due_date >= start, Movement.due_date <= end)
    else:
        query = query.filter(Movement.movement_date >= start, Movement.movement_date <= end)

    if status == "pending":
        query = query.filter(Movement.is_realized.is_(False))
    elif status == "settled":
        query = query.filter(Movement.is_realized.is_(True))

    if basis == "payment_date":
        query = query.order_by(Movement.realized_at.asc(), Movement.id.asc())
    elif basis == "due_date":
        query = query.order_by(Movement.due_date.asc(), Movement.id.asc())
    else:
        query = query.order_by(Movement.movement_date.asc(), Movement.id.asc())

    return query.all()


def _row_date(movement: Movement, basis: str) -> date | None:
    if basis == "payment_date":
        return movement.realized_at.date() if movement.realized_at else None
    if basis == "due_date":
        return movement.due_date
    return movement.movement_date


class _StatementPDF(FPDF):
    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 5, f"Meu Financeiro - Extrato - Página {self.page_no()}/{{nb}}", align="C")


def _latin(text: str) -> str:
    return str(text or "").encode("latin-1", "replace").decode("latin-1")


def _fit_text(pdf: FPDF, text: str, width: float, style: str, size: float) -> str:
    pdf.set_font("Helvetica", style, size)
    value = _latin(text)
    if pdf.get_string_width(value) <= width - 2:
        return value
    while value and pdf.get_string_width(value + "...") > width - 2:
        value = value[:-1]
    return value + "..."


def build_statement_pdf(rows, *, start: date, end: date, basis: str, status: str, scope_label: str = "") -> bytes:
    total_receitas = sum((m.amount for m, acc, _ in rows if acc.kind == "receita"), Decimal("0"))
    total_despesas = sum((m.amount for m, acc, _ in rows if acc.kind == "despesa"), Decimal("0"))
    saldo = total_receitas - total_despesas

    pdf = _StatementPDF(orientation="P", unit="mm", format="A4")
    pdf.set_margins(10, 10, 10)
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.alias_nb_pages()
    pdf.add_page()

    # Cabeçalho
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(*INK)
    pdf.cell(0, 9, "Meu Financeiro", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(*BRAND)
    pdf.cell(0, 7, "Extrato de movimentações", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)

    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(*MUTED)
    period_txt = f"Período: {start.strftime('%d/%m/%Y')} a {end.strftime('%d/%m/%Y')}"
    pdf.cell(
        0,
        5,
        f"{period_txt}   |   Data considerada: {BASIS_LABELS[basis]}   |   Situação: {STATUS_LABELS[status]}",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    scope_text = _latin(scope_label or SCOPE_LABELS["general"])
    pdf.cell(
        0,
        5,
        f"Escopo: {scope_text}   |   Registros: {len(rows)}",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(4)

    # Resumo
    y = pdf.get_y()
    summary = [
        ("Receitas", _format_brl(total_receitas), GREEN),
        ("Despesas", _format_brl(total_despesas), AMBER),
        ("Saldo (receitas - despesas)", _format_brl(saldo), GREEN if saldo >= 0 else DANGER),
    ]
    for index, (label, value, color) in enumerate(summary):
        x = 10 + index * 65
        pdf.set_fill_color(*SOFT)
        pdf.set_draw_color(*LINE)
        pdf.rect(x, y, 60, 15, style="DF")
        pdf.set_xy(x + 3, y + 2.5)
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(*MUTED)
        pdf.cell(54, 4, label)
        pdf.set_xy(x + 3, y + 7)
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(*color)
        pdf.cell(54, 5, value)
    pdf.set_xy(10, y + 20)

    columns = [
        ("Data", 20, "L"),
        ("Descrição", 55, "L"),
        ("Conta caixa", 38, "L"),
        ("Responsável", 28, "L"),
        ("Situação", 20, "C"),
        ("Valor", 29, "R"),
    ]

    def draw_header() -> None:
        header_y = pdf.get_y()
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_fill_color(*BRAND)
        pdf.set_text_color(255, 255, 255)
        x = 10
        for label, width, align in columns:
            pdf.set_xy(x, header_y)
            pdf.cell(width, 7, label, fill=True, align=align)
            x += width
        pdf.set_xy(10, header_y + 7)

    if not rows:
        draw_header()
        empty_y = pdf.get_y() + 4
        pdf.set_fill_color(*SOFT)
        pdf.set_draw_color(*LINE)
        pdf.rect(10, empty_y, 190, 16, style="DF")
        pdf.set_xy(12, empty_y + 5)
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(*MUTED)
        pdf.cell(186, 6, "Nenhuma movimentação encontrada para os filtros selecionados.")
    else:
        draw_header()
        for index, (movement, account, user) in enumerate(rows):
            if pdf.get_y() + 6.5 > pdf.h - 20:
                pdf.add_page()
                draw_header()
            row_y = pdf.get_y()
            if index % 2 == 1:
                pdf.set_fill_color(248, 250, 252)
                pdf.rect(10, row_y, 190, 6.5, style="F")

            row_date = _row_date(movement, basis)
            values = [
                row_date.strftime("%d/%m/%Y") if row_date else "-",
                movement.description,
                account.name,
                user.name,
                "Realizada" if movement.is_realized else "Em aberto",
                ("+ " if account.kind == "receita" else "- ") + _format_brl(movement.amount),
            ]

            x = 10
            for (label, width, align), raw in zip(columns, values):
                if label == "Valor":
                    style, size, color = "B", 8, (GREEN if account.kind == "receita" else AMBER)
                elif label == "Situação":
                    style, size, color = "", 8, (GREEN if movement.is_realized else MUTED)
                else:
                    style, size, color = "", 8, INK
                text = _fit_text(pdf, raw, width, style, size)
                pdf.set_text_color(*color)
                pdf.set_xy(x, row_y)
                pdf.cell(width, 6.5, text, align=align)
                x += width

            pdf.set_draw_color(238, 242, 246)
            pdf.line(10, row_y + 6.5, 200, row_y + 6.5)
            pdf.set_xy(10, row_y + 6.5)

    return bytes(pdf.output())


@bp.get("/statement.pdf")
@login_required
def statement_pdf():
    basis = (request.args.get("basis") or "due_date").strip()
    status = (request.args.get("status") or "all").strip()
    scope = (request.args.get("scope") or "general").strip()
    if basis not in BASIS_LABELS:
        return jsonify({"error": "Data considerada inválida."}), 400
    if status not in STATUS_LABELS:
        return jsonify({"error": "Situação inválida."}), 400
    if scope not in SCOPE_LABELS:
        return jsonify({"error": "Escopo inválido."}), 400

    try:
        start = _parse_date(request.args.get("start"), "Data inicial")
        end = _parse_date(request.args.get("end"), "Data final")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    if start > end:
        return jsonify({"error": "A data inicial deve ser anterior ou igual à data final."}), 400

    if scope == "individual":
        user_id: int | None = current_user.id
        scope_label = f"Unitário ({current_user.name})"
    else:
        user_id = None
        scope_label = SCOPE_LABELS["general"]

    rows = _fetch_movements(start=start, end=end, basis=basis, status=status, user_id=user_id)
    pdf_bytes = build_statement_pdf(rows, start=start, end=end, basis=basis, status=status, scope_label=scope_label)
    filename = f"extrato-{start.strftime('%Y%m%d')}-{end.strftime('%Y%m%d')}.pdf"
    return send_file(
        BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename,
    )
