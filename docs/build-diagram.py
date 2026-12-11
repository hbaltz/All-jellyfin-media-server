# ruff: noqa: E501  (SVG markup stays on one line per element so it reads like the drawing)
"""Build docs/architecture.svg from the logos in docs/logos.

GitHub shows the SVG as an image, which cannot load outside files, so every logo is embedded as base64.
Boxes sit on a fixed grid of columns and rows, and every arrow is horizontal or vertical.

Usage: python3 docs/build-diagram.py
"""

import base64
import sys
from pathlib import Path

REPO = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
LOGOS = REPO / "docs" / "logos"

# Grid: every box sits in one column and one row, every arrow is horizontal or vertical.
COLUMN_X = {"c1": 245, "c2": 465, "c3": 695}
BOX_WIDTH, BOX_HEIGHT = 180, 66


def logo_uri(name: str) -> str:
    """Read a logo from docs/logos as a data URI.

    Args:
        name: File name without its extension.

    Returns:
        The logo as a base64 data URI.
    """
    path = next(LOGOS.glob(f"{name}.*"))
    mime = "image/png" if path.suffix == ".png" else "image/svg+xml"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"


GLYPHS = {  # small drawings for the boxes that have no product logo, in a 32x32 tile
    "devices": '<rect x="6" y="9" width="16" height="11" rx="1.5"/><path d="M3 23h22"/><rect x="21" y="12" width="8" height="13" rx="1.5"/>',
    "library": '<path d="M5 9h8l2 2h12v13H5z"/><path d="M14 14.5v6l5-3z" class="glyph-fill"/>',
    "downloads": '<path d="M16 5v12m-5-5 5 5 5-5"/><path d="M6 19v5h20v-5"/>',
    "globe": '<circle cx="16" cy="16" r="10"/><path d="M6 16h20M16 6c-4 5-4 15 0 20m0-20c4 5 4 15 0 20"/>',
    "clock": '<circle cx="16" cy="16" r="10"/><path d="M16 10v6l4 3"/>',
    "sync": '<path d="M24 13a8.5 8.5 0 0 0-15-3M8 19a8.5 8.5 0 0 0 15 3"/><path d="M9 5v5h5M23 27v-5h-5"/>',
}


def tile(x: float, y: float, logos: list[str] | None = None, glyph: str | None = None, size: float = 32) -> str:
    """Draw a white rounded tile holding one logo, two overlapping logos, or a drawn glyph.

    Args:
        x: Left edge.
        y: Top edge.
        logos: One or two logo names; two are drawn overlapping, corner to corner.
        glyph: Name of a drawing in GLYPHS, for boxes without a product logo.
        size: Width and height of the tile.

    Returns:
        The SVG markup.
    """
    parts = [f'<rect class="tile" x="{x}" y="{y}" width="{size}" height="{size}" rx="{size * 0.25}"/>']
    if logos and len(logos) == 1:
        pad = size * 0.14
        parts.append(
            f'<image x="{x + pad}" y="{y + pad}" width="{size - 2 * pad}" height="{size - 2 * pad}" href="{logo_uri(logos[0])}"/>'
        )
    elif logos:
        small = size * 0.56
        parts.append(f'<image x="{x + 2}" y="{y + 2}" width="{small}" height="{small}" href="{logo_uri(logos[0])}"/>')
        parts.append(
            f'<image x="{x + size - small - 2}" y="{y + size - small - 2}" width="{small}" height="{small}" href="{logo_uri(logos[1])}"/>'
        )
    elif glyph:
        scale = size / 32
        parts.append(f'<g class="glyph" transform="translate({x} {y}) scale({scale})">{GLYPHS[glyph]}</g>')
    return "".join(parts)


