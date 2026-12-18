"""Draws the logo, the animated banner, the state strip and the click-marker figure. Run: python3 docs/assets/generate.py

The colours and the V shape match src/vexo/overlay/Vexo.qml. Output is plain SVG, no fonts or images to download."""

from pathlib import Path

HERE = Path(__file__).parent
ICON = HERE.parent.parent / "src" / "vexo" / "assets" / "vexo.svg"

COLORS = {  # the same three-stop palettes as the overlay
    "listening": ("#35e0d0", "#8a6bff", "#ff6f91"),
    "asking": ("#ff9a62", "#ff6f91", "#c85bff"),
    "working": ("#ffd166", "#ffb347", "#ff7a45"),
    "muted": ("#8b8b98", "#8b8b98", "#8b8b98"),
}
BARS, STEP, WIDTH = 7, 14, 8


def mix(a: str, b: str, t: float) -> str:
    x, y = [[int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in (a, b)]
    return "#" + "".join(f"{round(p + (q - p) * t):02x}" for p, q in zip(x, y))


def bar_color(state: str, i: int) -> str:
    a, b, c = COLORS[state]
    t = i / (BARS - 1)
    return mix(a, b, t * 2) if t < 0.5 else mix(b, c, (t - 0.5) * 2)


def v_bars(x: float, y: float, state: str, heights=(26, 20, 16, 14, 16, 20, 26), animate=False, begin=0.0) -> str:
    """Seven rounded bars whose middles sit on a V: the outer bars high, the middle one low."""
    out = []
    for i, h in enumerate(heights):
        cy = y + 24 - abs(i - 3) * 6  # the middle bar sits lowest, the outer bars highest: a V
        rx = x + i * STEP
        anim = ""
        if animate:
            peak, dur = h + 12 + (i % 3) * 3, 0.9 + (i * 0.17) % 0.5
            vals = f"{h};{peak};{h - 4};{peak - 5};{h}"
            ys = ";".join(f"{cy - float(v) / 2:.1f}" for v in vals.split(";"))
            anim = (f'<animate attributeName="height" values="{vals}" dur="{dur:.2f}s" repeatCount="indefinite"/>'
                    f'<animate attributeName="y" values="{ys}" dur="{dur:.2f}s" repeatCount="indefinite"/>')
        out.append(f'<rect x="{rx}" y="{cy - h / 2:.1f}" width="{WIDTH}" height="{h}" rx="{WIDTH / 2}" '
                   f'fill="{bar_color(state, i)}">{anim}</rect>')
    return "".join(out)


def icon() -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128" role="img" aria-label="Vexo">
  <rect width="128" height="128" rx="28" fill="#12131f"/>
  <g transform="translate(18 52) scale(1.0)">{v_bars(0, 0, "listening", (34, 26, 20, 18, 20, 26, 34))}</g>
</svg>
"""


def banner() -> str:
    # one 12 s loop: listening (0-4 s), working (4-8 s), a reply (8-12 s)
    labels = [("Listening", "listening", 0), ("Working: opening firefox", "working", 1), ("Done. Firefox is open.", "listening", 2)]
    texts = ""
    for text, state, slot in labels:
        t0, t1 = slot / 3, (slot + 1) / 3
        eps = 0.015
        kt = sorted({0, max(0, t0 - eps), t0, max(t0, t1 - eps), min(1, t1), 1})
        vals = ";".join("1" if t0 <= k < t1 - 1e-9 or (k == t0) else "0" for k in kt)
        texts += (f'<text x="682" y="157" font-size="21" font-weight="600" fill="{bar_color(state, 0)}" opacity="{1 if slot == 0 else 0}">{text}'
                  f'<animate attributeName="opacity" values="{vals}" keyTimes="{";".join(f"{k:.3f}" for k in kt)}" '
                  f'dur="12s" repeatCount="indefinite" calcMode="discrete"/></text>')
    working = v_bars(566, 136, "working", animate=True)
    listening = v_bars(566, 136, "listening", animate=True)

    def swap(state: str) -> str:
        """Shows the listening bars, then the working bars, then the listening bars again."""
        values = "1;0;1;1" if state == "listening" else "0;1;0;0"
        return (f'<animate attributeName="opacity" values="{values}" keyTimes="0;0.333;0.667;1" dur="12s" '
                'repeatCount="indefinite" calcMode="discrete"/>')

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 300" width="1000" height="300" role="img"
     aria-label="Vexo: hands-free voice control for Linux. An illustration of the overlay: a V of sound bars that listens, works and answers.">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0d0f1a"/><stop offset="1" stop-color="#1a1633"/></linearGradient>
    <linearGradient id="word" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#35e0d0"/><stop offset=".55" stop-color="#8a6bff"/><stop offset="1" stop-color="#ff6f91"/></linearGradient>
    <radialGradient id="glow" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#8a6bff" stop-opacity=".35"/><stop offset="1" stop-color="#8a6bff" stop-opacity="0"/></radialGradient>
  </defs>
  <rect width="1000" height="300" rx="26" fill="url(#bg)"/>
  <ellipse cx="760" cy="150" rx="260" ry="130" fill="url(#glow)"/>
  <g font-family="Inter, 'Segoe UI', system-ui, -apple-system, sans-serif">
    <text x="56" y="150" font-size="92" font-weight="800" fill="url(#word)" letter-spacing="-2">Vexo</text>
    <text x="60" y="196" font-size="25" fill="#c9cbe0">Talk to your Linux desktop. Hands-free.</text>
    <text x="60" y="232" font-size="17" fill="#8b8da8">Fast local commands · any AI model · only your voice wakes it</text>
    <rect x="530" y="100" width="420" height="100" rx="50" fill="#0b0c16" stroke="#8a6bff" stroke-opacity=".55" stroke-width="2"/>
    <g>{listening}{swap("listening")}</g><g opacity="0">{working}{swap("working")}</g>
    {texts}
    <text x="740" y="232" font-size="13" fill="#6b6d86" text-anchor="middle">Illustration of the overlay, not a recording</text>
  </g>
</svg>
"""


def states() -> str:
    cards = [("Asleep", "hidden", "muted", 0.0), ("Listening", "bars follow your voice", "listening", 1),
             ("Working", "what it is doing", "working", 1), ("Asking", "waits for yes or no", "asking", 1),
             ("Muted", "ignores commands", "muted", 1)]
    out = []
    for n, (title, sub, state, _) in enumerate(cards):
        x = 12 + n * 196
        ghost = ' opacity=".35"' if title == "Asleep" else ""
        out.append(f'<g transform="translate({x} 12)"><rect width="184" height="116" rx="18" fill="#0f1020" stroke="{bar_color(state, 3)}" '
                   f'stroke-opacity=".5"/><g transform="translate(34 24) scale(.82)"{ghost}>{v_bars(0, 6, state)}</g>'
                   f'<text x="92" y="82" font-size="16" font-weight="700" fill="#eceefa" text-anchor="middle">{title}</text>'
                   f'<text x="92" y="102" font-size="12" fill="#9496b0" text-anchor="middle">{sub}</text></g>')
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 996 140" width="996" height="140" role="img" '
            'aria-label="The five states of the V overlay: asleep, listening, working, asking, muted">'
            '<g font-family="Inter, \'Segoe UI\', system-ui, sans-serif">' + "".join(out) + "</g></svg>\n")


