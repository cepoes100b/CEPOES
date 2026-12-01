#!/usr/bin/env python3
"""Normaliza la capa publica y deja contenido util sin depender de JavaScript."""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import math
import re
import shutil
import unicodedata
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from zoneinfo import ZoneInfo
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
THEME_COLOR = "#16232F"
ARCHITECTURE_CSS = "/assets/arquitectura.css"
SITE_FONTS_URL = (
    "https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700;800"
    "&family=Inter:wght@400;500;600;700&display=swap"
)


def ensure_site_fonts(source: str) -> str:
    """Load the font families used by the shared shell, also on new reports."""
    links = re.findall(r'<link\b[^>]*>', source, flags=re.I)
    if not any(re.search(r'href=["\']/assets/site\.css(?:\?[^"\']*)?["\']', tag, re.I) for tag in links):
        return source
    font_links = [html.unescape(tag) for tag in links
                  if 'fonts.googleapis.com/css' in tag and re.search(r'rel=["\']stylesheet["\']', tag, re.I)]
    if all(any(re.search(r'family=' + family + r'(?:[:&"\'])', tag) for tag in font_links)
           for family in ('Inter', 'Poppins')):
        return source
    additions = []
    for host in ('https://fonts.googleapis.com', 'https://fonts.gstatic.com'):
        if not any(re.search(r'href=["\']' + re.escape(host) + r'/?["\']', tag) for tag in links):
            cross = ' crossorigin' if host.endswith('gstatic.com') else ''
            additions.append(f'<link rel="preconnect" href="{host}"{cross}>')
    additions.append(f'<link rel="stylesheet" href="{html.escape(SITE_FONTS_URL, quote=True)}">')
    return re.sub(r'</head\s*>', lambda match: ''.join(additions) + match[0], source, count=1, flags=re.I)


@lru_cache(maxsize=512)
def css_revision(path: Path) -> str:
    """El contenido, y no un contador manual, define la versión pública del CSS."""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def version_local_stylesheets(source: str, site: Path) -> str:
    def replace(match: re.Match[str]) -> str:
        asset = site / match.group(2).lstrip("/")
        if not asset.is_file():
            return match.group(0)
        return f"{match.group(1)}{match.group(2)}?v={css_revision(asset)}{match.group(3)}"

    return re.sub(
        r'(<link\b[^>]*\bhref=["\'])(/assets/[\w./-]+\.css)(?:\?[^"\']*)?(["\'][^>]*>)',
        replace,
        source,
        flags=re.I,
    )


TOPICS = [
    ("vivienda-y-habitat", "Vivienda y hábitat"),
    ("salud-y-cuidados", "Salud y cuidados"),
    ("educacion-e-infancias", "Educación"),
    ("trabajo-e-ingresos", "Trabajo e ingresos"),
    ("precios-y-consumo", "Precios y consumo"),
    ("produccion-y-comercio", "Producción y comercio"),
    ("presupuesto-y-estado", "Presupuesto y Estado"),
    ("ambiente-y-movilidad", "Ambiente y movilidad"),
    ("seguridad-y-derechos", "Seguridad y derechos"),
]


def load_json(name: str) -> dict:
    with (ROOT / name).open(encoding="utf-8") as fh:
        return json.load(fh)


def active_for(path: Path, site: Path) -> str:
    rel = "/" + path.relative_to(site).as_posix()
    if rel.endswith("index.html"):
        rel = rel[: -len("index.html")]
    if rel.startswith("/lo-nuevo/"):
        return "new"
    for section in ("observatorio", "balance", "presupuesto", "territorio", "educacion", "salud", "legislatura", "publicaciones", "propuestas", "prensa", "cepoes"):
        if rel.startswith(f"/{section}/"):
            return section
    return ""


def nav(active: str) -> str:
    items = [
        ("observatorio", "/observatorio/", "Observatorio"),
        ("balance", "/balance/", "Balance"),
        ("presupuesto", "/presupuesto/", "Presupuesto"),
        ("territorio", "/territorio/", "Territorio"),
        ("educacion", "/educacion/", "Educación"),
        ("salud", "/salud/", "Salud"),
        ("legislatura", "/legislatura/", "Legislatura"),
        ("publicaciones", "/publicaciones/", "Publicaciones"),
        ("propuestas", "/propuestas/", "Propuestas"),
        ("prensa", "/prensa/", "Prensa"),
        ("new", "/lo-nuevo/", "Lo nuevo"),
        ("cepoes", "/cepoes/", "CEPOES"),
    ]
    links = "".join(
        f'<a class="{" ".join(filter(None, ["nav-new" if key == "new" else "", "active" if key == active else ""]))}" href="{url}">{label}</a>'
        if key == "new" or key == active else f'<a href="{url}">{label}</a>'
        for key, url, label in items
    )
    return (
        '<nav class="site-nav"><div class="wrap nav-in">'
        '<a class="brand" href="/"><span class="logo">CEP<b>OES</b></span>'
        '<span class="brand-sep"></span><span class="brand-sub"><small>Centro de estudios de</small>'
        '<strong>SOMOS 100 BARRIOS</strong></span></a>'
        f'<div class="nav-links">{links}'
        '<a class="nav-cta" href="/territorio/equipamientos/">Qué hay en tu barrio →</a></div>'
        '<button aria-label="Buscar en CEPOES" class="search-btn" data-search-open title="Buscar en CEPOES">'
        '<svg aria-hidden="true" viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"></circle>'
        '<path d="m16 16 4 4"></path></svg></button>'
        '<button aria-label="Cambiar tema" class="theme-btn" data-theme-toggle>◐</button>'
        '<button aria-label="Abrir menú" class="menu-btn" data-menu-toggle>☰</button>'
        '</div></nav>'
    )


SEARCH = (
    '<dialog aria-labelledby="site-search-title" class="search-modal" id="site-search"><div class="search-shell">'
    '<div class="search-head"><div><span class="eyebrow">CEPOES</span><strong id="site-search-title">Buscar en el sitio</strong></div>'
    '<button aria-label="Cerrar búsqueda" class="search-close" data-search-close type="button">×</button></div>'
    '<label class="search-field"><svg aria-hidden="true" viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"></circle>'
    '<path d="m16 16 4 4"></path></svg><input aria-label="Buscar en CEPOES" autofocus autocomplete="off" id="site-search-input" '
    'placeholder="Indicadores, comunas, expedientes, publicaciones, propuestas…" type="search"></label>'
    '<div class="search-filters" id="site-search-filters">'
    '<button class="chip active" data-search-filter="Todo">Todo</button>'
    '<button class="chip" data-search-filter="Datos">Datos</button>'
    '<button class="chip" data-search-filter="Balance">Balance</button>'
    '<button class="chip" data-search-filter="Publicaciones">Publicaciones</button>'
    '<button class="chip" data-search-filter="Territorio">Territorio</button>'
    '<button class="chip" data-search-filter="Propuestas">Propuestas</button>'
    '<button class="chip" data-search-filter="Legislatura">Legislatura</button>'
    '<a class="chip" href="/temas/">Explorar temas</a></div>'
    '<div aria-live="polite" aria-atomic="false" class="search-results" id="site-search-results"><p class="search-empty">Escribí al menos dos caracteres para buscar.</p>'
    '</div></div></dialog>'
)


FOOTER = (
    '<footer class="footer"><div class="wrap"><div class="footer-grid"><div class="footer-about">'
    '<a class="logo" href="/">CEP<b>OES</b></a><p>Datos, investigación y propuestas para CABA, desde los barrios.</p>'
    '<strong class="footer-100">SOMOS 100 BARRIOS</strong></div><div class="footer-links"><h5>Explorar</h5><ul>'
    '<li><a href="/observatorio/">Observatorio</a></li><li><a href="/balance/">Balance</a></li>'
    '<li><a href="/presupuesto/">Presupuesto</a></li><li><a href="/educacion/">Educación</a></li><li><a href="/salud/">Salud</a></li>'
    '<li><a href="/territorio/">Territorio</a></li><li><a href="/territorio/equipamientos/">Qué hay en tu barrio</a></li>'
    '<li><a href="/legislatura/">Legislatura</a></li><li><a href="/publicaciones/">Publicaciones</a></li>'
    '<li><a href="/propuestas/">Propuestas</a></li><li><a href="/prensa/">Prensa</a></li>'
    '<li><a href="/lo-nuevo/">Lo nuevo</a></li>'
    '<li><a href="/temas/">Explorar por tema</a></li></ul></div>'
    '<div class="footer-links"><h5>CEPOES</h5><ul><li><a href="/cepoes/">Quiénes somos</a></li>'
    '<li><a href="/cepoes/metodologia/">Metodología y fuentes</a></li>'
    '<li><a href="mailto:contacto@cepoes.org">contacto@cepoes.org</a></li>'
    '<li><a href="https://somos100barrios.com.ar/" rel="noopener" target="_blank">Somos 100 Barrios ↗</a></li>'
    '</ul></div></div><div class="footer-copy"><span>© 2026 CEPOES · Somos 100 Barrios</span>'
    '<span>Datos: IDECBA · INDEC · BA Data · Legislatura CABA · Elaboración propia</span></div></div></footer>'
)


def active_link(rel: str, href: str) -> str:
    path = "/" + rel.lstrip("/").removesuffix("index.html")
    active = path == href or ("#" not in href and href not in {"/territorio/", "/presupuesto/"} and path.startswith(href))
    return ' class="active"' if active else ""


