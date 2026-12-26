"""Genera los iconos de Locky: una caja fuerte cuyo techo es el casco de Odín.

Uso (desde la raíz del proyecto):
    .venv/bin/pip install resvg-py pillow
    .venv/bin/python tools/make_icons.py

Escribe en src/locky/resources/:
    icon.svg            dibujo vectorial de referencia
    icon-<tamaño>.png   iPhone y iPad (cuadrado opaco: iOS redondea las esquinas)
    icon.icns           macOS (esquinas redondeadas y margen de macOS)
    icon.ico            Windows (esquinas redondeadas, casi sin margen)
    icon.png            512 px, vista previa
"""

import io
import struct
from pathlib import Path

import resvg_py
from PIL import Image

OUT = Path(__file__).resolve().parents[1] / "src" / "locky" / "resources"
IOS_SIZES = (20, 29, 40, 58, 60, 76, 80, 87, 120, 152, 167, 180, 640, 1024, 1280, 1920)
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
ICNS_TYPES = {
    b"icp4": 16,
    b"icp5": 32,
    b"ic07": 128,
    b"ic08": 256,
    b"ic09": 512,
    b"ic10": 1024,
    b"ic11": 32,
    b"ic12": 64,
    b"ic13": 256,
    b"ic14": 512,
}
# Hasta este tamaño se dibuja la versión simplificada, sin detalles finos.
SMALL = 40

# Paleta mate: grises planos, sin brillos ni reflejos metálicos.
BACKGROUND = "#24272C"
OUTLINE = "#17191C"
HORN = "#A5A39D"
HORN_SHADE = "#85837E"
HELMET = "#6A6F77"
BAND = "#454A51"
BODY = "#535860"
DOOR = "#3D4147"
PLATE = "#868B92"

# Eje del cuerno izquierdo (curva de Bézier): nace en el frente del casco, se abre
# hacia fuera, sube y la punta se curva hacia dentro.
HORN_AXIS = ((416, 446), (256, 404), (62, 168), (322, 96))


def horn_path(half_width, shade=False, steps=48):
    """Contorno de un cuerno que se afila hacia la punta.

    ``half_width`` es la mitad del grosor en la base. Con ``shade`` se obtiene solo
    la franja exterior en sombra, que nace fina en la base y se va ensanchando.
    """
    outer_side, inner_side = [], []
    p0, p1, p2, p3 = HORN_AXIS
    for step in range(steps + 1):
        t = step / steps
        u = 1 - t
        x, y = (
            u**3 * a + 3 * u * u * t * b + 3 * u * t * t * c + t**3 * d
            for a, b, c, d in zip(p0, p1, p2, p3, strict=True)
        )
        dx, dy = (
            3 * u * u * (b - a) + 6 * u * t * (c - b) + 3 * t * t * (d - c)
            for a, b, c, d in zip(p0, p1, p2, p3, strict=True)
        )
        length = (dx * dx + dy * dy) ** 0.5
        width = half_width * (1 - t) ** 0.7
        nx, ny = dy / length * width, -dx / length * width
        inner = -1 + 0.95 * min(t / 0.4, 1) if shade else 1
        outer_side.append((x + nx, y + ny))
        inner_side.append((x - nx * inner, y - ny * inner))
    points = outer_side + inner_side[::-1]
    return "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in points) + " Z"


