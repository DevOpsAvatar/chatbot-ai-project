"""Builds architecture.drawio, architecture.png and architecture.gif from one layout.
Run: python3 docs/architecture/generate.py   (needs Pillow)"""
from pathlib import Path
from xml.sax.saxutils import quoteattr

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).parent
W, H = 1600, 1000
COL = {"edge": "#ede7f6", "net": "#fff3e0", "k8s": "#e3f2fd", "data": "#e8f5e9", "ci": "#fce4ec", "ops": "#f5f5f5"}

GROUPS = [  # id, label, x, y, w, h, stroke
    ("vpc", "VPC 10.0.0.0/16 (us-east-1)", 250, 190, 1060, 600, "#6a1b9a"),
    ("aza", "Availability Zone A", 270, 230, 500, 540, "#90a4ae"),
    ("azb", "Availability Zone B", 790, 230, 500, 540, "#90a4ae"),
    ("eks", "EKS: chatbot-dev | chatbot-staging | chatbot-prod (prod pods shown)", 285, 420, 990, 160, "#1565c0"),
]
NODES = {  # id: (label, x, y, w, h, kind)
    "user": ("Users", 20, 60, 160, 60, "ops"),
    "cf": ("CloudFront CDN\n+ AWS WAF", 330, 60, 220, 70, "edge"),
    "s3": ("S3 failover page", 640, 60, 200, 60, "edge"),
    "alb": ("Application Load Balancer (both AZs)\npublic subnets + NACL", 600, 160, 360, 60, "net"),
    "nata": ("NAT Gateway A\npublic 10.0.0.0/24", 320, 280, 220, 70, "net"),
    "natb": ("NAT Gateway B\npublic 10.0.1.0/24", 1020, 280, 220, 70, "net"),
    "poda": ("Chatbot pod\nprivate 10.0.16.0/20", 420, 470, 220, 80, "k8s"),
    "podb": ("Chatbot pod\nprivate 10.0.32.0/20", 920, 470, 220, 80, "k8s"),
    "rdsa": ("RDS PostgreSQL\nprimary", 310, 650, 200, 80, "data"),
    "cachea": ("Valkey primary", 540, 650, 200, 80, "data"),
    "rdsb": ("RDS standby", 830, 650, 200, 80, "data"),
    "cacheb": ("Valkey replica", 1060, 650, 200, 80, "data"),
    "dev": ("Developer\ngit push", 20, 850, 160, 70, "ops"),
    "gha": ("GitHub Actions\ngitleaks, tests, SonarQube,\nTrivy, SBOM, cosign", 250, 840, 280, 90, "ci"),
    "ecr": ("Amazon ECR\nimmutable tags", 620, 850, 200, 70, "ci"),
    "git": ("deploy branch\ndev > staging > approve > prod", 620, 930, 200, 50, "ci"),
    "argo": ("ArgoCD (in EKS)", 900, 855, 200, 60, "k8s"),
    "sm": ("Secrets Manager\n+ External Secrets", 1360, 260, 220, 80, "ops"),
    "mon": ("Prometheus, Grafana,\nAlertmanager", 1360, 450, 220, 80, "ops"),
    "alert": ("Slack + Gmail", 1360, 590, 220, 60, "ops"),
    "gd": ("GuardDuty, flow logs,\nEKS audit, CloudWatch", 1360, 700, 220, 80, "ops"),
    "cost": ("AWS Budgets\n+ email", 1360, 830, 220, 70, "ops"),
}
EDGES = [  # from, to, label, colour, waypoints (box edge to box edge)
    ("user", "cf", "HTTPS", "#6a1b9a", [(180, 90), (330, 90)]),
    ("cf", "s3", "on 5xx", "#9e9e9e", [(550, 90), (640, 90)]),
    ("cf", "alb", "HTTP, prefix list", "#6a1b9a", [(440, 130), (440, 190), (600, 190)]),
    ("alb", "poda", "", "#6a1b9a", [(700, 220), (700, 400), (530, 400), (530, 470)]),
    ("alb", "podb", "", "#6a1b9a", [(860, 220), (860, 400), (1030, 400), (1030, 470)]),
    ("poda", "rdsa", "5432", "#2e7d32", [(450, 550), (450, 650)]),
    ("poda", "cachea", "6379 TLS", "#2e7d32", [(610, 550), (610, 650)]),
    ("podb", "rdsa", "", "#2e7d32", [(940, 550), (940, 610), (480, 610), (480, 650)]),
    ("rdsa", "rdsb", "sync replication", "#2e7d32", [(410, 730), (410, 755), (930, 755), (930, 730)]),
    ("poda", "nata", "egress", "#ef6c00", [(430, 470), (430, 350)]),
    ("podb", "natb", "egress", "#ef6c00", [(1130, 470), (1130, 350)]),
    ("dev", "gha", "", "#ad1457", [(180, 885), (250, 885)]),
    ("gha", "ecr", "push (OIDC)", "#ad1457", [(530, 875), (620, 875)]),
    ("gha", "git", "new tag", "#ad1457", [(390, 930), (390, 955), (620, 955)]),
    ("git", "argo", "pull", "#1565c0", [(820, 955), (1000, 955), (1000, 915)]),
    ("argo", "eks", "sync", "#1565c0", [(1000, 855), (1000, 810), (780, 810), (780, 580)]),
    ("sm", "eks", "secrets", "#546e7a", [(1360, 300), (1335, 300), (1335, 440), (1275, 440)]),
    ("eks", "mon", "metrics", "#546e7a", [(1275, 490), (1360, 490)]),
    ("mon", "alert", "alerts", "#c62828", [(1470, 530), (1470, 590)]),
]