def territory_subnav(rel: str) -> str:
    explore = [
        ("/territorio/#comunas", "Comunas"),
        ("/territorio/barrios/", "Barrios"),
        ("/territorio/equipamientos/", "Qué hay en tu barrio"),
        ("/territorio/mapa-tematico/", "Mapa temático"),
        ("/territorio/comparar/", "Comparar"),
        ("/territorio/brechas/", "Brechas"),
    ]
    thematic = [
        ("/territorio/limpieza-urbana/", "Limpieza urbana"),
        ("/territorio/tierras-y-soberania/", "Tierras y soberanía"),
        ("/territorio/endeudamiento/", "Endeudamiento"),
        ("/territorio/migraciones/", "Migraciones"),
        ("/territorio/estructura-productiva/", "Estructura productiva"),
        ("/territorio/seguridad-barrios-populares/", "Seguridad y derechos"),
        ("/territorio/deporte-salud/", "Deporte y salud"),
        ("/observatorio/salud-mental/", "Salud mental"),
        ("/observatorio/personas-mayores/", "Personas mayores"),
        ("/presupuesto/territorio/", "Presupuesto"),
    ]
    def links(items: list[tuple[str, str]]) -> str:
        return "".join(f'<a{active_link(rel, href)} href="{href}">{label}</a>' for href, label in items)
    return (
        '<nav aria-label="Navegación territorial" class="subnav territory-subnav"><div class="wrap territory-nav">'
        f'<div class="territory-visible-links">{links(explore)}'
        '<a href="/territorio/#temas-territoriales">Todos los temas</a></div>'
        f'<div class="territory-visible-topics" aria-label="Temas territoriales">{links(thematic)}</div>'
        '</div></nav>'
    )


def budget_subnav(rel: str) -> str:
    items = [
        ("/presupuesto/", "Panorama"),
        ("/presupuesto/2027/", "Proyecto 2027"),
        ("/presupuesto/ejecucion/", "Ejecución y estructura"),
        ("/presupuesto/territorio/", "Territorio"),
        ("/presupuesto/diagnostico/", "Diagnóstico"),
        ("/presupuesto/descentralizacion/", "Descentralización"),
    ]
    links = "".join(f'<a{active_link(rel, href)} href="{href}">{label}</a>' for href, label in items)
    return f'<nav aria-label="Navegación de Presupuesto" class="subnav"><div class="wrap subnav-in">{links}</div></nav>'


def inject_budget_2027_bridge(source: str, rel: str) -> str:
    """Acceso estable desde panorama y ejecución, sin editar datos generados."""
    if rel not in {"/presupuesto/index.html", "/presupuesto/ejecucion/index.html"}:
        return source
    bridge = (
        '<aside id="budget-2027-bridge" class="wrap" style="padding-top:22px;padding-bottom:22px">'
        '<div style="padding:20px;border:1px solid var(--borde);border-left:4px solid var(--marca-osc);'
        'border-radius:8px;background:var(--papel2)">'
        '<strong style="color:var(--tinta)">Proyecto de Presupuesto 2027: análisis integral desde los barrios</strong>'
        '<p style="margin:8px 0">Ingresos, impuestos, deuda, gasto, inversión y políticas sectoriales, con un especial de Salud. '
        'El análisis del proyecto conserva su base de comparación y enlaza con este seguimiento de ejecución.</p>'
        '<a href="/presupuesto/2027/" style="color:var(--marca-osc);text-decoration:underline;font-weight:700">'
        'Leer el informe y consultar los datos</a></div></aside>'
    )
    source = re.sub(r'<aside\b[^>]*id=["\']budget-2027-bridge["\'][^>]*>.*?</aside>', '', source, flags=re.S)
    return re.sub(r'(<main\b[^>]*>)', lambda match: match[0] + bridge, source, count=1, flags=re.I)


def inject_octubre_rosa_bridge(source: str, rel: str, today: str | None = None) -> str:
    """Acceso al especial sin reemplazar publicaciones destacadas."""
    if rel not in {"/index.html", "/observatorio/index.html"}:
        return source
    if '/assets/octubre-rosa-banner.css' not in source:
        source = source.replace('</head>', '<link rel="stylesheet" href="/assets/octubre-rosa-banner.css"></head>', 1)
    bridge = (
        '<aside id="octubre-rosa-bridge" class="wrap or-home-banner">'
        '<div class="or-home-panel"><div class="or-home-copy">'
        '<span class="or-home-kicker">OCTUBRE ROSA · 2026<br>MES DE PREVENCIÓN DEL CÁNCER DE MAMA</span>'
        '<h2>Prevención del cáncer de mama, desde los barrios</h2>'
        '<p>Campañas por barrio, fechas y horarios, señales de alarma y datos para cuidar tu salud.</p>'
        '<a href="/salud/octubre-rosa/">Consultar el especial y la agenda <span aria-hidden="true">→</span></a>'
        '</div><svg class="or-home-ribbon" aria-hidden="true" focusable="false" viewBox="0 0 100 140">'
        '<path fill="#ed78a7" d="M50 10C25 10 22 31 30 51L50 84L70 51C78 31 75 10 50 10Z"/>'
        '<path fill="#ffe6ef" d="M50 23C36 23 33 33 39 46L50 65L61 46C67 33 64 23 50 23Z"/>'
        '<path fill="#d32e75" d="M31 45L82 118L61 113L56 133L22 73Z"/>'
        '<path fill="#f08bb4" d="M69 45L18 118L39 113L44 133L78 73Z"/>'
        '</svg></div></aside>'
    )
    source = re.sub(r'<aside\b[^>]*id=["\']octubre-rosa-bridge["\'][^>]*>.*?</aside>', '', source, flags=re.S)
    if rel == "/index.html":
        today = today or datetime.now(ZoneInfo("America/Argentina/Buenos_Aires")).date().isoformat()
        if not today.startswith("2026-10-"):
            bridge = bridge.replace('id="octubre-rosa-bridge"', 'id="octubre-rosa-bridge" hidden', 1)
        if '/assets/octubre-rosa-home.js' not in source:
            source = source.replace('</head>', '<script defer src="/assets/octubre-rosa-home.js"></script></head>', 1)
        # The existing editorial hero keeps all three cards and controls.
        source, count = re.subn(r'(<header\b[^>]*class=["\'][^"\']*home-publications-hero[^"\']*["\'][^>]*>.*?</header>)',
                               lambda match: match[0] + bridge, source, count=1, flags=re.S)
        if count:
            return source
    if '</main>' in source:
        return source.replace('</main>', bridge + '</main>', 1)
    return source.replace('<footer class="footer">', bridge + '<footer class="footer">', 1)


def editorial_subnav(active: str) -> str:
    items = [
        ("publicaciones", "/publicaciones/", "Publicaciones"),
        ("boletines", "/publicaciones/boletines/", "Boletines"),
        ("informes", "/publicaciones/informes/", "Informes"),
        ("notas", "/publicaciones/notas/", "Notas y análisis"),
        ("prensa", "/prensa/", "Notas de prensa"),
        ("temas", "/temas/", "Temas"),
    ]
    links = "".join(f'<a{(" class=\"active\"" if key == active else "")} href="{href}">{label}</a>' for key, href, label in items)
    return f'<nav aria-label="Producción editorial" class="subnav"><div class="wrap subnav-in">{links}</div></nav>'


def topic_chips() -> str:
    return "".join(f'<a href="/temas/#{slug}">{label}</a>' for slug, label in TOPICS)


PUBLIC_REVALIDATION_PATHS = (
    r"^/(index[.]html)?$",
    r"^/observatorio/(index[.]html)?$",
    r"^/observatorio/produccion/industria/(index[.]html)?$",
    r"^/observatorio/produccion/industria/datos[.]csv$",
    r"^/datos/estado/(index[.]html)?$",
    r"^/assets/data/estructura-productiva/actual[.]json$",
    r"^/[.]well-known/cepoes-release[.]json$",
)


def prepare_public_revalidation(current: str) -> str:
    """Revalidar sólo salidas públicas mutables; conservar las demás reglas."""
    start, end = "# BEGIN CEPOES PUBLIC REVALIDATION", "# END CEPOES PUBLIC REVALIDATION"
    if current.count(start) != current.count(end) or current.count(start) > 1:
        raise ValueError("Sección de revalidación pública incompleta o duplicada")
    conditions = "".join(f'    SetEnvIf Request_URI "{path}" CEPOES_REVALIDATE=1\n'
                         for path in PUBLIC_REVALIDATION_PATHS)
    block = (f"{start}\n"
             "<IfModule mod_setenvif.c>\n" + conditions +
             "  <IfModule mod_headers.c>\n"
             "    Header onsuccess unset Cache-Control env=CEPOES_REVALIDATE\n"
             '    Header always set Cache-Control "no-cache, max-age=0, must-revalidate" env=CEPOES_REVALIDATE\n'
             "  </IfModule>\n"
             "</IfModule>\n"
             f"{end}")
    if start in current:
        return re.sub(rf"{re.escape(start)}.*?{re.escape(end)}", lambda _: block, current, flags=re.S)
    return current + ("\n" if current and not current.endswith("\n") else "") + block + "\n"


def prepare_canonical_routes(site: Path) -> None:
    copies = [
        (site / "observatorio" / "presupuesto", site / "presupuesto" / "ejecucion"),
        (site / "territorio" / "presupuesto", site / "presupuesto" / "territorio"),
    ]
    for source, target in copies:
        if not source.is_dir():
            raise SystemExit(f"No se encontró la ruta que debe conservarse: {source}")
        shutil.copytree(source, target, dirs_exist_ok=True)

    htaccess = site / ".htaccess"
    current = htaccess.read_text(encoding="utf-8") if htaccess.exists() else ""
    start, end = "# BEGIN CEPOES IA", "# END CEPOES IA"
    block = (
        f"{start}\n"
        "Redirect 301 /observatorio/presupuesto/ /presupuesto/ejecucion/\n"
        "Redirect 301 /territorio/presupuesto/ /presupuesto/territorio/\n"
        f"{end}"
    )
    current = re.sub(rf"{re.escape(start)}.*?{re.escape(end)}", block, current, flags=re.S)
    if start not in current:
        current = block + "\n\n" + current.lstrip()
    htaccess.write_text(prepare_public_revalidation(current.rstrip() + "\n"), encoding="utf-8")
    replacements = {
        "https://cepoes.org/observatorio/presupuesto/": "https://cepoes.org/presupuesto/ejecucion/",
        "https://cepoes.org/territorio/presupuesto/": "https://cepoes.org/presupuesto/territorio/",
    }
    for name in ("sitemap.xml", "sitemap.txt"):
        sitemap = site / name
        if not sitemap.exists():
            continue
        source = sitemap.read_text(encoding="utf-8")
        for old, new in replacements.items():
            source = source.replace(old, new)
        sitemap.write_text(source, encoding="utf-8")