def card(
    x: float,
    y: float,
    title: str,
    lines: list[str],
    logos: list[str] | None = None,
    glyph: str | None = None,
    width: float = BOX_WIDTH,
    height: float = BOX_HEIGHT,
    css: str = "card",
) -> str:
    """Draw a box with its tile on the left, a title and one or two lines of detail.

    Args:
        x: Left edge.
        y: Top edge.
        title: Bold first line.
        lines: Detail lines under the title.
        logos: Logo names for the tile.
        glyph: Glyph name for the tile, when there is no logo.
        width: Box width.
        height: Box height.
        css: CSS classes of the box.

    Returns:
        The SVG markup.
    """
    center_y = y + height / 2
    text_y = center_y - 4 - 7 * (len(lines) - 1)
    out = [
        f'<rect class="{css}" x="{x}" y="{y}" width="{width}" height="{height}" rx="12" filter="url(#shadow)"/>',
        tile(x + 12, center_y - 16, logos, glyph),
        f'<text class="title" x="{x + 54}" y="{text_y}">{title}</text>',
    ]
    for index, line in enumerate(lines):
        out.append(f'<text class="detail" x="{x + 54}" y="{text_y + 17 + 14 * index}">{line}</text>')
    return "".join(out)


def arrow(path: str, kind: str = "flow") -> str:
    """Draw an arrow along an SVG path.

    Args:
        path: Path data, made of horizontal and vertical moves only.
        kind: Line style: flow, tunnel, file or helper.

    Returns:
        The SVG markup.
    """
    return f'<path class="{kind}" d="{path}" marker-end="url(#head-{kind})"/>'


def badge(x: float, y: float, number: int, radius: float = 9) -> str:
    """Draw a numbered step badge.

    Args:
        x: Center x.
        y: Center y.
        number: Step number.
        radius: Circle radius.

    Returns:
        The SVG markup.
    """
    return (
        f'<circle class="badge" cx="{x}" cy="{y}" r="{radius}"/>'
        f'<text class="badge-text" x="{x}" y="{y + 3.8}" text-anchor="middle">{number}</text>'
    )


c1, c2, c3 = COLUMN_X["c1"], COLUMN_X["c2"], COLUMN_X["c3"]
c4, c4_width = 935, 160
row1, row3 = 100, 312  # main rows; row 3 holds Jellyfin, qBittorrent and ProtonVPN on one line
row4 = 500

body = []
# Zones
body.append('<rect class="host" x="208" y="76" width="687" height="632" rx="18"/>')
body.append('<text class="zone-label" x="245" y="93">media-server · Docker host</text>')
body.append('<rect class="vpn-zone" x="452" y="282" width="206" height="162" rx="14"/>')
body.append(tile(462, 288, ["gluetun"], size=20))
body.append('<text class="vpn-label" x="488" y="303">Gluetun · kill switch</text>')
body.append('<rect class="disk-zone" x="232" y="474" width="426" height="132" rx="14"/>')
body.append(
    '<text class="disk-label" x="445" y="594" text-anchor="middle">one disk · imports are hardlinks, no extra space</text>'
)
body.append('<rect class="ts-zone" x="196" y="96" width="26" height="296" rx="13"/>')
body.append(tile(198, 150, ["tailscale"], size=22))
body.append('<text class="ts-label" transform="translate(214 240) rotate(-90)" text-anchor="middle">Tailscale</text>')
body.append(f'<text class="zone-label" x="{c4 + c4_width / 2}" y="92" text-anchor="middle">Internet</text>')

# You
body.append('<rect class="card" x="20" y="100" width="150" height="278" rx="14" filter="url(#shadow)"/>')
body.append(tile(71, 190, glyph="devices", size=48))
body.append('<text class="title" x="95" y="264" text-anchor="middle">You</text>')
body.append('<text class="detail" x="95" y="283" text-anchor="middle">browser · TV · phone</text>')
body.append('<text class="mono" x="95" y="302" text-anchor="middle">http://media-server</text>')