def marker() -> str:
    """The click marker: a cursor arrow glides onto a button, presses, and fades. An illustration, not a recording."""
    arrow = "M0,0 L0,17 L4.4,13 L7.4,20 L10.2,18.8 L7.3,12 L12.6,12 Z"
    tx, ty = 780, 150  # the tip lands here: the middle of the button
    keys = 'keyTimes="0;.22;.5;.62;.78;1" dur="4.2s" repeatCount="indefinite"'
    glide = (f'<animateTransform attributeName="transform" type="translate" {keys} calcMode="spline" '
             f'keySplines=".2 .7 .2 1;0 0 1 1;0 0 1 1;0 0 1 1;0 0 1 1" '
             f'values="{tx - 120} {ty - 70};{tx} {ty};{tx} {ty};{tx} {ty};{tx} {ty};{tx - 120} {ty - 70}"/>')
    fade = f'<animate attributeName="opacity" {keys} values="0;1;1;1;0;0"/>'
    press = ('<animateTransform attributeName="transform" type="scale" additive="sum" keyTimes="0;.5;.56;.62;1" dur="4.2s" '
             'repeatCount="indefinite" values="1.7;1.7;1.4;1.7;1.7"/>')
    flash = ('<animate attributeName="fill" keyTimes="0;.5;.56;.8;1" dur="4.2s" repeatCount="indefinite" '
             'values="#2a2c52;#2a2c52;#3d3f7a;#2a2c52;#2a2c52"/>')
    pill = (f'<g transform="translate(383 16)"><rect width="230" height="52" rx="22" fill="#0b0c18" stroke="{bar_color("working", 3)}" '
            f'stroke-opacity=".7"/><g transform="translate(18 8) scale(.62)">{v_bars(0, 6, "working", animate=True)}</g>'
            f'<text x="104" y="24" font-size="11" font-weight="700" letter-spacing="1.5" fill="{bar_color("working", 3)}">WORKING</text>'
            '<text x="104" y="40" font-size="12" fill="#eceefa">Clicking Continue</text></g>')
    window = ('<g transform="translate(40 84)"><rect width="916" height="170" rx="14" fill="#10111f" stroke="#26284a"/>'
              '<circle cx="24" cy="22" r="5" fill="#ff6f91"/><circle cx="42" cy="22" r="5" fill="#ffd166"/>'
              '<circle cx="60" cy="22" r="5" fill="#35e0d0"/>'
              '<rect x="48" y="64" width="360" height="12" rx="6" fill="#1c1e3a"/><rect x="48" y="90" width="520" height="12" rx="6" fill="#1c1e3a"/>'
              '<rect x="48" y="116" width="300" height="12" rx="6" fill="#1c1e3a"/>'
              f'<rect x="{tx - 40 - 75}" y="{ty - 84 - 22}" width="150" height="44" rx="11" fill="#2a2c52" stroke="#8a6bff" stroke-opacity=".6">{flash}</rect>'
              f'<text x="{tx - 40}" y="{ty - 84 + 5}" font-size="15" font-weight="600" fill="#eceefa" text-anchor="middle">Continue</text></g>')
    cursor = (f'<g><g>{glide}{fade}<g transform="scale(1.7)">{press}'
              f'<path d="{arrow}" transform="translate(2 3)" fill="#000" fill-opacity=".35"/>'
              f'<path d="{arrow}" fill="url(#cg)" stroke="#fff" stroke-width="1.4" stroke-linejoin="round"/></g></g></g>')
    defs = ('<defs><linearGradient id="cg" x1="0" y1="0" x2="13" y2="20" gradientUnits="userSpaceOnUse">'
            '<stop offset="0" stop-color="#35e0d0"/><stop offset=".55" stop-color="#8a6bff"/><stop offset="1" stop-color="#ff6f91"/>'
            '</linearGradient></defs>')
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 996 274" width="996" height="274" role="img" '
            'aria-label="Illustration: a cursor arrow glides onto the button the AI is about to click, while the V says Working">'
            f'{defs}<g font-family="Inter, \'Segoe UI\', system-ui, sans-serif"><rect width="996" height="274" rx="20" fill="#080912"/>'
            f'{pill}{window}{cursor}'
            '<text x="978" y="262" font-size="11" fill="#6c6e8c" text-anchor="end">illustration of the click marker</text></g></svg>\n')


if __name__ == "__main__":
    ICON.write_text(icon())
    (HERE / "banner.svg").write_text(banner())
    (HERE / "states.svg").write_text(states())
    (HERE / "marker.svg").write_text(marker())
    print("wrote", ICON.name, "banner.svg", "states.svg", "marker.svg")