def inject_editorial_bridge(source: str) -> str:
    if 'id="archivo-por-tema"' in source:
        return source
    block = (
        '<section class="section ia-editorial-bridge" id="archivo-por-tema"><div class="wrap">'
        '<div class="ia-editorial-head"><div><span class="eyebrow">Archivo transversal</span>'
        '<h2>Publicaciones y notas, conectadas por tema</h2><p>Los boletines e informes conservan su formato. Las notas breves para medios viven en Prensa y se integran al mismo archivo temático.</p></div>'
        '<a class="btn btn-outline" href="/prensa/">Ver notas de prensa →</a></div>'
        f'<div class="ia-theme-chips" aria-label="Explorar publicaciones por tema">{topic_chips()}</div>'
        '</div></section>'
    )
    marker = '<section class="section alt editorial-territory">'
    return source.replace(marker, block + marker, 1) if marker in source else source.replace("</main>", block + "</main>", 1)


def fmt_period(value: str) -> str:
    months = {"01": "Enero", "02": "Febrero", "03": "Marzo", "04": "Abril", "05": "Mayo", "06": "Junio", "07": "Julio", "08": "Agosto", "09": "Septiembre", "10": "Octubre", "11": "Noviembre", "12": "Diciembre"}
    short_months = {"Ene": "Enero", "Feb": "Febrero", "Mar": "Marzo", "Abr": "Abril", "May": "Mayo", "Jun": "Junio", "Jul": "Julio", "Ago": "Agosto", "Sep": "Septiembre", "Oct": "Octubre", "Nov": "Noviembre", "Dic": "Diciembre"}
    if m := re.fullmatch(r"([A-Za-zÁÉÍÓÚáéíóú]{3})-(\d{2})", str(value)):
        if m.group(1) in short_months:
            return f"{short_months[m.group(1)]} 20{m.group(2)}"
    if m := re.fullmatch(r"(\d{4})-T([1-4])", str(value)):
        ordinal = {"1": "1.er", "2": "2.º", "3": "3.er", "4": "4.º"}[m.group(2)]
        return f"{ordinal} trimestre {m.group(1)}"
    if m := re.fullmatch(r"(\d{4})-C([1-3])", str(value)):
        ordinal = {"1": "1.er", "2": "2.º", "3": "3.er"}[m.group(2)]
        return f"{ordinal} cuatrimestre {m.group(1)}"
    if m := re.fullmatch(r"(\d{4})-(\d{2})", str(value)):
        return f"{months[m.group(2)]} {m.group(1)}"
    return str(value)


def fmt_date(value: str) -> str:
    months = (
        "enero", "febrero", "marzo", "abril", "mayo", "junio",
        "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
    )
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return str(value)
    return f"{parsed.day} de {months[parsed.month - 1]} de {parsed.year}"


def fmt_number(value: float, digits: int = 1) -> str:
    raw = f"{value:,.{digits}f}"
    return raw.replace(",", "X").replace(".", ",").replace("X", ".")


def compact(value: float, money: bool = False) -> str:
    prefix = "$ " if money else ""
    value = float(value)
    if abs(value) >= 1_000_000_000_000:
        return f"{prefix}{fmt_number(value / 1_000_000_000_000, 2)} billones"
    if abs(value) >= 1_000_000:
        return f"{prefix}{fmt_number(value / 1_000_000, 2)} M"
    if abs(value) >= 1_000:
        return f"{prefix}{fmt_number(value / 1_000, 1)} mil"
    return f"{prefix}{fmt_number(value, 0)}"


def fmt_int(value: float) -> str:
    return f"{int(round(value)):,}".replace(",", ".")


def replace_id_text(source: str, element_id: str, value: str) -> str:
    pattern = rf'(<(?P<tag>[a-zA-Z0-9]+)\b[^>]*\bid=["\']{re.escape(element_id)}["\'][^>]*>)(.*?)(</(?P=tag)>)'
    return re.sub(pattern, lambda m: m.group(1) + html.escape(str(value)) + m.group(4), source, count=1, flags=re.S)


def replace_id_html(source: str, element_id: str, value: str) -> str:
    opening = re.search(
        rf'<(?P<tag>[a-zA-Z0-9]+)\b[^>]*\bid=["\']{re.escape(element_id)}["\'][^>]*>',
        source,
        flags=re.S,
    )
    if not opening:
        return source

    # The target containers frequently contain nested divs. A non-greedy regex
    # stops at the first child closing tag and leaves stale fragments behind on
    # every deploy. Walk tags of the same name so the whole element is replaced.
    tag = opening.group("tag")
    token = re.compile(rf'</?{re.escape(tag)}\b[^>]*>', flags=re.I | re.S)
    depth = 1
    for match in token.finditer(source, opening.end()):
        if match.group(0).startswith("</"):
            depth -= 1
        elif not match.group(0).rstrip().endswith("/>"):
            depth += 1
        if depth == 0:
            return source[:opening.end()] + value + source[match.start():]
    return source


def element_span(source: str, opening: re.Match) -> tuple[int, int] | None:
    """Return the complete span of an element, including nested equal tags."""
    tag = opening.group("tag")
    token = re.compile(rf'</?{re.escape(tag)}\b[^>]*>', flags=re.I | re.S)
    depth = 1
    for match in token.finditer(source, opening.end()):
        if match.group(0).startswith("</"):
            depth -= 1
        elif not match.group(0).rstrip().endswith("/>"):
            depth += 1
        if depth == 0:
            return opening.start(), match.end()
    return None


def replace_class_element(source: str, tag: str, class_name: str, value: str) -> str:
    opening = re.search(
        rf'<(?P<tag>{re.escape(tag)})\b(?=[^>]*\bclass=["\'][^"\']*\b{re.escape(class_name)}\b[^"\']*["\'])[^>]*>',
        source,
        flags=re.I | re.S,
    )
    if not opening or not (span := element_span(source, opening)):
        return source
    return source[:span[0]] + value + source[span[1]:]


def pop_class_element(source: str, tag: str, class_name: str) -> tuple[str, str]:
    opening = re.search(
        rf'<(?P<tag>{re.escape(tag)})\b(?=[^>]*\bclass=["\'][^"\']*\b{re.escape(class_name)}\b[^"\']*["\'])[^>]*>',
        source,
        flags=re.I | re.S,
    )
    if not opening or not (span := element_span(source, opening)):
        return source, ""
    return source[:span[0]] + source[span[1]:], source[span[0]:span[1]]