def drawio():
    cells = []

    def vertex(i, label, x, y, w, h, style):
        cells.append(f'<mxCell id="{i}" value={quoteattr(label.replace(chr(10), "<br>"))} style="{style}" vertex="1" parent="1">'
                     f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')

    for i, label, x, y, w, h, stroke in GROUPS:
        vertex(i, label, x, y, w, h, f"rounded=0;html=1;fillColor=none;dashed=1;verticalAlign=top;strokeColor={stroke};")
    for i, (label, x, y, w, h, kind) in NODES.items():
        vertex(i, label, x, y, w, h, f"rounded=1;html=1;whiteSpace=wrap;fillColor={COL[kind]};strokeColor=#455a64;")
    for n, (a, b, label, colour, pts) in enumerate(EDGES):
        mid = "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in pts[1:-1])
        cells.append(f'<mxCell id="e{n}" value={quoteattr(label)} style="html=1;rounded=0;flowAnimation=1;strokeWidth=2;strokeColor={colour};" edge="1" parent="1">'
                     f'<mxGeometry relative="1" as="geometry"><mxPoint x="{pts[0][0]}" y="{pts[0][1]}" as="sourcePoint"/>'
                     f'<mxPoint x="{pts[-1][0]}" y="{pts[-1][1]}" as="targetPoint"/><Array as="points">{mid}</Array></mxGeometry></mxCell>')
    (OUT / "architecture.drawio").write_text(
        '<mxfile><diagram name="chatbot-ai"><mxGraphModel pageWidth="1600" pageHeight="1000"><root>'
        '<mxCell id="0"/><mxCell id="1" parent="0"/>' + "".join(cells) + "</root></mxGraphModel></diagram></mxfile>")


def font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(name, size)


def base():
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    d.text((1000, 20), "chatbot-ai on AWS", font=font(30, True), fill="#212121")
    for _, label, x, y, w, h, stroke in GROUPS:
        d.rectangle([x, y, x + w, y + h], outline=stroke, width=2)
        tx = x + 10 if label.startswith("VPC") else x + 8
        d.text((tx, y + 6), label, font=font(14, True), fill=stroke)
    for _, _, label, colour, pts in EDGES:
        d.line(pts, fill=colour, width=3, joint="curve")
        (x1, y1), (x2, y2) = pts[-2], pts[-1]
        ux, uy = (x2 > x1) - (x2 < x1), (y2 > y1) - (y2 < y1)
        d.polygon([(x2, y2), (x2 - 12 * ux - 6 * uy, y2 - 12 * uy - 6 * ux),
                   (x2 - 12 * ux + 6 * uy, y2 - 12 * uy + 6 * ux)], fill=colour)
    for label, x, y, w, h, kind in NODES.values():
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, fill=COL[kind], outline="#455a64", width=2)
        d.multiline_text((x + w / 2, y + h / 2), label, font=font(15), fill="#212121", anchor="mm", align="center")
    for _, _, label, colour, pts in EDGES:
        if label:
            i = max(range(len(pts) - 1), key=lambda k: abs(pts[k + 1][0] - pts[k][0]) + abs(pts[k + 1][1] - pts[k][1]))
            mx, my = (pts[i][0] + pts[i + 1][0]) / 2, (pts[i][1] + pts[i + 1][1]) / 2
            box = d.textbbox((mx, my), label, font=font(12), anchor="mm")
            d.rectangle([box[0] - 3, box[1] - 2, box[2] + 3, box[3] + 2], fill="white")
            d.text((mx, my), label, font=font(12), fill=colour, anchor="mm")
    return im


def along(pts, dist):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        seg = abs(x2 - x1) + abs(y2 - y1)
        if dist <= seg:
            t = dist / seg if seg else 0
            return x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
        dist -= seg
    return pts[-1]


def raster():
    still = base()
    still.save(OUT / "architecture.png")
    frames = []
    for f in range(24):
        im = still.copy()
        d = ImageDraw.Draw(im)
        for _, _, _, colour, pts in EDGES:
            length = sum(abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in zip(pts, pts[1:]))
            pos = f * 3
            while pos < length:
                x, y = along(pts, pos)
                d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=colour, outline="white")
                pos += 72
        frames.append(im.convert("P", palette=Image.ADAPTIVE, colors=64))
    frames[0].save(OUT / "architecture.gif", save_all=True, append_images=frames[1:], duration=80, loop=0, optimize=True)


drawio()
raster()