def artwork(small):
    """Dibujo sobre un lienzo de 1024, sin fondo."""
    width = 66 if small else 56
    horn = f"""
  <ellipse cx="410" cy="446" rx="{width + 18}" ry="{width + 12}" fill="{BAND}"/>
  <circle cx="416" cy="446" r="{width}" fill="{HORN}"/>
  <path d="{horn_path(width)}" fill="{HORN}"/>
"""
    if not small:
        horn += f'<path d="{horn_path(width, shade=True)}" fill="{HORN_SHADE}"/>'
    details = "" if small else f"""
  <!-- Bisagras de la puerta -->
  <rect x="262" y="626" width="34" height="66" rx="12" fill="{PLATE}"/>
  <rect x="262" y="768" width="34" height="66" rx="12" fill="{PLATE}"/>
"""
    plate_radius, hole_radius, slot = (122, 56, 44) if small else (100, 36, 24)
    return f"""
  <!-- Patas y cuerpo de la caja -->
  <rect x="290" y="874" width="96" height="50" rx="14" fill="{BAND}"/>
  <rect x="638" y="874" width="96" height="50" rx="14" fill="{BAND}"/>
  <path d="M242 520 H782 V852 Q782 896 738 896 H286 Q242 896 242 852 Z" fill="{BODY}"/>
  <rect x="290" y="590" width="444" height="268" rx="28" fill="{DOOR}"/>
  <!-- Casco: casquete bajo y liso con reborde fino -->
  <path d="M236 524 C236 384 356 300 512 300 C668 300 788 384 788 524 Z" fill="{HELMET}"/>
  <rect x="218" y="506" width="588" height="46" rx="23" fill="{BAND}"/>
  {horn}
  <g transform="matrix(-1 0 0 1 1024 0)">{horn}</g>
  {details}
  <!-- Ojo de la cerradura -->
  <circle cx="512" cy="724" r="{plate_radius}" fill="{PLATE}"/>
  <circle cx="512" cy="{724 - hole_radius * 0.6}" r="{hole_radius}" fill="{OUTLINE}"/>
  <path d="M{512 - slot * 0.6} 714 H{512 + slot * 0.6} L{512 + slot * 1.5} {724 + hole_radius * 1.6}
           H{512 - slot * 1.5} Z" fill="{OUTLINE}"/>
"""


def svg(small=False, margin=0, radius=0, zoom=0.94):
    """Icono completo: ``margin`` es el borde transparente y ``zoom`` el del dibujo."""
    side = 1024 - 2 * margin
    scale = side / 1024 * zoom
    # El dibujo ocupa de y=80 a y=924: se centra en el lienzo.
    x, y = 512 - 512 * scale, 512 - 502 * scale
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">
  <rect x="{margin}" y="{margin}" width="{side}" height="{side}" rx="{radius}" fill="{BACKGROUND}"/>
  <g transform="translate({x:.2f} {y:.2f}) scale({scale:.4f})">{artwork(small)}</g>
</svg>
"""


def render(size, **options):
    small = size <= SMALL
    # Se dibuja más grande y se reduce para que los bordes queden limpios.
    work = max(size, min(size * 8, 1024))
    data = resvg_py.svg_to_bytes(
        svg_string=svg(small, zoom=1.04 if small else 0.94, **options),
        width=work,
        height=work,
    )
    image = Image.open(io.BytesIO(bytes(data))).convert("RGBA")
    return image.resize((size, size), Image.LANCZOS)


def png_bytes(image):
    buffer = io.BytesIO()
    image.save(buffer, "PNG", optimize=True)
    return buffer.getvalue()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    macos = {"margin": 100, "radius": 185}
    windows = {"margin": 16, "radius": 160}

    (OUT / "icon.svg").write_text(svg(), "utf-8")
    render(512, **macos).save(OUT / "icon.png")
    for size in IOS_SIZES:
        # La App Store rechaza iconos con transparencia.
        render(size).convert("RGB").save(OUT / f"icon-{size}.png", optimize=True)

    icons = [render(size, **windows) for size in ICO_SIZES]
    icons[-1].save(
        OUT / "icon.ico",
        sizes=[(size, size) for size in ICO_SIZES],
        append_images=icons[:-1],
    )

    chunks = b""
    for kind, size in ICNS_TYPES.items():
        data = png_bytes(render(size, **macos))
        chunks += kind + struct.pack(">I", len(data) + 8) + data
    (OUT / "icon.icns").write_bytes(
        b"icns" + struct.pack(">I", len(chunks) + 8) + chunks
    )
    print(f"Iconos generados en {OUT}")


if __name__ == "__main__":
    main()
