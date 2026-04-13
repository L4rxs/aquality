from pathlib import Path


PAGE_W = 612
PAGE_H = 792
LEFT = 44
RIGHT = 44
TOP = 42
BOTTOM = 42


def esc(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def wrap_text(text: str, max_chars: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = word if not current else f"{current} {word}"
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


class PDFTextPage:
    def __init__(self) -> None:
        self.parts: list[str] = []
        self.y = PAGE_H - TOP

    def add(self, text: str, x: int, font: str, size: int) -> None:
        self.parts.append(f"BT /{font} {size} Tf 1 0 0 1 {x} {self.y:.1f} Tm ({esc(text)}) Tj ET")

    def spacer(self, amount: int) -> None:
        self.y -= amount

    def title(self, text: str) -> None:
        self.add(text, LEFT, "F2", 20)
        self.spacer(22)

    def section(self, text: str) -> None:
        self.add(text, LEFT, "F2", 11)
        self.spacer(14)

    def paragraph(self, text: str, max_chars: int = 90, size: int = 9, leading: int = 11) -> None:
        for line in wrap_text(text, max_chars):
            self.add(line, LEFT, "F1", size)
            self.spacer(leading)
        self.spacer(3)

    def bullet(self, text: str, max_chars: int = 84, size: int = 9, leading: int = 11) -> None:
        lines = wrap_text(text, max_chars)
        if not lines:
            return
        self.add("- " + lines[0], LEFT + 4, "F1", size)
        self.spacer(leading)
        for line in lines[1:]:
            self.add(line, LEFT + 16, "F1", size)
            self.spacer(leading)
        self.spacer(1)

    def two_col_pair(self, left_title: str, left_lines: list[str], right_title: str, right_lines: list[str]) -> None:
        col_gap = 28
        col_w = (PAGE_W - LEFT - RIGHT - col_gap) / 2
        right_x = int(LEFT + col_w + col_gap)
        start_y = self.y

        self.add(left_title, LEFT, "F2", 11)
        left_y = start_y - 14
        for line in left_lines:
            self.parts.append(f"BT /F1 9 Tf 1 0 0 1 {LEFT} {left_y:.1f} Tm ({esc(line)}) Tj ET")
            left_y -= 11

        self.parts.append(f"BT /F2 11 Tf 1 0 0 1 {right_x} {start_y:.1f} Tm ({esc(right_title)}) Tj ET")
        right_y = start_y - 14
        for line in right_lines:
            self.parts.append(f"BT /F1 9 Tf 1 0 0 1 {right_x} {right_y:.1f} Tm ({esc(line)}) Tj ET")
            right_y -= 11

        self.y = min(left_y, right_y) - 5

    def content(self) -> bytes:
        return ("\n".join(self.parts) + "\n").encode("latin-1", errors="replace")


def build_pdf(output_path: Path) -> None:
    page = PDFTextPage()
    page.title("BlueMetrics App Summary")

    page.section("What it is")
    page.paragraph(
        "BlueMetrics is a local MVP for a hydraulic digital twin that imports EPANET network models, "
        "runs WNTR-based simulations, stores results in PostgreSQL/PostGIS, and surfaces operational metrics in Grafana."
    )
    page.paragraph(
        "The repo describes this as Phase 0 'Core Digital Twin Local' and notes several later-phase pieces, such as a full FastAPI app, "
        "remain future work."
    )

    page.section("Who it's for")
    page.paragraph(
        "Primary persona inferred from repo evidence: water utility management and operations/engineering teams "
        "who need visibility into municipal network pressure, demand, and alerts."
    )

    page.two_col_pair(
        "What it does",
        [
            "- Imports EPANET .inp models into PostgreSQL/PostGIS.",
            "- Stores nodes, pipes, and demand patterns by municipality.",
            "- Runs hourly-style hydraulic simulations with WNTR.",
            "- Saves pressure and demand results by node and timestamp.",
            "- Generates pressure alerts for low and high thresholds.",
            "- Provides Grafana dashboards and provisioned datasource config.",
        ],
        "How it works",
        [
            "1. .inp files live under epanet/modelos/<municipio>/red_activa.inp.",
            "2. scripts/importar_red.py loads them with WNTR and writes nodos, tuberias, and patrones_demanda into PostgreSQL/PostGIS.",
            "3. scripts/simular.py runs EpanetSimulator, records simulaciones and resultados_simulacion, and inserts alertas.",
            "4. scripts/start.py checks DB state, imports pending files, and starts a background simulation scheduler.",
            "5. Grafana reads PostgreSQL directly through provisioned datasource and dashboard JSON.",
            "6. API service: Not found in repo as runnable code; only future/commented Docker references appear.",
        ],
    )

    page.section("How to run")
    for item in [
        "1. Create PostgreSQL 15+ with PostGIS and apply sql/schema.sql.",
        "2. Create and activate a Python 3.11+ virtualenv, then install requirements.txt.",
        "3. Copy .env.example to .env and set DATABASE_URL_HOST.",
        "4. Place a model at epanet/modelos/<municipio>/red_activa.inp.",
        "5. Run python scripts/importar_red.py <municipio>.",
        "6. Run python scripts/start.py to verify the DB, import pending models, and start scheduled simulations.",
        "7. Optional: load grafana/dashboard_gerencia.json with the PostgreSQL datasource settings in grafana/provisioning/.",
    ]:
        page.bullet(item)

    page.section("Not found in repo")
    page.bullet("A production-ready web UI or mobile app implementation.")
    page.bullet("A runnable FastAPI service in this checkout.")
    page.bullet("Documented authentication flow or deployment beyond local/future Docker notes.")

    content = page.content()

    objects: list[bytes] = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>")
    objects.append(
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
        f"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>".encode("ascii")
    )
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")
    objects.append(f"<< /Length {len(content)} >>\nstream\n".encode("ascii") + content + b"endstream")

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{i} 0 obj\n".encode("ascii"))
        pdf.extend(obj)
        pdf.extend(b"\nendobj\n")

    xref_start = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_start}\n%%EOF\n".encode("ascii")
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(pdf)


if __name__ == "__main__":
    repo_root = Path(__file__).resolve().parents[2]
    output = repo_root / "output" / "pdf" / "bluemetrics_app_summary.pdf"
    build_pdf(output)
    print(output)
