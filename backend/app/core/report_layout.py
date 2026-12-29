"""Shared look of the HTML reports: header, cards, bars, tables, colours and page rules.

Every text argument is HTML that the caller has already escaped. These helpers only lay it out.
Levels are "high" (Good), "mid" (Needs attention), "low" (Priority area) and "neutral".
"""

from __future__ import annotations

import html as html_lib
from typing import Any

LEVEL_LABELS = (("high", "Good"), ("mid", "Needs attention"), ("low", "Priority area"))
BADGE_COLORS = {
    "high": ("d1fae5", "065f46", "6ee7b7"),
    "mid": ("fef3c7", "92400e", "fcd34d"),
    "low": ("fee2e2", "991b1b", "fca5a5"),
    "neutral": ("f1f5f9", "475569", "cbd5e1"),
}
BAR_COLORS = {"high": "10b981", "mid": "f59e0b", "low": "ef4444", "neutral": "64748b"}
CARD_COLORS = {
    "high": ("#f0fdf4", "#bbf7d0", "#14532d"),
    "mid": ("#fffbeb", "#fde68a", "#78350f"),
    "low": ("#fef2f2", "#fecaca", "#7f1d1d"),
    "neutral": ("#f8fafc", "#e2e8f0", "#0f172a"),
}

REPORT_CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif;
       background: #f1f5f9; padding: 24px; color: #0f172a; }
