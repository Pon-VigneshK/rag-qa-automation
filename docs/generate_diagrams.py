"""Regenerate the architecture diagrams in docs/.

The diagrams are source, not screenshots: edit this file and re-run it so the
pictures stay in step with the code.

    python docs/generate_diagrams.py            # writes the .svg files
    pip install cairosvg                        # optional, for the .png versions
    python docs/generate_diagrams.py --png

Everything here is a tiny SVG builder - rounded boxes, dashed group panels,
elbow arrows and centred text - with the layout driven by explicit coordinates
so both diagrams share one visual language.
"""
# Import argparse for the small command line interface
import argparse
# Import escape so text content cannot break the SVG markup
from html import escape
# Import Path for writing next to this file
from pathlib import Path

FONT = "'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, Helvetica, Arial, sans-serif"
MONO = "'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"

# One palette shared by both diagrams so they read as one system.
PALETTE = {
    "bg":        "#ffffff",
    "ink":       "#1a202c",
    "muted":     "#5a6c7d",
    "line":      "#8595a6",
    "bedrock":   ("#fff4e6", "#ff9900", "#8a4b00"),   # fill, stroke, text
    "agent":     ("#f3edff", "#7c5cd6", "#4a2f8f"),
    "tool":      ("#e8f3fd", "#3b82c4", "#1d4e7a"),
    "knowledge": ("#fdf6e3", "#d4a72c", "#7a5c00"),
    "flow":      ("#ffffff", "#8595a6", "#1a202c"),
    "entry":     ("#e3f0fd", "#4a90e2", "#1c4f88"),
    "good":      ("#e7f8ec", "#2f9e52", "#1a5e31"),
    "bad":       ("#fdecec", "#d9534f", "#8a2b28"),
    "decision":  ("#fff8d6", "#d4a72c", "#6b4e00"),
    "mcp":       ("#ecf7f4", "#2f9e8f", "#14574e"),
}


class Svg:
    """Accumulates SVG fragments and renders the document."""

    def __init__(self, width, height, title, subtitle=""):
        self.w, self.h = width, height
        self.parts = []
        self.title = title
        self.subtitle = subtitle

    # -- primitives -----------------------------------------------------
    def rect(self, x, y, w, h, fill, stroke, rx=10, width=1.6, dash=None, opacity=1.0):
        """A rounded rectangle."""
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{width}"{d} opacity="{opacity}"/>'
        )

    def text(self, x, y, content, size=13, fill="#1a202c", weight="400",
             anchor="middle", font=None, spacing=0):
        """A single line of text."""
        ls = f' letter-spacing="{spacing}"' if spacing else ""
        self.parts.append(
            f'<text x="{x}" y="{y}" font-family="{font or FONT}" font-size="{size}" '
            f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{ls}>'
            f'{escape(content)}</text>'
        )

    def lines(self, x, y, rows, size=11, fill="#5a6c7d", leading=14, anchor="middle"):
        """Several stacked lines of text."""
        for index, row in enumerate(rows):
            self.text(x, y + index * leading, row, size=size, fill=fill, anchor=anchor)

    def arrow(self, x1, y1, x2, y2, color=None, width=1.8, dash=None, marker="arrow"):
        """A straight arrow."""
        color = color or PALETTE["line"]
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" '
            f'stroke-width="{width}"{d} marker-end="url(#{marker})"/>'
        )

    def elbow(self, points, color=None, width=1.8, dash=None, marker="arrow"):
        """A right-angled polyline arrow through the given points."""
        color = color or PALETTE["line"]
        d = f' stroke-dasharray="{dash}"' if dash else ""
        path = " ".join(f"{x},{y}" for x, y in points)
        self.parts.append(
            f'<polyline points="{path}" fill="none" stroke="{color}" '
            f'stroke-width="{width}"{d} marker-end="url(#{marker})"/>'
        )

    def label(self, x, y, content, size=10.5, fill=None, bg="#ffffff"):
        """A small annotation with a background plate so it stays readable over lines."""
        fill = fill or PALETTE["muted"]
        width = len(content) * size * 0.56 + 10
        self.rect(x - width / 2, y - size, width, size * 1.6, bg, "none", rx=4, width=0)
        self.text(x, y + size * 0.25, content, size=size, fill=fill)

    # -- composites -----------------------------------------------------
    def box(self, x, y, w, h, label, kind="flow", sub=None, size=13, weight="600", rx=10):
        """A labelled box in one of the palette's roles."""
        fill, stroke, ink = PALETTE[kind]
        self.rect(x, y, w, h, fill, stroke, rx=rx)
        # Centre the label, lifting it when there is a subtitle underneath
        cy = y + h / 2 + (0 if not sub else -6)
        self.text(x + w / 2, cy + 4.5, label, size=size, fill=ink, weight=weight)
        if sub:
            self.lines(x + w / 2, cy + 20, sub if isinstance(sub, list) else [sub],
                       size=10, fill=PALETTE["muted"], leading=12)

    def panel(self, x, y, w, h, title, kind="flow", note=None):
        """A dashed group panel that contains other boxes."""
        fill, stroke, ink = PALETTE[kind]
        self.rect(x, y, w, h, fill, stroke, rx=14, width=1.4, dash="7 5", opacity=0.45)
        self.text(x + 16, y + 21, title.upper(), size=11, fill=ink,
                  weight="700", anchor="start", spacing="1.1")
        if note:
            self.text(x + w - 14, y + 21, note, size=10,
                      fill=PALETTE["muted"], anchor="end")

    def pill(self, x, y, w, h, label, kind="entry", size=12):
        """A fully rounded box, used for people and terminal states."""
        self.box(x, y, w, h, label, kind=kind, size=size, rx=h / 2)

    # -- document -------------------------------------------------------
    def render(self) -> str:
        """Render the full SVG document."""
        header = []
        if self.title:
            header.append(
                f'<text x="34" y="44" font-family="{FONT}" font-size="21" font-weight="700" '
                f'fill="{PALETTE["ink"]}" text-anchor="start">{escape(self.title)}</text>'
            )
        if self.subtitle:
            header.append(
                f'<text x="34" y="66" font-family="{FONT}" font-size="12.5" '
                f'fill="{PALETTE["muted"]}" text-anchor="start">{escape(self.subtitle)}</text>'
            )

        return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}"
     viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{escape(self.title)}">
  <defs>
    <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5"
            markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 0 L 10 5 L 0 10 z" fill="{PALETTE["line"]}"/>
    </marker>
    <marker id="arrowGood" viewBox="0 0 10 10" refX="9" refY="5"
            markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 0 L 10 5 L 0 10 z" fill="#2f9e52"/>
    </marker>
    <marker id="arrowBad" viewBox="0 0 10 10" refX="9" refY="5"
            markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 0 L 10 5 L 0 10 z" fill="#d9534f"/>
    </marker>
  </defs>
  <rect width="{self.w}" height="{self.h}" fill="{PALETTE["bg"]}"/>
  {chr(10).join(header)}
  {chr(10).join("  " + part for part in self.parts)}