# Boxes
body.append(card(c1, row1, "Seerr", ["requests · :5055"], ["seerr"]))
body.append(card(c2, row1, "Sonarr · Radarr", ["TV shows · movies"], ["sonarr", "radarr"]))
body.append(card(c3, row1, "Prowlarr", ["indexer manager"], ["prowlarr"]))
body.append(card(c3, 192, "Byparr", ["Cloudflare solver"], ["byparr"], height=54))
body.append(card(c4, row1, "Trackers", ["public indexers"], glyph="globe", width=c4_width))
body.append(card(c1, row3, "Jellyfin", ["streams · :8096"], ["jellyfin"]))
body.append(card(c2, row3, "qBittorrent", ["torrents · :8080"], ["qbittorrent"]))
body.append(card(c2, 390, "qbit-port-sync", ["forwarded port"], glyph="sync", height=46))
body.append(
    card(
        c4,
        300,
        "ProtonVPN",
        ["WireGuard · FR", "port forwarded"],
        ["protonvpn"],
        width=c4_width,
        height=90,
        css="card vpn-card",
    )
)
body.append(card(c3, 392, "Cleanuparr", ["stuck downloads"], ["cleanuparr"], height=60))
body.append(card(c1, row4, "Library", ["movies · tv"], glyph="library"))
body.append(card(c2, row4, "Downloads", ["seeded torrents"], glyph="downloads"))
body.append(card(c3, row4, "cron", ["update at boot", "indexer janitor · 6 h"], glyph="clock"))
body.append(card(c1, 630, "Subtitles", ["Bazarr · Translatarr"], ["bazarr", "translatarr"], height=60))

# Arrows: request, search, download, import, stream
body.append(arrow("M170,133 H243"))
body.append(arrow("M425,133 H463"))
body.append(arrow("M645,133 H693"))
body.append(arrow("M875,133 H933"))
body.append(arrow("M630,166 V310"))
body.append(arrow("M645,345 H933", "tunnel"))
body.append('<text class="tunnel-label" x="790" y="335" text-anchor="middle">WireGuard tunnel only</text>')
body.append(arrow("M555,444 V498", "file"))
body.append(arrow("M465,533 H427", "file"))
body.append(arrow("M335,500 V380"))
body.append(arrow("M245,345 H172"))
# Helpers
body.append(arrow("M785,166 V190", "helper"))
body.append(arrow("M875,219 H1015 V168", "helper"))
body.append(arrow("M695,422 H660", "helper"))
body.append(arrow("M270,630 V568", "helper"))

# Step badges on the arrows
body += [badge(445, 117, 1), badge(670, 117, 2), badge(646, 244, 3), badge(446, 517, 4), badge(351, 440, 5)]

# Legend, in the Internet column below ProtonVPN
legend = ['<text class="zone-label" x="935" y="470">Steps</text>']
for index, label in enumerate(["request", "search", "download via VPN", "hardlink import", "stream"]):
    y = 492 + 22 * index
    legend += [badge(944, y, index + 1, 8), f'<text class="detail" x="960" y="{y + 4}">{label}</text>']
legend.append('<text class="zone-label" x="935" y="622">Lines</text>')
for index, (kind, label) in enumerate(
    [("flow", "requests, streaming"), ("tunnel", "VPN tunnel"), ("file", "files on disk"), ("helper", "helpers")]
):
    y = 640 + 20 * index
    legend += [
        f'<path class="{kind}" d="M935,{y} H961" marker-end="url(#head-{kind})"/>',
        f'<text class="detail" x="970" y="{y + 4}">{label}</text>',
    ]
body += legend