.page { max-width: 1100px; margin: 0 auto; background: #fff;
        border: 1px solid #e2e8f0; border-radius: 12px; overflow: hidden; }
.hdr { background: #0b1f3a; color: #fff; padding: 20px 32px; }
.hdr h1 { font-size: 22px; font-weight: 700; margin-bottom: 4px; }
.hdr p { font-size: 13px; opacity: 0.75; margin-top: 4px; }
.section { padding: 18px 32px; border-bottom: 1px solid #e2e8f0; }
.section:last-child { border-bottom: none; }
.section-title { font-size: 16px; font-weight: 700; color: #0f172a; margin-bottom: 4px; }
.section-sub { font-size: 13px; color: #64748b; margin-bottom: 14px; line-height: 1.5; }
.sub-title { font-size: 13px; font-weight: 700; color: #0f172a; margin: 18px 0 8px; }
.panel > .sub-title:first-child { margin-top: 0; }
.intro-box { background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 8px;
             padding: 14px 16px; font-size: 13px; color: #1e3a5f; line-height: 1.6; }
.notes { font-size: 12px; color: #64748b; line-height: 1.6; }
.empty { font-size: 13px; color: #64748b; padding: 8px 0; }
.kpi-grid { display: grid; gap: 10px; }
.meta-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 8px; margin-bottom: 16px; }
.two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 32px; }
.legend { margin-top: 12px; font-size: 12px; color: #475569; }
.legend-item { display: inline-block; margin-right: 18px; }
.legend-dot { display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 6px; }
.cat-block + .cat-block { margin-top: 18px; }
.cat-head { background: #f1f5f9; border-radius: 8px 8px 0 0; padding: 10px 14px; border-bottom: 2px solid #e2e8f0; }
table { width: 100%; border-collapse: collapse; }
th { background: #f8fafc; padding: 9px 12px; text-align: left; font-size: 11px;
     font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em;
     color: #64748b; border-bottom: 1px solid #e2e8f0; }
.data td { padding: 7px 12px; font-size: 13px; line-height: 1.45; vertical-align: top;
           border-bottom: 1px solid #f1f5f9; overflow-wrap: anywhere; }
th.num, .data td.num { text-align: center; white-space: nowrap; }
.bars td { padding: 6px 0; font-size: 13px; line-height: 1.4; vertical-align: middle; }
.bar-label { width: 42%; padding-right: 16px !important; }
.two-col .bar-label { width: 58%; }
.two-col .bar-value { width: 46px; }
.two-col .bar-note { width: 62px; }
.bar-track { height: 8px; border-radius: 4px; background: #e2e8f0; }
.bar-value { width: 84px; text-align: right; font-weight: 700; white-space: nowrap; }
.bar-note { width: 84px; text-align: right; color: #64748b; font-size: 11px !important; white-space: nowrap; }
.ftr { padding: 16px 32px; background: #f8fafc; font-size: 11px; color: #64748b; }
/* Keep cards, rows and short blocks whole across PDF pages, and headings with their content. */
.kpi-grid, .meta-grid, .two-col, .intro-box, .notes, .cat-head, .bars, .ftr, thead, tr { break-inside: avoid; }
.section-title, .section-sub, .sub-title, .cat-head { break-after: avoid; }
.ftr { break-before: avoid; }
@media (max-width: 760px) { .two-col { grid-template-columns: 1fr; }
                            .kpi-grid { grid-template-columns: 1fr 1fr !important; } }
@media print { body { background: #fff; padding: 0; }
               .page { border: none; border-radius: 0; } }
"""

# Additions for reports with grouped or long bar tables. The page ends flush so a full last page adds no blank one.
DETAIL_CSS = """
body { padding-bottom: 0; }
.bars.long { break-inside: auto; }
.bars .group td { padding-top: 14px; font-weight: 700; border-bottom: 1px solid #e2e8f0; }
.bars .group:first-child td { padding-top: 0; }
.bars .group { break-after: avoid; }
.bar-extra { width: 110px; text-align: right; color: #64748b; font-size: 11px !important; white-space: nowrap; }
.small { font-size: 11px; color: #64748b; margin-top: 3px; line-height: 1.45; }
"""


def plural(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def format_number(value: Any, decimals: int = 1) -> str:
    if value is None or value == "":
        return "—"
    try:
        formatted = f"{float(value):.{decimals}f}"
        # Rounding can leave a negative zero (e.g. -0.4 at 0 dp); never render "-0".
        return formatted[1:] if formatted.startswith("-") and float(formatted) == 0 else formatted
    except Exception:
        return html_lib.escape(str(value))


def badge(text: str, level: str) -> str:
    bg, fg, bd = BADGE_COLORS.get(level, BADGE_COLORS["neutral"])
    return (
        f'<span style="display:inline-block;padding:3px 10px;border-radius:4px;'
        f'background:#{bg};color:#{fg};border:1px solid #{bd};'
        f'font-weight:700;font-size:12px;white-space:nowrap">{text}</span>'
    )


def difference(value: Any, reference: Any, decimals: int = 1) -> str:
    """How far `value` sits above or below `reference`, from the figures as printed so the row adds up."""
    if value is None or reference is None:
        return "—"
    gap = round(float(format_number(value, decimals)) - float(format_number(reference, decimals)), decimals)
    if gap == 0:
        return '<span style="color:#475569">Same</span>'
    word, arrow, color = ("above", "▲", "065f46") if gap > 0 else ("below", "▼", "991b1b")
    return f'<span style="color:#{color};font-weight:600">{arrow} {abs(gap):.{decimals}f} {word}</span>'


def section(title: str, sub: str, body: str) -> str:
    return (
        "<div class='section'>\n"
        f"<div class='section-title'>{title}</div>\n"
        f"<div class='section-sub'>{sub}</div>\n"
        f"{body}</div>\n"
    )


def empty(text: str) -> str:
    return f"<p class='empty'>{text}</p>"


def table(headings: list[tuple[str, str]], rows: str) -> str:
    """`headings` are (label, attributes)."""
    return (
        "<table class='data'><thead><tr>" + "".join(f"<th {attributes}>{label}</th>" for label, attributes in headings)
        + f"</tr></thead><tbody>{rows}</tbody></table>"
    )


def bar_row(label: str, percent: float, level: str, value: str, note: str, extra: str = "") -> str:
    """Label, horizontal bar, exact value and note; `extra` appends more cells."""
    width = max(0.0, min(100.0, float(percent)))
    return (
        "<tr>"
        f"<td class='bar-label'>{label}</td>"
        "<td class='bar-cell'><div class='bar-track'>"
        f"<div style='height:8px;border-radius:4px;width:{width:.1f}%;background:#{BAR_COLORS[level]}'></div></div></td>"
        f"<td class='bar-value'>{value}</td>"
        f"<td class='bar-note'>{note}</td>"
        f"{extra}</tr>"
    )


def kpi_card(label: str, value: str, level: str, explanation: str) -> str:
    bg, bd, fg = CARD_COLORS.get(level, CARD_COLORS["neutral"])
    return (
        f'<div style="border-radius:10px;border:1px solid {bd};padding:12px 14px;background:{bg};color:{fg}">'
        f'<div style="font-size:11px;font-weight:700;letter-spacing:0.05em;text-transform:uppercase;margin-bottom:6px;opacity:0.75">{label}</div>'
        f'<div style="font-size:26px;font-weight:700;line-height:1">{value}</div>'
        f'<div style="font-size:11px;margin-top:8px;opacity:0.8;line-height:1.4">{explanation}</div>'
        f'</div>'
    )


def legend(labels: tuple[tuple[str, str], ...] = LEVEL_LABELS) -> str:
    return "<div class='legend'>" + "".join(
        f"<span class='legend-item'><span class='legend-dot' style='background:#{BAR_COLORS[level]}'></span>{label}</span>"
        for level, label in labels
    ) + "</div>"


def kpi_grid(cards: list[str]) -> str:
    return f"<div class='kpi-grid' style='grid-template-columns:repeat({len(cards)},1fr)'>" + "".join(cards) + "</div>"


def fact_grid(facts: list[tuple[str, str]]) -> str:
    """Label/value tiles; facts without a value are left out."""
    return "<div class='meta-grid'>" + "".join(
        f'<div style="padding:8px 12px;background:#f8fafc;border-radius:6px">'
        f'<div style="font-size:10px;font-weight:600;text-transform:uppercase;letter-spacing:0.05em;color:#64748b;margin-bottom:2px">{label}</div>'
        f'<div style="font-size:14px;font-weight:500;color:#0f172a">{value}</div>'
        f'</div>'
        for label, value in facts if value
    ) + "</div>"


def page(*, title: str, heading: str, scope: str, generated_by: str, generated_date: str, sections: list[str],
         footer: str, extra_css: str = "") -> str:
    return (
        "<!doctype html>\n<html lang='en'>\n<head>\n"
        "<meta charset='utf-8' />\n"
        "<meta name='viewport' content='width=device-width,initial-scale=1' />\n"
        f"<title>{title}</title>\n"
        f"<style>{REPORT_CSS}{extra_css}</style>\n"
        "</head>\n<body>\n<div class='page'>\n"

        # Header
        "<div class='hdr'>\n"
        f"<h1>{heading}</h1>\n"
        f"<p>Cable &amp; Wireless Seychelles &middot; {scope}</p>\n"
        f"<p>Generated by {generated_by} &middot; {generated_date}</p>\n"
        "</div>\n"

        + "".join(sections)

        # Footer
        + "<div class='ftr'>"
        f"{footer} &mdash; Cable &amp; Wireless Seychelles &middot; {generated_date} &middot; Confidential"
        "</div>\n"

        "</div>\n</body>\n</html>"
    )