</svg>
'''


# ============================================================================
# Diagram 1 - the whole system on one page
# ============================================================================

def build_architecture() -> Svg:
    """Build the system architecture diagram."""
    W, H = 1420, 1020
    s = Svg(W, H, "QE AI Assistant — System Architecture",
            "Amazon Bedrock for inference · ChromaDB for retrieval · MCP for live system access")

    # ─── Entry points ────────────────────────────────────────────────────────────
    s.panel(34, 88, 1292, 92, "Entry points", "entry")
    s.pill(54, 112, 150, 46, "QA Engineer", "entry")
    s.box(224, 112, 190, 46, "Jira Story", "entry", size=12.5)
    s.box(434, 112, 210, 46, "Streamlit Web UI", "entry", sub="app.py · 11 pages", size=12.5)
    s.box(664, 112, 210, 46, "Pipeline CLI", "entry", sub="run_pipeline.py", size=12.5)
    s.box(894, 112, 250, 46, "Claude Desktop / Cursor", "mcp", sub="any MCP client", size=12.5)
    s.box(1164, 112, 142, 46, "CI job", "entry", sub="exit code gates", size=12.5)

    # ─── Orchestration ───────────────────────────────────────────────────────────
    s.panel(34, 214, 880, 470, "Orchestration — the agentic QE pipeline", "agent",
            note="orchestration/")

    s.box(64, 250, 300, 54, "AI Planner Agent", "agent",
          sub="reads knowledge, then breaks the request into tasks")
    s.box(64, 330, 300, 48, "Execution Plan", "flow",
          sub="tasks · agent · dependencies · acceptance")

    # The four specialists
    s.panel(410, 244, 478, 140, "Specialized agents", "agent")
    for index, (name, detail) in enumerate([
        ("Test Design", "what to test"),
        ("Code", "write & fix"),
        ("Regression", "what's at risk"),
        ("Review", "is it good"),
    ]):
        x = 424 + index * 116
        s.box(x, 278, 104, 88, name, "agent", sub=detail, size=11.5)

    s.box(64, 410, 300, 50, "AI Validation Loop", "flow",
          sub="run gates · feed failures back · re-run")
    s.box(64, 486, 300, 46, "Quality gates", "decision", sub="all must pass", size=12.5)
    s.box(64, 558, 300, 46, "Pull Request", "good", sub="patch + description, never pushed", size=12.5)
    s.pill(64, 624, 300, 42, "Engineer Review → Merge", "entry", size=12)

    # Arrows down the orchestration spine
    for y1, y2 in ((304, 330), (378, 410), (460, 486), (532, 558), (604, 624)):
        s.arrow(214, y1, 214, y2 - 4)

    # Plan fans out to the agents, agents feed the loop
    s.elbow([(364, 354), (392, 354), (392, 314), (410, 314)])
    s.elbow([(649, 384), (649, 437), (368, 437)])
    s.label(520, 428, "agent output", bg="#f3edff")

    # The fix cycle - the loop in the diagram
    s.elbow([(64, 509), (46, 509), (46, 441), (64, 441)], color="#d9534f", marker="arrowBad")
    s.label(168, 474, "gates fail → AI fixes, then re-run", fill="#8a2b28", bg="#f3edff")
    s.label(132, 546, "gates pass", fill="#1a5e31", bg="#f3edff")

    # ─── Enterprise Knowledge Layer ──────────────────────────────────────────────
    s.panel(944, 214, 382, 300, "Enterprise Knowledge Layer", "knowledge",
            note="knowledge/")
    SOURCES = [
        "Test Cases", "Product Docs", "API Specs", "FHIR Docs", "Jira History",
        "Release Notes", "Architecture", "Historical Bugs", "Playwright Tests",
        "Source Code Index",
    ]
    for index, name in enumerate(SOURCES):
        col, row = index % 2, index // 2
        s.box(960 + col * 186, 248 + row * 42, 174, 34, name, "knowledge", size=11, weight="500")
    s.box(960, 464, 360, 36, "ChromaDB  ·  one collection per source", "knowledge",
          size=11, weight="500")

    # Knowledge feeds the planner and the agents
    s.elbow([(944, 238), (392, 238), (392, 277), (366, 277)], dash="5 4")
    s.label(668, 232, "planner reads the knowledge layer before planning")
    # Agents search their own scoped sources while they work
    s.elbow([(944, 372), (916, 372), (916, 372), (890, 372)], dash="5 4")
    s.label(916, 392, "agents search", bg="#f3edff")

    # ─── Tool layer ──────────────────────────────────────────────────────────────
    s.panel(944, 540, 382, 200, "Tool Layer", "tool", note="orchestration/tools/")
    for index, (name, detail) in enumerate([
        ("Test Execution", "pytest suites"),
        ("Playwright", "browser e2e"),
        ("API Automation", "HTTP, host-locked"),
        ("Database Validation", "read-only SQL"),
        ("Pull Request Review", "diff · read · write"),
    ]):
        s.box(960, 574 + index * 32, 350, 27, f"{name}  ·  {detail}", "tool",
              size=10.5, weight="500", rx=6)

    # Agents call tools
    s.elbow([(888, 340), (920, 340), (920, 600), (944, 600)])
    s.label(920, 470, "tool calls", bg="#f3edff")

    # ─── MCP ─────────────────────────────────────────────────────────────────────
    s.panel(34, 700, 880, 118, "Model Context Protocol", "mcp", note="core/mcp_client.py")
    s.box(54, 736, 200, 62, "MCP Client", "mcp",
          sub=["stdio + streamable HTTP", "server__tool namespacing"], size=12)
    s.box(276, 736, 178, 62, "MySQL MCP Server", "mcp", sub="live app database", size=11.5)
    s.box(470, 736, 178, 62, "Any MCP Server", "mcp", sub="files · trackers · APIs", size=11.5)
    s.box(664, 736, 232, 62, "QE MCP Server", "mcp",
          sub=["mcp_server/qe_server.py", "exposes THIS system outward"], size=11.5)

    s.arrow(254, 760, 276, 760)
    s.elbow([(154, 798), (154, 810), (559, 810), (559, 800)])
    # Database validation tool reaches the database through MCP
    s.elbow([(1046, 695), (1046, 690), (1046, 690), (154, 690), (154, 736)], dash="5 4")
    s.label(600, 684, "database validation runs over MCP", bg="#ecf7f4")
    # External MCP clients call into the QE server
    s.elbow([(1019, 158), (1019, 196), (1362, 196), (1362, 767), (900, 767)], dash="5 4")
    s.label(1362, 430, "MCP", bg="#ffffff")

    # ─── Bedrock ─────────────────────────────────────────────────────────────────
    s.panel(34, 844, 1292, 132, "Amazon Bedrock — all inference runs in your AWS account",
            "bedrock", note="core/bedrock_client.py")
    s.box(60, 880, 300, 72, "Converse API", "bedrock",
          sub=["text · vision · tool calling", "one request shape, every model"], size=13)
    s.box(384, 880, 258, 72, "Claude", "bedrock",
          sub=["planning, agents, analysis", "screenshot understanding"], size=13)
    s.box(666, 880, 258, 72, "Titan Embeddings", "bedrock",
          sub=["vectors for every", "knowledge source"], size=13)
    s.box(948, 880, 352, 72, "IAM + model access", "bedrock",
          sub=["credentials from the default chain", "adaptive retry on throttling"], size=13)

    # Everything above depends on Bedrock
    s.arrow(470, 820, 470, 842, dash="4 4", width=1.5)
    s.arrow(1135, 742, 1135, 842, dash="4 4", width=1.5)
    s.label(470, 834, "MCP tool loop", bg="#ffffff")
    s.label(1135, 800, "every tool + agent call", bg="#ffffff")

    return s


# ============================================================================
# Diagram 2 - the pipeline as a flow, end to end
# ============================================================================

def build_flow() -> Svg:
    """Build the pipeline flow diagram."""
    W, H = 1340, 1300
    s = Svg(W, H, "QE AI Pipeline — Feature request to pull request",
            "Everything above Engineer Review is automated. Review, merge and release stay with people.")

    SPINE = 300          # x centre of the main flow
    RIGHT = 830          # x centre of the right-hand column


    def down(y1, y2, x=SPINE, **kw):
        """Arrow straight down the spine."""
        s.arrow(x, y1, x, y2 - 3, **kw)


    # ─── Trigger ────────────────────────────────────────────────────────────────
    s.pill(SPINE - 90, 100, 180, 42, "Engineer", "entry")
    down(142, 168)
    s.box(SPINE - 130, 168, 260, 46, "Jira Story / Feature Request", "flow", size=12.5)
    down(214, 246)

    # ─── Planning ───────────────────────────────────────────────────────────────
    s.box(SPINE - 130, 246, 260, 54, "AI Planner Agent", "agent",
          sub="reads the knowledge layer first")
    down(300, 332)
    s.box(SPINE - 130, 332, 260, 42, "Break Feature into Tasks", "flow", size=12)
    down(374, 406)
    s.box(SPINE - 130, 406, 260, 52, "Execution Plan", "flow",
          sub="task · agent · dependencies · acceptance", size=13)
    down(458, 502)

    # ─── Enterprise Knowledge Layer ─────────────────────────────────────────────
    s.panel(620, 96, 650, 268, "Enterprise Knowledge Layer", "knowledge",
            note="ChromaDB, one collection per source")
    SOURCES = [
        "Test Cases", "Product Documentation", "API Specifications",
        "FHIR Documentation", "Jira History", "Release Notes",
        "Architecture Docs", "Historical Bugs", "Playwright Tests",
        "Source Code Index",
    ]
    for index, name in enumerate(SOURCES):
        col, row = index % 2, index // 2
        s.box(640 + col * 316, 130 + row * 44, 300, 36, name, "knowledge",
              size=11.5, weight="500")

    # The planner consults it when it needs to; the agents read it while working
    s.elbow([(620, 273), (430, 273)], dash="5 4")
    s.label(524, 265, "uses when needed", bg="#ffffff")
    s.elbow([(620, 340), (560, 340), (560, 556), (466, 556)], dash="5 4")
    s.label(560, 420, "agents read", bg="#ffffff")

    # ─── Specialized agents ─────────────────────────────────────────────────────
    s.panel(60, 502, 480, 108, "Specialized Agents", "agent")
    for index, name in enumerate(["Regression", "Review", "Code", "Test Design"]):
        s.box(74 + index * 116, 532, 104, 60, name, "agent", size=11.5)

    s.elbow([(300, 610), (300, 646)])

    # ─── Tool layer ─────────────────────────────────────────────────────────────
    s.panel(60, 646, 820, 108, "Tool Layer", "tool")
    for index, (name, detail) in enumerate([
        ("Test Execution", "pytest"),
        ("Pull Request Review", "git diff"),
        ("Playwright", "browser"),
        ("API Automation", "HTTP"),
        ("Database Validation", "SQL via MCP"),
    ]):
        s.box(74 + index * 162, 676, 150, 60, name, "tool", sub=detail, size=10.5)

    s.elbow([(300, 754), (300, 790)])

    # ─── Validation loop ────────────────────────────────────────────────────────
    s.box(SPINE - 140, 790, 280, 52, "AI Validation Loop", "flow",
          sub="run the gates, then judge the results", size=13.5)

    # One trunk out to the suites, fanning into the three of them
    s.parts.append(
        f'<polyline points="440,816 540,816 540,813 540,975" fill="none" '
        f'stroke="{PALETTE["line"]}" stroke-width="1.8"/>'
    )
    for index, name in enumerate(["Run Unit Tests", "Run API Tests", "Run Playwright Tests"]):
        y = 790 + index * 62
        s.box(620, y, 240, 46, name, "tool", size=12)
        s.elbow([(540, y + 23), (620, y + 23)])

    # Results return to the loop down the right-hand side
    s.elbow([(860, 975), (940, 975), (940, 772), (470, 772), (470, 786)])
    s.label(700, 766, "results come back to the loop", bg="#ffffff")

    down(842, 886)

    # ─── Quality gate decision ──────────────────────────────────────────────────
    s.box(SPINE - 140, 886, 280, 52, "All quality gates pass?", "decision", size=13.5)

    # No -> the Code Agent fixes the failures, then the loop runs again
    s.text(SPINE + 8, 968, "No", size=12, fill="#8a2b28", weight="600", anchor="start")
    down(938, 986, color="#d9534f", marker="arrowBad")
    s.box(SPINE - 140, 986, 280, 50, "AI Fixes Failures", "bad",
          sub="Code Agent · bounded retries · root cause only", size=13)
    s.elbow([(160, 1011), (104, 1011), (104, 816), (156, 816)],
            color="#d9534f", marker="arrowBad", dash="6 4")
    s.label(104, 900, "re-run", fill="#8a2b28", bg="#ffffff")

    # Yes -> package the change for a human
    s.elbow([(440, 912), (560, 912), (560, 1000), (620, 1000)],
            color="#2f9e52", marker="arrowGood")
    s.text(470, 904, "Yes", size=12, fill="#1a5e31", weight="600", anchor="start")
    s.box(620, 976, 300, 50, "Generate Pull Request", "good",
          sub="patch + description · never pushed", size=13)

    # ─── Human territory ────────────────────────────────────────────────────────
    s.panel(60, 1078, 1220, 108, "Human territory — the pipeline stops here", "entry")
    s.elbow([(770, 1026), (770, 1052), (300, 1052), (300, 1104)],
            color="#2f9e52", marker="arrowGood")

    s.box(160, 1104, 280, 44, "Engineer Review", "entry", size=13)
    s.arrow(440, 1126, 500, 1126)
    s.box(500, 1104, 240, 44, "Merge to Main", "entry", size=13)
    s.arrow(740, 1126, 800, 1126)
    s.pill(800, 1104, 200, 44, "Production", "good", size=13)

    # What backs every automated box above
    s.box(60, 1232, 1220, 40,
          "Amazon Bedrock — every planner, agent and fix turn above runs in your AWS account",
          "bedrock", size=12, weight="500")

    return s


# Each diagram, its builder and where it is written
DIAGRAMS = {
    "architecture": build_architecture,
    "pipeline_flow": build_flow,
}


def main():
    """Write every diagram, optionally rendering PNG copies as well."""
    parser = argparse.ArgumentParser(description="Regenerate the docs/ diagrams.")
    parser.add_argument(
        "--png",
        action="store_true",
        help="Also render PNG copies (requires cairosvg)",
    )
    parser.add_argument(
        "--scale",
        type=float,
        default=2.0,
        help="PNG scale factor (default 2, for a crisp image on high-DPI screens)",
    )
    args = parser.parse_args()

    # Write beside this file so the script works from any working directory
    out_dir = Path(__file__).resolve().parent

    for name, build in DIAGRAMS.items():
        # Build the document and write the SVG
        svg_path = out_dir / f"{name}.svg"
        svg_path.write_text(build().render(), encoding="utf-8")
        print(f"wrote {svg_path}")

        # PNG is optional: GitHub renders the SVG directly
        if args.png:
            try:
                import cairosvg
            except ImportError:
                print("  (skipping PNG - install cairosvg to render it)")
                continue
            png_path = out_dir / f"{name}.png"
            cairosvg.svg2png(
                url=str(svg_path),
                write_to=str(png_path),
                scale=args.scale,
                background_color="white",
            )
            print(f"wrote {png_path}")


# Allow running this module directly
if __name__ == "__main__":
    main()