STYLE = """
text { font-family: system-ui, -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
.bg { fill: #ffffff; }
.host { fill: #f6f8fa; stroke: #d8dee4; stroke-width: 1; }
.card { fill: #ffffff; stroke: #d0d7de; stroke-width: 1; }
.vpn-card { fill: #f0fbf4; stroke: #8fd3a5; }
.tile { fill: #ffffff; stroke: #e4e8ec; stroke-width: 1; }
.glyph { fill: none; stroke: #57606a; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
.glyph .glyph-fill { fill: #57606a; stroke: none; }
.vpn-zone { fill: #eefaf2; stroke: #2da44e; stroke-width: 1.3; stroke-dasharray: 6 4; }
.disk-zone { fill: #fff8e5; stroke: #d4a72c; stroke-width: 1.2; }
.ts-zone { fill: #eef0ff; stroke: #8c95f2; stroke-width: 1.2; }
.heading { fill: #1f2328; font-size: 20px; font-weight: 700; }
.subheading { fill: #59636e; font-size: 13px; }
.title { fill: #1f2328; font-size: 14px; font-weight: 600; }
.detail { fill: #59636e; font-size: 11.5px; }
.mono { fill: #3b44c4; font-size: 11.5px; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
.zone-label { fill: #59636e; font-size: 11.5px; font-weight: 700; letter-spacing: .04em; }
.vpn-label, .tunnel-label { fill: #1a7f37; font-size: 11.5px; font-weight: 600; }
.disk-label { fill: #9a6700; font-size: 11.5px; font-weight: 600; }
.ts-label { fill: #3b44c4; font-size: 11.5px; font-weight: 700; letter-spacing: .06em; }
.flow { fill: none; stroke: #0969da; stroke-width: 2; }
.tunnel { fill: none; stroke: #1a7f37; stroke-width: 3; }
.file { fill: none; stroke: #bf8700; stroke-width: 2.2; }
.helper { fill: none; stroke: #8c959f; stroke-width: 1.5; stroke-dasharray: 4 3; }
.head-flow { fill: #0969da; } .head-tunnel { fill: #1a7f37; } .head-file { fill: #bf8700; } .head-helper { fill: #8c959f; }
.badge { fill: #0969da; stroke: #ffffff; stroke-width: 2; }
.badge-text { fill: #ffffff; font-size: 10.5px; font-weight: 700; }
@media (prefers-color-scheme: dark) {
  .bg { fill: #0d1117; }
  .host { fill: #151b23; stroke: #30363d; }
  .card { fill: #1c2128; stroke: #3d444d; }
  .vpn-card { fill: #12261b; stroke: #2f6f43; }
  .tile { stroke: #3d444d; }
  .vpn-zone { fill: #0f2418; stroke: #3fb950; }
  .disk-zone { fill: #261d0b; stroke: #d29922; }
  .ts-zone { fill: #1a1d3a; stroke: #7c86ff; }
  .heading, .title { fill: #e6edf3; }
  .subheading, .detail, .zone-label { fill: #9198a1; }
  .mono, .ts-label { fill: #a5adff; }
  .vpn-label, .tunnel-label { fill: #3fb950; }
  .disk-label { fill: #d29922; }
  .flow { stroke: #4493f8; } .tunnel { stroke: #3fb950; } .file { stroke: #d29922; } .helper { stroke: #6e7681; }
  .head-flow { fill: #4493f8; } .head-tunnel { fill: #3fb950; } .head-file { fill: #d29922; } .head-helper { fill: #6e7681; }
  .badge { fill: #4493f8; stroke: #0d1117; } .badge-text { fill: #0d1117; }
}
"""

MARKERS = "".join(
    f'<marker id="head-{kind}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="{size}" markerHeight="{size}" '
    f'orient="auto-start-reverse" markerUnits="userSpaceOnUse"><path class="head-{kind}" d="M0,0 L10,5 L0,10 L2.5,5 z"/></marker>'
    for kind, size in (("flow", 10), ("tunnel", 12), ("file", 11), ("helper", 8))
)

DESC = (
    "You reach Seerr and Jellyfin over Tailscale. Seerr sends requests to Sonarr and Radarr, which search public "
    "trackers through Prowlarr (Byparr solves Cloudflare challenges) and send torrents to qBittorrent. qBittorrent "
    "runs inside Gluetun's network and reaches the Internet only through the ProtonVPN WireGuard tunnel. Finished "
    "downloads are hardlinked into the library on the same disk and Jellyfin streams them. Bazarr and Translatarr "
    "add subtitles, Cleanuparr removes stuck downloads, and cron updates the stack and looks after the indexers."
)

svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 730" width="1120" height="730" role="img" aria-labelledby="t d">
<title id="t">media-server media server architecture</title>
<desc id="d">{DESC}</desc>
<style>{STYLE}</style>
<defs>{MARKERS}
<filter id="shadow" x="-10%" y="-10%" width="120%" height="130%"><feGaussianBlur in="SourceAlpha" stdDeviation="2"/><feOffset dy="1.5"/><feComponentTransfer><feFuncA type="linear" slope=".12"/></feComponentTransfer><feMerge><feMergeNode/><feMergeNode in="SourceGraphic"/></feMerge></filter>
</defs>
<rect class="bg" width="1120" height="730"/>
<text class="heading" x="20" y="36">media-server</text>
<text class="subheading" x="20" y="57">how a request becomes something to watch</text>
<g transform="translate(0 12)">
{chr(10).join(body)}
</g>
</svg>
"""
output = REPO / "docs" / "architecture.svg"
output.write_text(svg)
print(f"{output} {len(svg) // 1024} KB")