def slugify(value: str) -> str:
    value = unicodedata.normalize("NFD", value.lower())
    value = "".join(char for char in value if unicodedata.category(char) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-")


def comparison_card(
    label: str,
    value: str,
    period: str,
    change: float,
    comparison: str,
    color: str,
    source_label: str,
    source_url: str,
) -> str:
    if abs(change) < .05:
        direction, icon, verb = "flat", "→", "Sin cambios"
    elif change > 0:
        direction, icon, verb = "up", "↑", "Subió"
    else:
        direction, icon, verb = "down", "↓", "Bajó"
    delta = fmt_number(abs(change))
    return (
        f'<article class="home-comparison-card" style="--kpi-color:{color}">'
        f'<span class="home-comparison-label">{html.escape(label)}</span>'
        f'<strong>{html.escape(value)}</strong><span class="home-comparison-period">{html.escape(period)}</span>'
        f'<p class="home-comparison-change is-{direction}"><b>{icon} {verb} {delta} p.p.</b> {html.escape(comparison)}</p>'
        f'<a class="home-comparison-source-link" href="{html.escape(source_url, quote=True)}" target="_blank" rel="noopener">'
        f'Fuente: {html.escape(source_label)} ↗</a>'
        '</article>'
    )


def latest_home_publications() -> list[dict]:
    """Select only public, approved items; rebuild on every canonical deployment."""
    overlay = ROOT / "deploy/site-overlay"
    analyses = load_json("deploy/site-overlay/assets/data/analisis.json")["analyses"]
    notes = [dict(n, date=n["published_at"][:10], label="Última nota") for n in analyses
             if n.get("home_eligible", True) and (overlay / n["url"].lstrip("/") / "index.html").is_file()]
    reports = [dict(r, date=r["period"], summary=r["description"], label="Último informe de coyuntura")
               for r in load_json("deploy/reports-registry.json")["reports"]
               if "informe-coyuntura-" in r["url"]]
    from scripts.generar_catalogo_boletines import catalog as bulletin_catalog
    bulletins = [dict(item, label="Último boletín", date='') for item in bulletin_catalog(overlay)]
    if not notes or not reports or not bulletins:
        raise ValueError("La portada requiere una nota, un boletín y un informe publicados")
    feature = load_json("deploy/site-overlay/assets/data/home-editorial.json").get("budget_feature", {})
    primary = max(notes, key=lambda n: (n['date'], n['url']))
    if feature.get('enabled') and feature.get('placement') == 'carousel':
        registered = {r['url'] for r in load_json('deploy/reports-registry.json')['reports']}
        if feature['url'] not in registered or not (overlay / feature['url'].lstrip('/') / 'index.html').is_file():
            raise ValueError('La portada requiere un informe registrado con página pública')
        primary = dict(feature, date='', label=feature['label'])
    return [primary,
            max(bulletins, key=lambda n: n['edition']),
            max(reports, key=lambda n: (n['date'], n['url']))]


def home_publications_hero() -> str:
    cards = []
    for i, item in enumerate(latest_home_publications()):
        esc = lambda value: html.escape(str(value), quote=True)
        title_tag = 'h1' if i == 0 else 'h2'
        image = (f'<img src="{esc(item["cover"])}" alt="" width="320" height="420">'
                 if item.get('cover') else '')
        period = item.get('period') or item['date']
        summary = item.get('home_summary', item['summary']) if i == 0 else item['summary']
        cards.append(f'<article class="home-publication-card"><span class="eyebrow">{esc(item["label"])}</span>'
            + f'<div>' + image + f'<span class="home-publication-period">{esc(period)}</span>'
            + f'<{title_tag}><a href="{esc(item["url"])}">{esc(item["title"])}</a></{title_tag}>'
            + f'<p>{esc(summary)}</p><a class="home-publication-link" href="{esc(item["url"])}">Leer publicación →</a></div></article>')
    return ('<header class="hero home-hero home-publications-hero"><div class="wrap">'
        '<section class="home-budget-panel" aria-labelledby="portada-inundaciones"><div><span class="eyebrow">Guía vecinal · El Niño</span><h2 id="portada-inundaciones">Inundaciones en tu barrio</h2><p>Qué hacer si entra agua en casa, a quién llamar y dónde encontrar una guardia.</p></div><div class="home-budget-actions"><a href="/territorio/el-nino-inundaciones/">Abrir la guía vecinal →</a><a href="/territorio/el-nino-inundaciones/#mapa">Ver el mapa de mi barrio →</a></div></section>'
        '<div class="home-publications-heading"><span class="eyebrow">Publicaciones destacadas</span>'
        '<a href="/publicaciones/">Todas las publicaciones →</a></div>'
        '<div class="home-publications-track" id="home-publications-track" tabindex="0" aria-label="Publicaciones destacadas">'
        + ''.join(cards) + '</div><div class="home-publications-controls">'
        '<button type="button" data-home-slide="-1" aria-label="Publicación anterior">←</button>'
        '<span id="home-publications-position" aria-live="polite">1 de 3</span>'
        '<button type="button" data-home-slide="1" aria-label="Publicación siguiente">→</button></div></div></header>')


def home_budget_feature() -> str:
    editorial = load_json("deploy/site-overlay/assets/data/home-editorial.json")
    feature = editorial.get("budget_feature", {})
    if feature.get("enabled") and feature.get("placement") == "carousel":
        feature = editorial.get("below_feature", {})
    if not feature.get("enabled"):
        return ''
    overlay = ROOT / "deploy/site-overlay"
    registered = {r['url'] for r in load_json("deploy/reports-registry.json")["reports"]}
    for url in (feature['url'], feature['secondary_url']):
        if (url == feature['url'] and url not in registered) or not (overlay / url.lstrip('/') / 'index.html').is_file():
            raise ValueError("El destacado presupuestario requiere informes registrados con página pública")
    esc = lambda value: html.escape(str(value), quote=True)
    return ('<section class="home-budget-feature" aria-labelledby="home-budget-title"><div class="wrap">'
        '<div class="home-budget-panel"><div><span class="eyebrow">' + esc(feature['label']) + '</span>'
        '<h2 id="home-budget-title">' + esc(feature['title']) + '</h2><p>' + esc(feature['summary']) + '</p></div>'
        '<div class="home-budget-actions"><a href="' + esc(feature['url']) + '">' + esc(feature['cta']) + '</a>'
        '<a href="' + esc(feature['secondary_url']) + '">' + esc(feature['secondary_cta']) + '</a></div></div></div></section>')


def restructure_home(source: str) -> str:
    """Build the six-block editorial home from data and editable content."""
    data = load_json("datos.json")
    editorial = load_json("deploy/site-overlay/assets/data/home-editorial.json")
    ipc, employment, pgb, poverty = data["ipcba"], data["empleo"], data["pgb"], data["pobreza"]

    hero = home_publications_hero()
    source = re.sub(r'<section class="home-budget-feature"[^>]*>.*?</section>', '', source, flags=re.S)
    source = replace_class_element(source, "header", "home-hero", hero + home_budget_feature())

    pillars = (
        '<section class="section home-strategy-section" aria-labelledby="home-strategy-title"><div class="wrap">'
        '<div class="home-strategy-head"><div><span class="eyebrow">Tres recorridos para comprender la Ciudad</span>'
        '<h2 id="home-strategy-title">Del diagnóstico a una alternativa</h2></div>'
        '<p>Entrá por la pregunta que necesitás responder. Los datos, el territorio, las decisiones de gobierno y las propuestas se conectan en un mismo recorrido.</p></div>'
        '<div class="home-strategy-grid">'
        '<a class="home-strategy-card is-now" href="/observatorio/"><span class="home-strategy-number">01</span>'
        '<span class="eyebrow">¿Qué está pasando?</span><h3>La Ciudad hoy</h3>'
        '<p>Indicadores, mapas y comparaciones para reconocer los problemas actuales y sus desigualdades territoriales.</p>'
        '<span class="home-strategy-link">Explorar el diagnóstico →</span></a>'
        '<a class="home-strategy-card is-balance" href="/balance/"><span class="home-strategy-number">02</span>'
        '<span class="eyebrow">¿Cómo llegamos hasta acá?</span><h3>Balance de gestión 2007–2026</h3>'
        '<p>Decisiones, prioridades y resultados que ayudan a explicar la Ciudad construida durante este ciclo político.</p>'
        '<span class="home-strategy-link">Recorrer el balance →</span></a>'
        '<a class="home-strategy-card is-future" href="/propuestas/"><span class="home-strategy-number">03</span>'
        '<span class="eyebrow">¿Qué proponemos hacer?</span><h3>Una Ciudad posible</h3>'
        '<p>Políticas públicas vinculadas con evidencia, territorios, instrumentos, metas y condiciones de implementación.</p>'
        '<span class="home-strategy-link">Conocer las propuestas →</span></a>'
        '</div></div></section>'
    )

    kpis = "".join([
        comparison_card("Inflación · IPCBA", f'+{fmt_number(ipc["var_m"][-1])}%', fmt_period(ipc["meses"][-1]), ipc["var_m"][-1]-ipc["var_m"][-2], f'frente al mes anterior · {fmt_number(ipc["var_ia"][-1])}% interanual', "var(--lH)", "IDECBA · IPCBA", "https://www.estadisticaciudad.gob.ar/eyc/operativos/indice-precios-consumidor-ipcba/"),
        comparison_card("Desocupación", f'{fmt_number(employment["desocupacion"][-1])}%', fmt_period(employment["trimestres"][-1]), employment["desocupacion"][-1]-employment["desocupacion"][-2], f'frente al trimestre anterior · {fmt_number(employment["desocupacion"][-1]-employment["desocupacion"][-5])} p.p. interanual', "var(--lB)", "IDECBA · Mercado de trabajo", "https://www.estadisticaciudad.gob.ar/eyc/categoria-banco-datos/tasas-de-actividad-empleo-y-desocupacion/"),
        comparison_card("Actividad · PGB", f'+{fmt_number(pgb["total"][-1])}% i.a.', fmt_period(pgb["trimestres"][-1]), pgb["total"][-1]-pgb["total"][-2], 'frente a la variación interanual del trimestre anterior', "var(--lA)", "IDECBA · PGB", "https://www.estadisticaciudad.gob.ar/eyc/operativos/producto-geografico-bruto-pgb/"),
        comparison_card("Pobreza", f'{fmt_number(poverty["pob_per_pct"][-1])}%', fmt_period(poverty["periodos"][-1]), poverty["pob_per_pct"][-1]-poverty["pob_per_pct"][-5], 'frente al mismo trimestre del año anterior', "var(--lE)", "IDECBA · Pobreza e indigencia", "https://www.estadisticaciudad.gob.ar/eyc/categoria-banco-datos/linea-de-pobreza-e-indigencia/"),
    ])
    kpi_section = (
        '<section class="section alt home-kpi-section"><div class="wrap"><div class="section-head"><div>'
        '<span class="eyebrow">Cuatro datos para situarse</span><h2>La comparación le da sentido al número</h2>'
        '</div></div><div class="home-comparison-grid">' + kpis + '</div>'
        f'<p class="source home-comparison-source">Datos generados el {fmt_date(data["generado"])} a partir de IDECBA. Cada tarjeta conserva su período de referencia y enlaza la fuente oficial.</p>'
        '</div></section>'
    )

    barrio_names = sorted({("La Paternal" if name == "Paternal" else name) for c in data["censo"]["comunas"].values() for name in c.get("barrios", {})}, key=str.casefold)
    barrio_options = "".join(f'<option value="{slugify(name)}">{html.escape(name)}</option>' for name in barrio_names)
    offer_section = (
        '<section class="section home-offer-section"><div class="wrap home-neighborhood-band"><div>'
        '<span class="eyebrow">El dato baja al territorio</span><h2>Buscá tu barrio</h2>'
        '<p>Entrá directamente a su ficha para ver población, servicios, brechas y contexto comunal.</p><a class="home-new-link" href="/territorio/el-nino-inundaciones/">Guía vecinal de inundaciones: mapa, guardias y teléfonos →</a></div>'
        '<form class="home-neighborhood-form" id="home-neighborhood-form">'
        '<label for="home-neighborhood">Elegí uno de los 48 barrios</label><div>'
        '<select id="home-neighborhood" required><option value="">Seleccionar barrio…</option>' + barrio_options + '</select>'
        '<button class="btn btn-primary" type="submit">Ver ficha →</button></div></form></div></section>'
    )

    sections: dict[str, str] = {}
    order = [
        "home-strategy-section",
        "home-kpi-section",
        "home-offer-section",
        "home-latest-section",
        "home-products-section",
        "home-about-section",
    ]
    for class_name in order:
        source, sections[class_name] = pop_class_element(source, "section", class_name)
    for redundant in ("home-territory-section", "home-topics-section", "home-recent-section"):
        source, _ = pop_class_element(source, "section", redundant)
    source, _ = pop_class_element(source, "section", "home-pulse-section")
    source, _ = pop_class_element(source, "section", "home-strategy-section")
    # La portada se reconstruye sobre una copia de producción. Retirar todas las
    # instancias ya publicadas evita sumar otro banner en cada despliegue.
    while "home-event-banner" in source:
        cleaned, removed = pop_class_element(source, "section", "home-event-banner")
        if not removed:
            break
        source = cleaned
    sections["home-strategy-section"] = pillars
    sections["home-kpi-section"] = kpi_section
    sections["home-offer-section"] = offer_section
    latest = sections.get("home-latest-section", "")
    if latest:
        # La normalización parte de la copia publicada. Debe ser idempotente:
        # retirar formularios previos antes de insertar la única suscripción.
        while 'home-subscription' in latest:
            cleaned, removed = pop_class_element(latest, "div", "home-subscription")
            if not removed:
                break
            latest = cleaned
        latest = latest.replace("Ver síntesis →", "Leer la versión web →")
        latest = re.sub(r'<a class="btn btn-outline"[^>]*>Leer online</a>', '', latest)
        subscription = (
            '<div class="home-subscription"><span class="eyebrow">Recibir novedades</span><h3>Recibí las novedades de CEPOES</h3><p>Te avisamos por correo cuando publicamos un boletín, informe, nota o novedad institucional.</p>'
            '<a class="home-new-link" href="/lo-nuevo/">Ver todo lo nuevo en CEPOES →</a>'
            '<form id="home-subscription-form"><label for="home-subscription-email">Correo electrónico</label>'
            '<div><input autocomplete="email" id="home-subscription-email" name="email" placeholder="tu@email.com" required type="email">'
            '<button class="btn btn-primary" type="submit">Suscribirme</button></div>'
            '<label class="home-consent"><input name="consent" required type="checkbox"> Acepto recibir boletines, informes, notas y avisos institucionales de CEPOES. Puedo darme de baja en cualquier momento desde cada correo. Para solicitar el borrado de mis datos, puedo escribir a contacto@cepoes.org.</label>'
            '<input aria-hidden="true" class="home-honeypot" name="company" tabindex="-1" type="text">'
            '<p aria-live="polite" class="home-subscription-status" id="home-subscription-status"></p></form></div>'
        )
        latest = ('<section class="section home-latest-section"><div class="wrap">'
                  + subscription + '</div></section>')
        sections["home-latest-section"] = latest
    block = "".join(sections[name] for name in order if sections[name])
    footer_at = source.find('<dialog', source.find('</header>'))
    if footer_at < 0:
        footer_at = source.find('<footer')
    result = source[:footer_at] + block + source[footer_at:] if footer_at >= 0 else source + block
    result = re.sub(r'<script\b[^>]*src=["\']/assets/home-redesign\.js(?:\?[^"\']*)?["\'][^>]*></script>', '', result)
    if '/assets/home-redesign.js?v=5' not in result:
        result = result.replace('</body>', '<script defer src="/assets/home-redesign.js?v=5"></script></body>', 1)
    return result


def restructure_proposals(source: str) -> str:
    """Reframe the existing proposal list as the public policy pillar."""
    source = source.replace("Agenda de políticas públicas — CEPOES", "Una Ciudad posible — CEPOES")
    source = source.replace("Agenda de políticas públicas", "Una Ciudad posible")
    source = source.replace(
        "Del diagnóstico a la alternativa: líneas de intervención surgidas de los análisis y publicaciones de CEPOES.",
        "Propuestas para transformar la Ciudad, construidas a partir del diagnóstico, el territorio y la evaluación de las decisiones públicas.",
    )
    source = source.replace("Propuestas surgidas del análisis", "Un banco de políticas públicas en construcción")
    source = source.replace(
        "Los boletines de CEPOES no se limitan al diagnóstico: cada edición incorpora líneas de política pública vinculadas con los problemas analizados.",
        "Cada propuesta parte de un problema verificable y avanzará hacia una ficha con instrumentos, responsables, costos, plazos, metas e indicadores. Las primeras líneas conservan el vínculo con la evidencia que les dio origen.",
    )
    source = source.replace(
        "Las propuestas se leen sobre comunas y barrios, no sólo sobre promedios generales.",
        "Las alternativas se evalúan sobre comunas y barrios, no sólo sobre promedios generales.",
    )
    return source


def industria_observaciones(data: dict) -> list[tuple[str, float | None]]:
    """Valida la serie canónica antes de generar el HTML y su descarga."""
    bloque = data.get("industria") or {}
    periodos, valores = bloque.get("periodos"), bloque.get("total_const")
    if not isinstance(periodos, list) or not isinstance(valores, list):
        raise ValueError("Industria: faltan períodos o valores canónicos")
    if len(periodos) != len(valores) or len(periodos) < 13:
        raise ValueError("Industria: longitudes incompatibles o serie insuficiente")
    anterior = None
    for periodo, valor in zip(periodos, valores):
        if not isinstance(periodo, str) or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", periodo):
            raise ValueError(f"Industria: período inválido {periodo!r}")
        ordinal = int(periodo[:4]) * 12 + int(periodo[5:])
        if anterior is not None and ordinal != anterior + 1:
            raise ValueError("Industria: períodos duplicados, desordenados o discontinuos")
        anterior = ordinal
        if valor is not None and (isinstance(valor, bool) or not isinstance(valor, (int, float))
                                  or not math.isfinite(valor)):
            raise ValueError(f"Industria: valor inválido en {periodo}")
    return list(zip(periodos, valores))


def _industria_elemento(source: str, element_id: str) -> tuple[re.Match, tuple[int, int]]:
    matches = list(re.finditer(
        rf'<(?P<tag>[a-zA-Z0-9]+)\b[^>]*\sid=["\']{re.escape(element_id)}["\'][^>]*>',
        source, flags=re.S))
    if len(matches) != 1:
        raise ValueError(f"Industria: se esperaba un único #{element_id}")
    opening = matches[0]
    span = element_span(source, opening)
    if span is None:
        raise ValueError(f"Industria: elemento sin cierre #{element_id}")
    return opening, span


def _industria_texto(source: str, element_id: str, value: str) -> str:
    opening, span = _industria_elemento(source, element_id)
    close = re.search(rf'</{re.escape(opening.group("tag"))}\s*>$', source[:span[1]], re.I)
    return source[:opening.end()] + html.escape(value) + source[close.start():]


def industria_numero(value: float) -> str:
    """Un decimal con el redondeo decimal visible de Intl.NumberFormat.

    Convertir desde str evita que la representación binaria de 159.95 lo
    redondee a 159.9. Se aplica sólo a presentación; CSV y fuente se preservan.
    """
    rounded = Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return fmt_number(rounded)


def industria_fallback(source: str, data: dict) -> str:
    """Actualiza sólo los destinos de datos del HTML inicial de Industria."""
    serie = industria_observaciones(data)
    periodo, ultimo = serie[-1]
    anterior = serie[-13][1]
    if ultimo is None or anterior in (None, 0):
        raise ValueError("Industria: faltan valores para el indicador interanual")
    cambio = (ultimo / anterior - 1) * 100
    valor = industria_numero(ultimo)
    porcentaje = ("+" if cambio > 0 else "−" if cambio < 0 else "") + industria_numero(abs(cambio)) + "%"
    lectura = f"El índice de ingresos fabriles a precios constantes se ubica en {valor}. "
    if cambio:
        verbo = "aumentó" if cambio > 0 else "disminuyó"
        lectura += f"Frente al mismo mes del año anterior, {verbo} {industria_numero(abs(cambio))}%."
    else:
        lectura += "No registró variación frente al mismo mes del año anterior."
    for element_id, text in (
        ("indicator-primary-value", valor),
        ("indicator-primary-period", fmt_period(periodo)),
        ("indicator-secondary-value", porcentaje),
        ("indicator-reading", lectura),
        ("indicator-meta-first", fmt_period(serie[0][0])),
        ("indicator-meta-period", fmt_period(periodo)),
        ("data-date", fmt_date(data["generado"]) + " · Repositorio CEPOES"),
    ):
        source = _industria_texto(source, element_id, text)
    opening, span = _industria_elemento(source, "indicator-table")
    if opening.group("tag").lower() != "table":
        raise ValueError("Industria: #indicator-table debe ser una tabla")
    table = source[span[0]:span[1]]
    rows = "".join(
        '<tr><td>' + html.escape(fmt_period(p)) + '</td><td class="num">'
        + (industria_numero(v) if v is not None else "—") + '</td></tr>' for p, v in reversed(serie))
    table, count = re.subn(r'(<tbody\b[^>]*>).*?(</tbody\s*>)',
                          lambda m: m[1] + rows + m[2], table, flags=re.S | re.I)
    if count != 1:
        raise ValueError("Industria: se esperaba un único tbody")
    source = source[:span[0]] + table + source[span[1]:]
    opening, _ = _industria_elemento(source, "indicator-download")
    if opening.group("tag").lower() != "a":
        raise ValueError("Industria: la descarga debe ser un enlace")
    link, count = re.subn(r'\bhref=["\'][^"\']*["\']', 'href="datos.csv"', opening[0])
    if count != 1:
        raise ValueError("Industria: la descarga debe tener un único href")
    source = source[:opening.start()] + link + source[opening.end():]

    datasets = 0
    def refresh_dataset(match):
        nonlocal datasets
        metadata = json.loads(match[2])
        if not isinstance(metadata, dict) or metadata.get("@type") != "Dataset":
            return match[0]
        datasets += 1
        metadata["temporalCoverage"] = fmt_period(serie[0][0]) + "/" + fmt_period(periodo)
        # El nombre, la fuente, la metodología y la distribución se conservan.
        if metadata.get("distribution", {}).get("contentUrl") != (
                "https://cepoes.org/observatorio/produccion/industria/datos.csv"):
            raise ValueError("Industria: distribución CSV inesperada en Dataset")
        return match[1] + json.dumps(metadata, ensure_ascii=True) + match[3]
    source = re.sub(r'(<script\b[^>]*\btype=["\']application/ld\+json["\'][^>]*>)(.*?)(</script\s*>)',
                    refresh_dataset, source, flags=re.S | re.I)
    if datasets != 1:
        raise ValueError("Industria: se esperaba un único Dataset JSON-LD")
    return source


def industria_csv(data: dict) -> bytes:
    """Mismo contrato del CSV público: BOM, campos citados, punto y coma y CRLF."""
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, delimiter=";", quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    writer.writerow(("periodo", "indice_ingresos_fabriles_constantes"))
    for periodo, valor in industria_observaciones(data):
        if valor is None:
            numero = ""
        else:
            numero = str(int(valor)) if float(valor).is_integer() else str(valor)
        writer.writerow((periodo, numero))
    return stream.getvalue().removesuffix("\r\n").encode("utf-8-sig")


def apply_fallbacks(source: str, rel: str) -> str:
    if rel == "/observatorio/produccion/industria/index.html":
        return industria_fallback(source, load_json("datos.json"))
    budget = load_json("presupuesto.json")
    diagnostic = load_json("diagnostico_presupuestario.json")
    debt_manifest = load_json("datos/endeudamiento/manifest.json")
    debt_period = debt_manifest["ultimo_periodo"]
    debt_file = debt_manifest.get("archivos", {}).get(debt_period, f"{debt_period}.json")
    debt = load_json(f"datos/endeudamiento/{debt_file}")["caba"]["total"]
    leg = load_json("legislatura_publica.json")

    values = {
        "home-budget-period": fmt_period(budget["periodo"]),
        "home-budget-exec": f'{fmt_number(budget["total"]["ejecucion_pct"])}%',
        "home-budget-vig": compact(budget["total"]["vigente"], money=True),
        "home-budget-dev": compact(budget["total"]["devengado"], money=True),
        "home-budget-mod": compact(budget["total"]["modificaciones"], money=True),
        "home-debt-period": f"{fmt_period(debt_period)} · 48 barrios",
        "home-debt-debtors": compact(debt["deudores"]),
        "home-debt-mora": compact(debt["personas_mora"]),
        "home-debt-total": compact(debt["deuda_total_pesos"], money=True),
        "budget-hub-period": fmt_period(budget["periodo"]),
    }
    data = load_json("datos.json")
    values.update({
        "home-pgb": f'+{fmt_number(data["pgb"]["ultimo_var"])}% i.a.',
        "home-des": f'{fmt_number(data["empleo"]["desocupacion"][-1])}% desocupación',
        "home-ipc": f'+{fmt_number(data["ipcba"]["var_m"][-1])}% mensual',
        "home-pob": f'{fmt_number(data["pobreza"]["pob_per_pct"][-1])}% pobreza',
        "home-ejec": f'{fmt_number(data["presupuesto"]["kpi"]["ejec_pct"])}% ejecución',
    })
    generated = datetime.fromisoformat(leg["generado"])
    since = generated - timedelta(days=7)
    recent = sum(datetime.fromisoformat(x["fecha_ingreso"]) >= since.replace(tzinfo=None) for x in leg.get("radar_ingresos", {}).get("expedientes", []))
    values["home-leg-recent"] = str(recent)
    values["home-leg-next-count"] = str(leg.get("resumen", {}).get("reuniones_proximas", 0))
    for key, value in values.items():
        source = replace_id_text(source, key, value)

    if rel == "/index.html":
        locales = data["comunas_locales"]["total"]
        vac = 100 - locales["tasa_ocup"]
        ipc = data["ipcba"]
        now, before = ipc["var_m"][-1], ipc["var_m"][-2]
        signals = (
            f'<div class="pulse-card" style="--c:var(--lD)"><div class="top"><span>Comercio urbano</span></div>'
            f'<div class="num">{fmt_number(vac)}% vacancia</div><p>Sobre {fmt_int(locales["relevados"])} locales relevados, '
            f'{fmt_int(locales["relevados"]-locales["ocupados"])} están vacíos, cerrados o en refacción.</p></div>'
            f'<div class="pulse-card" style="--c:var(--lN)"><div class="top"><span>Estado porteño</span></div>'
            f'<div class="num">{fmt_number(data["presupuesto"]["kpi"]["ejec_pct"])}% ejecución</div>'
            '<p>El último ejercicio disponible conserva fecha, fuente y nivel de ejecución sobre el crédito vigente.</p></div>'
            f'<div class="pulse-card" style="--c:var(--lH)"><div class="top"><span>Inflación</span></div>'
            f'<div class="num">+{fmt_number(now)}% mensual</div><p>La inflación {"se aceleró" if now > before else "desaceleró"} '
            f'{fmt_number(abs(now-before))} puntos frente al mes previo; la variación interanual fue {fmt_number(ipc["var_ia"][-1])}%.</p></div>'
        )
        pulse_section = (
            '<section class="section home-pulse-section"><div class="wrap">'
            '<div class="section-head"><div><span class="eyebrow">Lectura CEPOES</span>'
            '<h2>Tres señales de coyuntura</h2></div></div>'
            f'<div class="pulse-grid home-pulse" id="home-pulse">{signals}</div>'
            '</div></section>'
        )
        # Replace the entire section to remove malformed fragments left by the
        # old nested-div replacement, not only the first inner container.
        source = replace_class_element(source, "section", "home-pulse-section", pulse_section)

    if rel == "/observatorio/index.html":
        ipc = data["ipcba"]
        employment = data["empleo"]
        pgb = data["pgb"]
        poverty = data["pobreza"]
        locales = data["comunas_locales"]["total"]
        vacancy = 100 - locales["tasa_ocup"]
        kpis = (
            f'<a class="kpi kpi-link" href="/observatorio/precios/ipc/" style="--c:var(--lB)"><div class="label">IPCBA · interanual</div><div class="value">+{fmt_number(ipc["var_ia"][-1])}%</div><div class="small">{fmt_period(ipc["meses"][-1])}</div><span class="kpi-go">Ver serie →</span></a>'
            f'<a class="kpi kpi-link" href="/observatorio/precios/ipc/" style="--c:var(--lH)"><div class="label">IPCBA · mensual</div><div class="value">+{fmt_number(ipc["var_m"][-1])}%</div><div class="small">{fmt_period(ipc["meses"][-1])}</div><span class="kpi-go">Ver serie →</span></a>'
            f'<a class="kpi kpi-link" href="/observatorio/produccion/pgb/" style="--c:var(--lA)"><div class="label">Actividad · PGB</div><div class="value">+{fmt_number(pgb["ultimo_var"])}%</div><div class="small">{fmt_period(pgb["ultimo_trim"])}</div><span class="kpi-go">Ver serie →</span></a>'
            f'<a class="kpi kpi-link" href="/observatorio/produccion/locales-vacantes/" style="--c:var(--lN)"><div class="label">Locales vacantes</div><div class="value">{fmt_number(vacancy)}%</div><div class="small">{fmt_period(data["comunas_locales"]["periodo"])}</div><span class="kpi-go">Ver serie →</span></a>'
            f'<a class="kpi kpi-link" href="/observatorio/trabajo/empleo/" style="--c:var(--lD)"><div class="label">Tasa de empleo</div><div class="value">{fmt_number(employment["empleo"][-1])}%</div><div class="small">{fmt_period(employment["trimestres"][-1])}</div><span class="kpi-go">Ver serie →</span></a>'
            f'<a class="kpi kpi-link" href="/observatorio/condiciones-de-vida/pobreza/" style="--c:var(--lE)"><div class="label">Pobreza</div><div class="value">{fmt_number(poverty["pob_per_pct"][-1])}%</div><div class="small">{fmt_period(poverty["periodos"][-1])}</div><span class="kpi-go">Ver serie →</span></a>'
        )
        signals = (
            f'<div class="pulse-card" style="--c:var(--lH)"><div class="top"><span>Precios</span></div>'
            f'<div class="num">+{fmt_number(ipc["var_m"][-1])}% mensual</div><p>{fmt_period(ipc["meses"][-1])}: '
            f'la variación interanual fue {fmt_number(ipc["var_ia"][-1])}%.</p></div>'
            f'<div class="pulse-card" style="--c:var(--lB)"><div class="top"><span>Trabajo</span></div>'
            f'<div class="num">{fmt_number(employment["desocupacion"][-1])}% desocupación</div><p>Último dato disponible: '
            f'{fmt_period(employment["trimestres"][-1])}.</p></div>'
            f'<div class="pulse-card" style="--c:var(--lA)"><div class="top"><span>Actividad</span></div>'
            f'<div class="num">+{fmt_number(pgb["ultimo_var"])}% interanual</div><p>Producto Geográfico Bruto de CABA, '
            f'{fmt_period(pgb["ultimo_trim"])}.</p></div>'
        )
        overview = (
            '<section class="section alt observatory-overview"><div class="wrap">'
            '<div class="section-head"><div><span class="eyebrow">Panorama</span><h2>La Ciudad hoy</h2></div></div>'
            f'<div class="kpis observatory-kpis">{kpis}</div>'
            '<div class="section-head observatory-signals-head"><div><span class="eyebrow">Lectura rápida</span><h2>Tres señales</h2></div></div>'
            f'<div class="pulse-grid observatory-pulse" id="obs-pulse">{signals}</div>'
            '</div></section>'
        )
        # Production is the next build's input: replace the enriched section
        # first, preserving other .section.alt blocks and nested containers.
        _, existing_overview = pop_class_element(source, "section", "observatory-overview")
        if existing_overview:
            source = source.replace(existing_overview, overview, 1)
        else:
            source, count = re.subn(r'<section class="section alt">.*?</section>', overview, source, count=1, flags=re.S)
            if count != 1:
                raise ValueError("No se encontró el panorama del Observatorio para actualizar")
        people_bridge = (
            '<section class="section observatory-people-bridge"><div class="wrap">'
            '<a class="ia-topic-card" href="/observatorio/personas-mayores/">'
            '<span class="eyebrow">Eje transversal · Salud y cuidados</span><h2>Personas mayores</h2>'
            '<p>Demografía, costo de vida, vivienda y cuidados: datos públicos con actualización automática y último valor validado.</p>'
            '<span class="ia-topic-link">Explorar el eje →</span></a></div></section>'
        )
        if 'observatory-people-bridge' in source:
            source = replace_class_element(source, "section", "observatory-people-bridge", people_bridge)
        else:
            source = source.replace(overview, overview + people_bridge, 1)
        source = replace_id_text(source, "data-date", fmt_date(data["generado"]))

    if rel == "/observatorio/index.html":
        mental_bridge = (
            '<section class="section observatory-mental-bridge"><div class="wrap">'
            '<a class="ia-topic-card" href="/observatorio/salud-mental/">'
            '<span class="eyebrow">Eje transversal · Salud y cuidados</span><h2>Salud mental</h2>'
            '<p>Serie SNIC 2016–2025, comparación federal, advertencias de comparabilidad y red territorial de atención en CABA.</p>'
            '<span class="ia-topic-link">Explorar el eje →</span></a></div></section>'
        )
        if 'observatory-mental-bridge' not in source:
            m = re.search(r'<section class="section observatory-people-bridge">.*?</section>', source, flags=re.S)
            if m:
                source = source[:m.end()] + mental_bridge + source[m.end():]
            else:
                source = source.replace("</main>", mental_bridge + "</main>", 1)

    if rel == "/prensa/index.html":
        press = load_json("deploy/site-overlay/assets/data/prensa.json")
        notes = [note for note in press.get("notas", []) if note.get("estado") == "aprobada"]
        cards = "".join(
            f'<a class="press-card" href="/prensa/{html.escape(note["slug"])}/">'
            f'<div class="press-meta"><span class="press-tag">{html.escape(note["tema"])}</span>'
            f'<span>{html.escape(fmt_period(note["fecha"][:7]))}</span></div>'
            f'<h3>{html.escape(note["titulo"])}</h3><p>{html.escape(note["bajada"])}</p>'
            '<span class="more">Leer nota →</span></a>'
            for note in notes
        )
        source = replace_id_html(source, "press-list", cards or '<p class="press-empty">Todavía no hay notas publicadas.</p>')
        source = replace_id_text(source, "press-total", f'{len(notes)} {"nota" if len(notes) == 1 else "notas"}')

    if rel == "/presupuesto/index.html":
        source = replace_id_text(source, "data-date", fmt_date(budget["generado"]))
        status = f"Último dato oficial: {fmt_period(budget['periodo'])}"
        source = re.sub(r'(<div class="budget-status" id="budget-hub-status"><span class="status-dot"></span><span>).*?(</span>)', rf'\1{status}\2', source, count=1, flags=re.S)
        cells = [
            (compact(budget["total"]["vigente"], money=True), "Último dato oficial"),
            (compact(budget["total"]["devengado"], money=True), "Gasto reconocido"),
            (f'{fmt_number(budget["total"]["ejecucion_pct"])}%', "Devengado / vigente"),
            (compact(budget["total"]["modificaciones"], money=True), "Vigente − sancionado"),
        ]
        cell_index = 0
        def fill_cell(match: re.Match) -> str:
            nonlocal cell_index
            if cell_index >= len(cells):
                return match.group(0)
            value, label = cells[cell_index]
            cell_index += 1
            return match.group(1) + value + match.group(2) + label + match.group(3)
        source = re.sub(r'(<div class="mini-stat"><span>[^<]+</span><b>).*?(</b><small>).*?(</small></div>)', fill_cell, source, flags=re.S)
        inc = diagnostic["modificaciones"]["funciones_mayores_ampliaciones"][0]
        exe = diagnostic["ejecucion_relativa"][0]
        terr = diagnostic["territorio"][0]
        cards = (
            f'<a class="budget-signal-card" href="/presupuesto/diagnostico/#modificaciones"><span class="eyebrow">Crédito</span><h3>Mayor ampliación funcional</h3><strong>{html.escape(inc["nombre"])}</strong><p>{compact(inc["modificacion"], money=True)} respecto del sancionado.</p><span class="more">Ver detalle →</span></a>'
            f'<a class="budget-signal-card" href="/presupuesto/diagnostico/#ejecucion"><span class="eyebrow">Ejecución</span><h3>Mayor distancia a la mediana</h3><strong>{html.escape(exe["nombre"])}</strong><p>{fmt_number(exe["ejecucion_pct"])}% de ejecución; {fmt_number(abs(exe["diferencia_mediana_pp"]))} p.p. de diferencia.</p><span class="more">Ver detalle →</span></a>'
            f'<a class="budget-signal-card" href="/presupuesto/diagnostico/#territorio"><span class="eyebrow">Territorio</span><h3>Prioridad de lectura territorial</h3><strong>{html.escape(terr["nombre"])}</strong><p>{terr["dimensiones_debajo_caba"]} de 10 dimensiones debajo de CABA.</p><span class="more">Ver detalle →</span></a>'
        )
        source = re.sub(r'(<div class="budget-hub-signals" id="budget-hub-signals">).*?(</div></div></div></section>)', lambda m: m.group(1) + cards + m.group(2), source, count=1, flags=re.S)
    elif rel in {
        "/presupuesto/ejecucion/index.html",
        "/presupuesto/territorio/index.html",
        "/presupuesto/diagnostico/index.html",
    }:
        source = replace_id_text(source, "data-date", fmt_date(budget["generado"]))
    elif rel == "/presupuesto/descentralizacion/index.html":
        decentralization = load_json("deploy/site-overlay/assets/data/descentralizacion-comunas.json")
        source = replace_id_text(source, "data-date", fmt_date(decentralization["generated_at"]))
    return source


def compact_newsletter_hero(source: str) -> str:
    """Canonical compact HTML cover for every newsletter, including future editions."""
    if 'class="bol-sumario-toggle"' in source:
        return source
    match = re.search(r'<nav class="bol-sumario"[^>]*>.*?</nav>', source, flags=re.S)
    if not match:
        return source
    nav = match.group(0)
    source = source[:match.start()] + source[match.end():]
    details = ('<details class="bol-sumario-toggle">'
               '<summary>En este número · Ver sumario</summary>'
               + nav + '</details>')
    # Put the expandable index after both cover columns, so it never dictates
    # the height of an otherwise empty column. Closed by default, without JS.
    hero = re.search(r'<header class="bol-hero">.*?</header>', source, flags=re.S)
    if not hero:
        raise ValueError("Boletín sin portada canónica")
    end = source.rfind('</div>', hero.start(), hero.end())
    return source[:end] + details + source[end:]


def inject_analytics(source: str, rel: str) -> str:
    """Consent-gated loader on public content; keep private/auth flows uninstrumented."""
    if re.search(r'/(?:privado|private|admin|login|auth|newsletter|suscripcion|subscribe|unsubscribe|confirmar|baja)(?:/|$)', rel, re.I):
        return source
    if 'name="cepoes-analytics"' not in source:
        source = source.replace('</head>', '<meta name="cepoes-analytics" content="G-Z6E4BNZXMG">'
            '<link rel="stylesheet" href="/assets/analytics-cepoes.css?v=1">'
            '<script defer src="/assets/analytics-cepoes.js?v=1"></script></head>', 1)
    return source


def normalize_data_timestamp(source: str, rel: str) -> str:
    """Describe the processing timestamp without turning it into an editorial date.

    Data scripts update only #data-date, using the generated timestamp of their
    dataset. Several pages can legitimately share it. Publication dates and
    observation periods remain owned by their original metadata/indicators.
    """
    if not rel.startswith(("/observatorio/", "/territorio/", "/presupuesto/")):
        return source
    # Restrict the replacement to the label immediately preceding this exact
    # timestamp. Narrative mentions and dates of sources must remain unchanged.
    source = re.sub(
        r'Última\s+actualizaci(?:ó|&oacute;)n\s*:\s*(?=<[a-zA-Z0-9]+\b[^>]*\bid=["\']data-date["\'])',
        'Base procesada: ', source, count=1, flags=re.I,
    )
    pattern = r'(<[a-zA-Z0-9]+\b)(?=[^>]*\bid=["\']data-date["\'])([^>]*>)'
    def annotate(match: re.Match[str]) -> str:
        attrs = match.group(2)
        if 'data-date-role=' in attrs:
            return match.group(0)
        return (match.group(1) + ' data-date-role="processing"'
                ' title="Fecha de procesamiento de la base. Cada indicador conserva su período de referencia."'
                + attrs)
    return re.sub(pattern, annotate, source, count=1, flags=re.I)


def mark_latest_axis(source: str, site: Path) -> str:
    """Una novedad por eje, según la publicación más reciente de sus contenidos."""
    from html.parser import HTMLParser
    from urllib.parse import urlsplit
    class PublicationDate(HTMLParser):
        value = ""
        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "meta" and attrs.get("property") == "article:published_time":
                self.value = attrs.get("content", "")[:10]
    source = re.sub(r'<span class="axis-new">Nuevo</span>', '', source)
    reports = json.loads((ROOT / "deploy/reports-registry.json").read_text())
    dates = {r["url"]: r["period"] for r in reports["reports"]}
    cards = list(re.finditer(r'<article\b[^>]*class="[^\"]*\bia-topic-card\b[^\"]*"[^>]*>.*?</article>', source, re.S))
    candidates = []
    for card in cards:
        for route in re.findall(r'href="([^\"]+)"', card[0]):
            if not route.startswith('/') or urlsplit(route).query:
                continue
            published = dates.get(route, "")
            page = site / route.strip("/") / "index.html"
            if page.is_file():
                meta = PublicationDate(); meta.feed(page.read_text())
                if meta.value:
                    published = meta.value
            if re.fullmatch(r"\d{4}-\d{2}(?:-\d{2})?", published):
                candidates.append((published, -card.start()))
    if candidates:
        latest = -max(candidates)[1]
        at = source.index('>', latest) + 1
        source = source[:at] + '<span class="axis-new">Nuevo</span>' + source[at:]
    return source


def normalize_html(path: Path, site: Path) -> None:
    rel = "/" + path.relative_to(site).as_posix()
    if rel.startswith("/privado/"):
        return
    source = path.read_text(encoding="utf-8")
    source = inject_budget_2027_bridge(source, rel)
    source = inject_octubre_rosa_bridge(source, rel)
    source = ensure_site_fonts(source)
    source = inject_analytics(source, rel)
    if rel.startswith("/publicaciones/boletines/"):
        source = compact_newsletter_hero(source)
    # Product notes should lead to their own documented definitions. The
    # institutional footer is replaced with the canonical hub link below.
    method_sheets = {
        "/observatorio/index.html": "observatorio",
        "/territorio/equipamientos/index.html": "territorio",
        "/territorio/brechas/index.html": "brechas",
        "/territorio/endeudamiento/index.html": "endeudamiento",
        "/presupuesto/index.html": "presupuesto",
        "/legislatura/index.html": "legislatura",
        "/territorio/migraciones/index.html": "migraciones",
        "/observatorio/salud-mental/index.html": "salud-mental",
    }
    if rel in method_sheets:
        source = source.replace(
            'href="/cepoes/metodologia/"',
            f'href="/cepoes/metodologia/{method_sheets[rel]}/"',
        )
    source = re.sub(r'/assets/common(?:-r1)?\.js(?:\?v=\d+)?', '/assets/common-r1.js?v=259', source)
    source = re.sub(r'/assets/thematic-map\.js(?:\?v=\d+)?', '/assets/thematic-map.js?v=258', source)
    source = re.sub(r'/assets/brechas\.js(?:\?v=\d+)?', '/assets/brechas.js?v=258', source)
    source = re.sub(r'/assets/migraciones\.js(?:\?v=\d+)?', '/assets/migraciones.js?v=20261009', source)
    source = re.sub(r'/assets/salud-mental\.css(?:\?v=\d+)?', '/assets/salud-mental.css?v=3', source)
    source = re.sub(r'/assets/related\.js(?:\?v=\d+)?', '/assets/related.js?v=258', source)
    source = re.sub(r'/assets/informes-web\.css(?:\?v=\d+)?', '/assets/informes-web.css?v=3', source)
    source = source.replace('href="/observatorio/presupuesto/"', 'href="/presupuesto/ejecucion/"')
    source = source.replace('href="/territorio/presupuesto/"', 'href="/presupuesto/territorio/"')
    source = re.sub(r'/assets/endeudamiento\.js(?:\?v=\d+)?', '/assets/endeudamiento.js?v=232', source)
    source = re.sub(r'<link\b[^>]*href=["\']/assets/arquitectura\.css(?:\?[^"\']*)?["\'][^>]*>', '', source, flags=re.I)
    source = source.replace("</head>", f'<link href="{ARCHITECTURE_CSS}" rel="stylesheet"></head>', 1)
    if '/assets/favicon.svg' not in source:
        source = source.replace("</head>", '<link href="/assets/favicon.svg" rel="icon" type="image/svg+xml"></head>', 1)
    source = re.sub(r'<meta\s+(?:content=["\'][^"\']+["\']\s+name=["\']theme-color["\']|name=["\']theme-color["\']\s+content=["\'][^"\']+["\'])\s*/?>', "", source, flags=re.I)
    viewport = re.search(r'<meta\b[^>]*name=["\']viewport["\'][^>]*>', source, flags=re.I)
    if viewport:
        source = source[: viewport.end()] + f'<meta name="theme-color" content="{THEME_COLOR}">' + source[viewport.end():]
    canonical_nav = nav(active_for(path, site))
    source, nav_count = re.subn(r'<nav class="site-nav">.*?</nav>', canonical_nav, source, count=1, flags=re.S)
    if not nav_count and "<body" in source:
        source = re.sub(r'(<body\b[^>]*>)', r'\1' + canonical_nav, source, count=1, flags=re.I)

    contextual = None
    if rel.startswith("/territorio/"):
        contextual = territory_subnav(rel)
    elif rel.startswith("/presupuesto/"):
        contextual = budget_subnav(rel)
    elif rel.startswith("/publicaciones/"):
        active = "boletines" if rel.startswith("/publicaciones/boletines/") else "informes" if rel.startswith("/publicaciones/informes/") or "informe-" in rel else "notas" if rel.startswith("/publicaciones/notas/") else "publicaciones"
        contextual = editorial_subnav(active)
    elif rel.startswith("/prensa/"):
        contextual = editorial_subnav("prensa")
    elif rel == "/temas/index.html":
        contextual = editorial_subnav("temas")
    if contextual:
        source, subnav_count = re.subn(r'<nav\b[^>]*class=["\'][^"\']*\bsubnav\b[^"\']*["\'][^>]*>.*?</nav>', contextual, source, count=1, flags=re.S | re.I)
        if not subnav_count:
            source = source.replace(canonical_nav, canonical_nav + contextual, 1)
    source, footer_count = re.subn(r'<footer class="footer">.*?</footer>', FOOTER, source, count=1, flags=re.S)
    if not footer_count and "</body>" in source:
        source = source.replace("</body>", FOOTER + "</body>", 1)
    source = re.sub(r'<dialog\b[^>]*id=["\']site-search["\'][^>]*>.*?</dialog>', SEARCH, source, count=1, flags=re.S)
    if 'id="site-search"' not in source:
        source = source.replace('<footer class="footer">', SEARCH + '<footer class="footer">', 1)
    source = re.sub(r'(<a\b[^>]*href=["\']/territorio/equipamientos/(?:\?[^"\']*)?["\'][^>]*>)(?:Información territorial|Oferta territorial)(\s*→)?(</a>)', lambda m: m.group(1) + "Qué hay en tu barrio" + (m.group(2) or "") + m.group(3), source, flags=re.I)
    if rel == "/publicaciones/index.html":
        source = inject_editorial_bridge(source)
        source = re.sub(r'(<a\b[^>]*href=["\']/publicaciones/boletines/boletin-04-agosto-2026/["\'][^>]*>)Ver síntesis →(</a>)', r'\1Leer boletín web →\2', source, count=1)
        source = re.sub(r'(<a\b[^>]*href=["\']/publicaciones/informe-coyuntura-01-junio-2026/["\'][^>]*>)Ver síntesis →(</a>)', r'\1Leer informe web →\2', source, count=1)
        source = re.sub(r'<a\b[^>]*data-pdf-viewer=["\'][^"\']+["\'][^>]*>Leer online</a>', '', source, flags=re.S)
    canonical_routes = {
        "/presupuesto/ejecucion/index.html": "https://cepoes.org/presupuesto/ejecucion/",
        "/presupuesto/territorio/index.html": "https://cepoes.org/presupuesto/territorio/",
        "/presupuesto/descentralizacion/index.html": "https://cepoes.org/presupuesto/descentralizacion/",
    }
    if rel in canonical_routes:
        target = canonical_routes[rel]
        source = re.sub(
            r'<link\b(?=[^>]*\brel=["\']canonical["\'])[^>]*>',
            lambda m: re.sub(r'\bhref=["\'][^"\']+["\']', f'href="{target}"', m.group(0), count=1),
            source,
            count=1,
            flags=re.I,
        )
        source = re.sub(
            r'<meta\b(?=[^>]*\bproperty=["\']og:url["\'])[^>]*>',
            lambda m: re.sub(r'\bcontent=["\'][^"\']+["\']', f'content="{target}"', m.group(0), count=1),
            source,
            count=1,
            flags=re.I,
        )
    source = apply_fallbacks(source, rel)
    source = normalize_data_timestamp(source, rel)
    if rel == "/index.html":
        source = restructure_home(source)
    elif rel == "/propuestas/index.html":
        source = restructure_proposals(source)
    if rel in {"/territorio/index.html", "/publicaciones/index.html"}:
        entry = ('<section class="section alt" id="tierras-soberania-acceso"><div class="wrap">'
                 '<span class="eyebrow">Soberanía nacional</span><h2>Tierras y soberanía</h2>'
                 '<p>Más de 13 millones de hectáreas rurales extranjerizadas. Explorá la concentración territorial y por qué necesitamos recuperar la Ley de Tierras.</p>'
                 '<a class="btn btn-outline" href="/territorio/tierras-y-soberania/">Ver mapa e informe sobre extranjerización →</a></div></section>')
        source = re.sub(r'<section\b[^>]*id=["\']tierras-soberania-acceso["\'][^>]*>.*?</section>', '', source, flags=re.S)
        hero = re.search(r'<header\b[^>]*class=["\'][^"\']*page-hero[^"\']*["\'][^>]*>.*?</header>', source, flags=re.S)
        if hero:
            source = source[:hero.end()] + entry + source[hero.end():]
        else:
            source = source.replace('</main>', entry + '</main>', 1)
    if rel == "/territorio/index.html":
        entry = ('<section class="section alt" id="limpieza-urbana-acceso"><div class="wrap">'
                 '<span class="eyebrow">Problemas de la Ciudad</span><h2>Basura y limpieza: los reclamos de los barrios</h2>'
                 '<p>Reclamos vecinales, responsabilidades del Gobierno porteño y propuestas para mejorar la limpieza en todos los barrios.</p>'
                 '<a class="btn btn-outline" href="/territorio/limpieza-urbana/">Explorar limpieza urbana →</a></div></section>')
        source = re.sub(r'<section\b[^>]*id=["\']limpieza-urbana-acceso["\'][^>]*>.*?</section>', '', source, flags=re.S)
        hero = re.search(r'<header\b[^>]*class=["\'][^"\']*page-hero[^"\']*["\'][^>]*>.*?</header>', source, flags=re.S)
        if hero:
            source = source[:hero.end()] + entry + source[hero.end():]
    if rel == "/territorio/limpieza-urbana/index.html":
        for script_name in ("limpieza-urbana-model.js", "limpieza-urbana.js"):
            module_script = site / "assets" / script_name
            if module_script.is_file():
                revision = hashlib.sha256(module_script.read_bytes()).hexdigest()[:12]
                source = re.sub(r'(/assets/' + re.escape(script_name) + r")(?:\?[^\"']*)?",
                                lambda match: match[1] + "?v=" + revision, source)
    from deploy.ejes_publicos import prepare as prepare_axes
    source = prepare_axes(source, rel)
    if rel in {"/salud/index.html", "/educacion/index.html"}:
        source = mark_latest_axis(source, site)
    source = version_local_stylesheets(source, site)
    if rel == "/observatorio/produccion/industria/index.html":
        path.with_name("datos.csv").write_bytes(industria_csv(load_json("datos.json")))
    path.write_text(source, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("site", type=Path)
    args = parser.parse_args()
    site = args.site.resolve()
    if not (site / "index.html").is_file():
        raise SystemExit(f"No se encontró el sitio en {site}")
    import sys
    sys.path.insert(0, str(ROOT))
    from scripts.generar_newsletter_feed import generate
    generate(site)
    from scripts.generar_catalogo_boletines import generate as generate_bulletin_catalog
    generate_bulletin_catalog(site)
    prepare_canonical_routes(site)
    count = 0
    for path in site.rglob("*.html"):
        normalize_html(path, site)
        count += 1
    from deploy.ejes_publicos import audit as audit_axes, update_sitemaps
    update_sitemaps(site)
    print(f"Catálogo de ejes verificado: {audit_axes(site)}")
    from deploy.compartir_publicaciones import prepare as prepare_sharing
    shared = prepare_sharing(site, ROOT / "deploy/reports-registry.json")
    print(f"Piezas para compartir: {shared} páginas")
    print(f"Capa pública normalizada: {count} páginas HTML")


if __name__ == "__main__":
    main()






