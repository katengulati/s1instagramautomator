#!/usr/bin/env python3
"""
S1 Research — Automated Peptide Post Generator v2
Generates 5-slide Instagram carousel posts about peptide research.
Runs twice daily via macOS LaunchAgent.
"""

import os, sys, json, datetime, subprocess, random
from pathlib import Path
from io import BytesIO
from typing import Optional, List

# ── dependency bootstrap ──────────────────────────────────────────────────────
def _ensure(pkg, import_as=None):
    try:
        __import__(import_as or pkg)
    except ImportError:
        subprocess.check_call([sys.executable, "-m", "pip", "install", pkg, "-q", "--user"])

_ensure("Pillow", "PIL")
_ensure("google-genai", "google.genai")

from PIL import Image, ImageDraw, ImageFont
from google import genai
from google.genai import types

# ── config ────────────────────────────────────────────────────────────────────
CONFIG_PATH = Path(__file__).parent / "config.json"

def load_config():
    with open(CONFIG_PATH) as f:
        return json.load(f)

# ── canvas ────────────────────────────────────────────────────────────────────
W, H = 1000, 1000
PAD  = 58

# colors
WHITE      = (255, 255, 255)
BLACK      = (18,  18,  18)
TEAL       = (0,   128, 128)
TEAL_DARK  = (0,    91,  91)
TEAL_LIGHT = (223, 246, 246)
ORANGE     = TEAL
BLUE       = TEAL
TEXT_DARK  = TEAL
TEXT_MID   = TEAL
TEXT_LIGHT = TEAL

# ── fonts ─────────────────────────────────────────────────────────────────────
_fc: dict = {}

def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    k = (size, bold)
    if k not in _fc:
        paths = (
            ["/System/Library/Fonts/Supplemental/Arial Bold.ttf",
             "/Library/Fonts/Arial Bold.ttf"]
            if bold else
            ["/System/Library/Fonts/Supplemental/Arial.ttf",
             "/Library/Fonts/Arial.ttf"]
        )
        loaded = None
        for p in paths:
            if os.path.exists(p):
                try:
                    loaded = ImageFont.truetype(p, size)
                    break
                except Exception:
                    pass
        _fc[k] = loaded or ImageFont.load_default()
    return _fc[k]

def _impact(size: int) -> ImageFont.FreeTypeFont:
    for p in ["/System/Library/Fonts/Supplemental/Impact.ttf",
              "/Library/Fonts/Impact.ttf"]:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return _font(size, bold=True)

# ── helpers ───────────────────────────────────────────────────────────────────
def _wrap(text: str, fnt, max_w: int) -> List[str]:
    words = text.split()
    lines, cur = [], []
    for w in words:
        test = " ".join(cur + [w])
        if fnt.getbbox(test)[2] <= max_w:
            cur.append(w)
        else:
            if cur:
                lines.append(" ".join(cur))
            cur = [w]
    if cur:
        lines.append(" ".join(cur))
    return lines or [""]

def _draw_dna_icon(draw: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """Small teal DNA helix mark for the S1 Research logo."""
    top = y - 5
    height = 48
    cx = x + 24
    amp = 13
    pts_left, pts_right = [], []
    for i in range(0, height + 1, 4):
        phase = i / height * 6.28318
        ly = top + i
        lx = cx + int(amp * __import__('math').sin(phase))
        rx = cx - int(amp * __import__('math').sin(phase))
        pts_left.append((lx, ly))
        pts_right.append((rx, ly))
    draw.line(pts_left, fill=TEAL, width=4)
    draw.line(pts_right, fill=TEAL, width=4)
    for i in range(5, height, 8):
        phase = i / height * 6.28318
        ly = top + i
        lx = cx + int(amp * __import__('math').sin(phase))
        rx = cx - int(amp * __import__('math').sin(phase))
        draw.line([(lx, ly), (rx, ly)], fill=TEAL, width=2)
    for px, py in pts_left[::3] + pts_right[::3]:
        draw.ellipse([px - 3, py - 3, px + 3, py + 3], fill=TEAL_LIGHT, outline=TEAL)

def _logo(draw: ImageDraw.ImageDraw, x: int, y: int, on_dark: bool = False) -> None:
    """Teal DNA helix mark + S1 Research name."""
    name_col   = TEAL
    handle_col = TEAL
    _draw_dna_icon(draw, x, y)
    draw.text((x + 56, y - 3),  "S1 Research",  font=_font(28, True), fill=name_col)
    draw.text((x + 56, y + 28), "@s1research",  font=_font(20),       fill=handle_col)

def _footer(draw: ImageDraw.ImageDraw,
            swipe: bool = True, share: bool = True, save_: bool = True) -> None:
    fy = H - 52
    ff = _font(22)
    if share:
        draw.text((PAD, fy), "SHARE", font=ff, fill=TEXT_LIGHT)
    if swipe:
        draw.text((W // 2 - 34, fy), "SWIPE", font=ff, fill=TEXT_LIGHT)
    if save_:
        draw.text((W - PAD - 54, fy), "SAVE", font=ff, fill=TEXT_LIGHT)
    draw.rectangle([0, H - 7, W, H], fill=TEAL)

# ── slide builders ────────────────────────────────────────────────────────────

def _cover_fallback_image() -> Image.Image:
    """High-attention white/teal biotech fallback when image generation is unavailable."""
    img = Image.new("RGB", (W, H), (247, 253, 253))
    d = ImageDraw.Draw(img)
    cx, cy = W // 2, 360

    # Bright photographic-style glow field.
    for r, col in [
        (560, (255, 255, 255)), (470, (239, 253, 253)), (360, (215, 244, 244)),
        (250, (178, 228, 228)), (150, (116, 201, 201)), (75, (0, 128, 128)),
    ]:
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)

    # Soft lab depth panels with teal light strips.
    for x in [42, 760]:
        d.rounded_rectangle([x, 70, x + 198, 315], radius=22, fill=(251, 255, 255), outline=(184, 232, 232), width=3)
        d.rectangle([x + 24, 96, x + 44, 292], fill=(0, 128, 128))
        for j in range(7):
            y = 116 + j * 25
            d.line([x + 66, y, x + 164, y], fill=(174, 224, 224), width=4)
            d.rectangle([x + 66, y + 10, x + 118 + j * 6, y + 15], fill=(215, 244, 244))

    # Hero vial: larger, glossy, central.
    d.ellipse([250, 612, 750, 690], fill=(212, 242, 242), outline=(0, 128, 128), width=4)
    d.ellipse([330, 628, 670, 672], outline=(0, 128, 128), width=3)
    d.rounded_rectangle([360, 138, 640, 650], radius=88, fill=(248, 255, 255), outline=(0, 102, 102), width=9)
    d.rounded_rectangle([402, 382, 598, 622], radius=48, fill=(113, 211, 211), outline=(0, 128, 128), width=4)
    d.rectangle([404, 100, 596, 208], fill=(230, 249, 249), outline=(0, 102, 102), width=8)
    d.rounded_rectangle([350, 72, 650, 132], radius=25, fill=(235, 250, 250), outline=(0, 102, 102), width=7)

    # Shine and refraction lines.
    d.line([396, 182, 396, 615], fill=WHITE, width=10)
    d.line([618, 180, 586, 610], fill=(207, 245, 245), width=8)
    d.line([420, 372, 580, 372], fill=WHITE, width=4)

    # Luminous DNA helix inside the vial, with particles.
    import math
    a, b = [], []
    for i in range(0, 430, 7):
        y = 170 + i
        amp = 52 if y < 400 else 38
        xa = cx + int(amp * math.sin(i * 0.06))
        xb = cx - int(amp * math.sin(i * 0.06))
        a.append((xa, y)); b.append((xb, y))
        if i % 28 == 0:
            d.line([(xa, y), (xb, y + 9)], fill=(230, 255, 255), width=4)
    d.line(a, fill=(0, 128, 128), width=7)
    d.line(b, fill=(74, 210, 210), width=7)
    for idx, (px, py) in enumerate(a[::4] + b[::4]):
        rr = 5 if idx % 2 else 7
        d.ellipse([px - rr, py - rr, px + rr, py + rr], fill=WHITE, outline=(0, 128, 128), width=2)

    # Foreground title glass panel.
    d.rounded_rectangle([34, 545, W - 34, 918], radius=28, fill=(255, 255, 255), outline=(190, 233, 233), width=3)
    return img

def _body_layout(body: List, max_w: int, reserved_bottom: int,
                 title_bottom: int, include_cta: bool = False):
    for body_size in range(30, 21, -2):
        para_font = _font(body_size)
        bullet_font = _font(max(body_size - 2, 20))
        para_lh = body_size + 16
        bullet_lh = body_size + 13
        gap = max(10, body_size - 8)
        y = title_bottom + 30
        layout = []
        for item in body:
            if isinstance(item, list):
                for bullet in item:
                    lines = _wrap(str(bullet), bullet_font, max_w - 28)
                    layout.append(("bullet", lines, bullet_font, bullet_lh, y))
                    y += len(lines) * bullet_lh + 8
            else:
                lines = _wrap(str(item), para_font, max_w)
                layout.append(("para", lines, para_font, para_lh, y))
                y += len(lines) * para_lh + gap
        cta_h = 116 if include_cta else 0
        if y + cta_h <= reserved_bottom:
            return layout, y, para_font, bullet_font
    return layout, y, para_font, bullet_font


def slide_hero(headline_parts: List[dict], hero_bytes: Optional[bytes]) -> Image.Image:
    """Slide 1 — white-themed full-cover science image with headline over it."""
    if hero_bytes:
        img = Image.open(BytesIO(hero_bytes)).convert("RGB")
        scale = max(W / img.width, H / img.height)
        nw, nh = int(img.width * scale), int(img.height * scale)
        img = img.resize((nw, nh), Image.Resampling.LANCZOS)
        left, top = (nw - W) // 2, (nh - H) // 2
        img = img.crop((left, top, left + W, top + H))
    else:
        img = _cover_fallback_image()

    # Keep the whole cover white-themed while preserving the generated image.
    veil = Image.new("RGBA", (W, H), (255, 255, 255, 22))
    title_panel = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    tp = ImageDraw.Draw(title_panel)
    tp.rounded_rectangle([34, 575, W - 34, 910], radius=28, fill=(255, 255, 255, 245), outline=(190, 233, 233, 255), width=3)
    tp.rectangle([0, 0, W, 145], fill=(255, 255, 255, 185))
    img = Image.alpha_composite(img.convert("RGBA"), veil)
    img = Image.alpha_composite(img, title_panel).convert("RGB")
    draw = ImageDraw.Draw(img)

    _logo(draw, PAD, 64, on_dark=True)

    raw_lines = [part["text"].upper() for part in headline_parts[:3]]
    max_w = W - 2 * PAD - 34
    hfont = _impact(88)
    while hfont.size > 58 and any(hfont.getbbox(line)[2] > max_w for line in raw_lines):
        hfont = _impact(hfont.size - 2)
    lh = hfont.size + 10
    total_h = len(raw_lines) * lh
    y = 635
    if y + total_h > 875:
        y = max(590, 875 - total_h)

    for part in headline_parts[:3]:
        text = part["text"].upper()
        for dx, dy in [(-2, 0), (2, 0), (0, -2), (0, 2), (3, 3)]:
            draw.text((PAD + dx, y + dy), text, font=hfont, fill=WHITE)
        draw.text((PAD, y), text, font=hfont, fill=TEAL)
        y += lh

    underline_y = min(y + 8, 902)
    draw.rectangle([PAD, underline_y, W - PAD, underline_y + 8], fill=TEAL)
    draw.rounded_rectangle([W // 2 - 88, H - 58, W // 2 + 88, H - 20], radius=19, outline=TEAL, width=2)
    draw.text((W // 2 - 51, H - 51), "SWIPE <<<", font=_font(18, True), fill=TEAL)
    draw.rectangle([0, H - 7, W, H], fill=TEAL)
    return img

def slide_text(title: str, body: List, is_last: bool = False) -> Image.Image:
    """Slides 2-5 — clean white text slide with fit-aware body text."""
    img  = Image.new("RGB", (W, H), WHITE)
    draw = ImageDraw.Draw(img)

    logo_y = 88
    _logo(draw, PAD, logo_y)

    title_y = 188
    max_w = W - 2 * PAD
    tf = _font(44, True)
    while tf.size > 32 and len(_wrap(title, tf, max_w)) > 2:
        tf = _font(tf.size - 2, True)
    y = title_y
    for ln in _wrap(title, tf, max_w):
        draw.text((PAD, y), ln, font=tf, fill=TEXT_DARK)
        y += tf.size + 12
    draw.rectangle([PAD, y + 6, PAD + 88, y + 12], fill=TEAL)

    reserved_bottom = H - (188 if is_last else 92)
    layout, body_end, _, _ = _body_layout(body, max_w, reserved_bottom, y + 12, include_cta=is_last)

    for kind, lines, fnt, line_h, y0 in layout:
        y = y0
        if kind == "bullet":
            draw.ellipse([PAD, y + 10, PAD + 11, y + 21], fill=TEAL)
            x = PAD + 26
        else:
            x = PAD
        for ln in lines:
            draw.text((x, y), ln, font=fnt, fill=TEXT_DARK)
            y += line_h

    if is_last:
        cta_y = min(max(body_end + 22, H - 190), H - 170)
        f  = _font(28)
        fb = _font(28, True)

        parts1 = [
            ("Follow ",        TEXT_DARK, f),
            ("@s1research",    TEAL,      f),
            (" to learn more", TEXT_DARK, f),
        ]
        x = PAD
        for txt, col, fnt in parts1:
            draw.text((x, cta_y), txt, font=fnt, fill=col)
            x += int(draw.textlength(txt, font=fnt))

        cta_y += 46
        parts2 = [
            ("Full protocol + ", TEXT_DARK, fb),
            ("10% off",          TEAL,      fb),
            (" - ",              TEXT_DARK, fb),
            ("link in bio",      TEAL,      fb),
        ]
        x = PAD
        for txt, col, fnt in parts2:
            draw.text((x, cta_y), txt, font=fnt, fill=col)
            x += int(draw.textlength(txt, font=fnt))

    _footer(draw, swipe=not is_last)
    return img


def slide_results(title: str, bullets: List[str],
                  summary: Optional[str] = None) -> Image.Image:
    """Slide 4 — results with fit-aware bullet points."""
    img  = Image.new("RGB", (W, H), WHITE)
    draw = ImageDraw.Draw(img)

    logo_y = 88
    _logo(draw, PAD, logo_y)

    title_y = 188
    max_w = W - 2 * PAD
    tf = _font(44, True)
    while tf.size > 32 and len(_wrap(title, tf, max_w)) > 2:
        tf = _font(tf.size - 2, True)
    y = title_y
    for ln in _wrap(title, tf, max_w):
        draw.text((PAD, y), ln, font=tf, fill=TEXT_DARK)
        y += tf.size + 12
    draw.rectangle([PAD, y + 6, PAD + 88, y + 12], fill=TEAL)

    body = [bullets]
    if summary:
        body.append(summary)
    layout, _, _, _ = _body_layout(body, max_w, H - 92, y + 12)

    for kind, lines, fnt, line_h, y0 in layout:
        y = y0
        if kind == "bullet":
            draw.ellipse([PAD, y + 10, PAD + 11, y + 21], fill=TEAL)
            x = PAD + 26
            fill = TEXT_DARK
        else:
            x = PAD
            fill = TEXT_MID
        for ln in lines:
            draw.text((x, y), ln, font=fnt, fill=fill)
            y += line_h

    _footer(draw, swipe=True)
    return img

# ── Gemini calls ──────────────────────────────────────────────────────────────

PEPTIDE_NOTES = {
    "KLOW": "KLOW is a blend made from KPV, BPC-157, TB-500, and GHK-Cu. Treat it as a combination topic, not a single peptide.",
    "GLOW": "GLOW is a blend made from BPC-157, TB-500, and GHK-Cu. Treat it as a combination topic focused on repair, skin, and collagen biology.",
    "Wolverine": "Wolverine is a blend made from BPC-157 and TB-500. Treat it as a combination topic focused on tissue repair and recovery signaling.",
}

POST_CONCEPTS = [
    {
        "name": "Peptide Explainer",
        "prompt": "Explain what this peptide or blend is, why researchers study it, and the plain-English mechanism behind it.",
        "cover": "clean biotech explainer image showing the main biological system as glowing visual elements",
        "slide2": "What it is",
        "slide3": "How it works",
        "slide4": "What research tracks",
        "slide5": "What to remember",
    },
    {
        "name": "What Happens In The Body",
        "prompt": "Walk through what researchers think happens in the body after this peptide signal is introduced, step by step, without giving dosing advice.",
        "cover": "human body silhouette with luminous biology pathways related to the target system",
        "slide2": "First signal",
        "slide3": "Main pathway",
        "slide4": "Body response",
        "slide5": "Research context",
    },
    {
        "name": "Mistakes To Avoid",
        "prompt": "Create a research-only carousel about common misunderstandings, overclaims, or mistakes people make when interpreting this peptide online.",
        "cover": "dramatic biotech caution scene with a research vial, red and teal biology overlays, and lab environment",
        "slide2": "The mistake",
        "slide3": "Why it happens",
        "slide4": "What research says",
        "slide5": "The safer takeaway",
    },
    {
        "name": "Myth vs Research",
        "prompt": "Contrast a popular internet claim with what published or preclinical research can actually support.",
        "cover": "split-screen science visual, one side social-media hype energy and one side clean research data",
        "slide2": "The claim",
        "slide3": "The research question",
        "slide4": "The evidence",
        "slide5": "The reality check",
    },
    {
        "name": "Study Breakdown",
        "prompt": "Turn one relevant study into a simple story: what researchers asked, what they measured, what changed, and what the limits are.",
        "cover": "premium research-study scene with lab notebook, assay plates, molecular overlays, and the target organ system",
        "slide2": "The question",
        "slide3": "The study setup",
        "slide4": "The results",
        "slide5": "The limits",
    },
    {
        "name": "Side Effects People Miss",
        "prompt": "Explain research-relevant side effects, tolerance issues, or response differences people may overlook, staying educational and non-medical.",
        "cover": "dark clinical biology scene showing a human silhouette with subtle red signal hotspots and teal molecular overlays",
        "slide2": "What people notice",
        "slide3": "Why it may happen",
        "slide4": "What research tracks",
        "slide5": "Important context",
    },
    {
        "name": "Comparison",
        "prompt": "Compare this peptide or blend with a related peptide, pathway, or common alternative so the reader understands the difference.",
        "cover": "two contrasting biotech pathways side by side inside a futuristic lab, molecular comparison theme",
        "slide2": "What is different",
        "slide3": "Signal A",
        "slide4": "Signal B",
        "slide5": "How to think about it",
    },
    {
        "name": "Cheat Sheet",
        "prompt": "Create a concise cheat-sheet style carousel with the most useful research context: target, mechanism, studied outcomes, and caveats.",
        "cover": "futuristic peptide research dashboard with vials, molecule models, body-system icons, and clean teal science lighting",
        "slide2": "Target",
        "slide3": "Mechanism",
        "slide4": "Studied outcomes",
        "slide5": "Caveats",
    },
    {
        "name": "How Fast Does It Work",
        "prompt": "Explain timing in research terms: acute signals, longer biological changes, what varies, and why social media timelines can mislead.",
        "cover": "science time-lapse visual with a peptide vial, glowing clock-like rings, human biology overlays, and lab lighting",
        "slide2": "Early signals",
        "slide3": "Longer changes",
        "slide4": "Why timing varies",
        "slide5": "Research takeaway",
    },
    {
        "name": "Stack Or Blend Logic",
        "prompt": "Explain why peptides are sometimes discussed together, what each part is meant to contribute, and why blends are harder to interpret scientifically.",
        "cover": "multiple peptide vials connected by glowing molecular pathways converging on one body system",
        "slide2": "Why combine them",
        "slide3": "Part by part",
        "slide4": "Research challenge",
        "slide5": "Clean takeaway",
    },
]

def peptide_context(peptide: str) -> str:
    return PEPTIDE_NOTES.get(
        peptide,
        "No special blend note. Treat this as an individual peptide unless research context says otherwise.",
    )

def pick_post_concept(peptide: str) -> dict:
    """Rotate concept prompts so each carousel has a different editorial angle."""
    now = datetime.datetime.now()
    rng = random.Random(f"{peptide}-{now.strftime('%Y-%m-%d-%H')}")
    if peptide in {"KLOW", "GLOW", "Wolverine"} and rng.random() < 0.45:
        return next(c for c in POST_CONCEPTS if c["name"] == "Stack Or Blend Logic")
    return rng.choice(POST_CONCEPTS)

def gen_content(client: genai.Client, peptide: str, concept: dict) -> dict:
    prompt = f"""You are writing content for an Instagram carousel post about {peptide} for a science brand called "S1 Research".

Post concept:
- Concept name: {concept["name"]}
- Content prompt: {concept["prompt"]}
- Suggested slide flow: {concept["slide2"]} -> {concept["slide3"]} -> {concept["slide4"]} -> {concept["slide5"]}

Peptide context:
- {peptide_context(peptide)}

Writing style:
- General-population education first: write for a curious non-scientist, not a researcher
- Explain science in plain English at about an 8th-10th grade reading level
- Use everyday analogies when helpful, but keep them accurate and brief
- Avoid dense jargon; if a technical term is necessary, define it in simple words immediately
- Confident, research-based, readable — no hype words ("amazing", "incredible", "groundbreaking")
- Short precise sentences; include real numbers only when they make the idea easier to understand
- Keep mechanisms simple: explain what is happening and why it matters, not every pathway detail
- The context slide (last) feels like a helpful takeaway, not a sales pitch
- Paragraph text on slides is 1-2 short sentences max per paragraph
- Cover headline must be short, punchy, and curiosity-driven: 2-3 lines total, 2-4 words per line, not crammed
- Cover headline should grab attention without sounding like hype or a medical claim
- Make this feel like a unique TikTok/Instagram carousel prompt, not the same peptide explainer every time
- The 5 slides must follow the selected post concept, while still teaching the science accurately
- Use sharp, specific slide titles instead of always using "What is..." and "The Study"
- No dosing instructions, injection instructions, sourcing advice, or medical advice
- Clearly separate research context from human outcome claims
- If this is a blend, explain the parts and why blend claims are harder to interpret than single-compound studies

Return ONLY valid JSON (no markdown fences, no extra text):
{{
  "post_concept": "{concept["name"]}",
  "headline_parts": [
    {{"text": "2-4 word hook line", "color": "blue"}},
    {{"text": "2-4 word curiosity line", "color": "blue"}},
    {{"text": "2-4 word payoff line", "color": "blue"}}
  ],
  "what_is": {{
    "title": "slide 2 title matching the selected concept",
    "paragraphs": [
      "Slide 2 paragraph that follows the selected concept (1 short sentence)",
      "Specific science context for {peptide}, explained simply (1-2 short sentences)",
      "A curiosity-building bridge to the next slide"
    ]
  }},
  "study": {{
    "title": "slide 3 title matching the selected concept",
    "paragraphs": [
      "Slide 3 paragraph that follows the selected concept and explains the research setup or mechanism (1-2 short sentences)",
      "What researchers measured or what biology changes, using simple language instead of heavy lab jargon (1 sentence)",
      "Why this matters for understanding biology, not as medical advice (1 sentence)"
    ],
    "doi": "real DOI for a published study on {peptide}, or 'blend components studied separately' if this is a blend without one direct DOI"
  }},
  "results": {{
    "title": "slide 4 title matching the selected concept",
    "bullets": [
      "specific point 1 in plain English",
      "specific point 2 in plain English",
      "specific point 3 in plain English",
      "specific point 4 in plain English"
    ],
    "summary": "one short plain-English takeaway — or empty string if it would feel forced"
  }},
  "context": {{
    "title": "slide 5 title matching the selected concept",
    "paragraphs": [
      "The practical research context or caveat in simple terms (1-2 short sentences)",
      "How {peptide} fits the concept without dense pathway language (1-2 short sentences)",
      "The bigger picture takeaway for a general audience, clearly noting this is research context (1 sentence)"
    ]
  }}
}}"""

    for model_name in ["gemini-3-pro-preview", "gemini-3-flash-preview", "gemini-2.5-flash", "gemini-flash-latest", "gemini-2.5-pro"]:
        try:
            r   = client.models.generate_content(model=model_name, contents=prompt)
            raw = r.text.strip()
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            return json.loads(raw.strip())
        except Exception as e:
            err = str(e)
            if any(x in err for x in ["RESOURCE_EXHAUSTED", "quota", "UNAVAILABLE", "503", "429"]):
                print(f"  {model_name} unavailable, trying next...")
                continue
            raise
    raise RuntimeError("All Gemini text models unavailable — check billing")


def gen_hero_image(client: genai.Client, peptide: str,
                   circle_subject: str, concept: dict) -> Optional[bytes]:
    prompt = (
        f"Ultra high-fidelity premium biotech Instagram cover image about {peptide}. "
        f"Carousel topic: {concept['name']} — {concept['prompt']} "
        f"Main visual idea: {concept['cover']}. "
        f"Style: photorealistic 3D medical advertising render, macro lens, crisp glass refraction, condensation, tiny bubbles, volumetric teal light, polished pure white #FFFFFF laboratory set, subtle pale teal holographic medical UI panels and molecular diagrams in the background. "
        f"Scientific context: add elegant visual references to {circle_subject}. Peptide-specific note: {peptide_context(peptide)} "
        f"Keep a clear central science subject: vial, molecule, human biology system, organ silhouette, pathway, or lab data visual that matches the carousel topic. "
        f"Composition: square 1:1 viral carousel cover, clean bright white #FFFFFF background with teal #008080 science subject, luxury biotech brand aesthetic, strong depth, high contrast, sharp focus, no cartoon or flat illustration, no gray backdrop. "
        f"Leave the bottom third pure white #FFFFFF, bright, and uncluttered enough for a large teal headline overlay. Avoid gray, beige, black, or dark background areas. "
        "No words, no letters, no numbers, no logos, no captions, no watermark-like marks anywhere in the image."
    )

    # Use Nano Banana Pro first, then Nano Banana, then Imagen as fallback.
    for model in ["gemini-3-pro-image-preview", "gemini-2.5-flash-image"]:
        try:
            r = client.models.generate_content(
                model=model,
                contents=[prompt],
                config=types.GenerateContentConfig(response_modalities=["IMAGE", "TEXT"]),
            )
            parts = getattr(r, "parts", None) or r.candidates[0].content.parts
            for part in parts:
                if hasattr(part, "inline_data") and part.inline_data:
                    print(f"  Hero image: {model}")
                    return part.inline_data.data
                if hasattr(part, "as_image"):
                    try:
                        img = part.as_image()
                        buf = BytesIO()
                        img.save(buf, format="PNG")
                        print(f"  Hero image: {model}")
                        return buf.getvalue()
                    except Exception:
                        pass
        except Exception as e:
            print(f"  {model}: {str(e)[:70]}")

    for img_model in ["imagen-4.0-fast-generate-001", "imagen-4.0-generate-001"]:
        try:
            r = client.models.generate_images(
                model=img_model,
                prompt=prompt,
                config=types.GenerateImagesConfig(number_of_images=1),
            )
            if r.generated_images:
                print(f"  Hero image: {img_model}")
                return r.generated_images[0].image.image_bytes
        except Exception as e:
            print(f"  {img_model}: {str(e)[:70]}")

    print("  Hero image: using built-in cover fallback")
    return None

# ── peptide list ──────────────────────────────────────────────────────────────
PEPTIDES = [
    ("Retatrutide",              "GLP-1, GIP, and glucagon receptor signaling"),
    ("Semaglutide",              "GLP-1 receptor signaling and appetite regulation"),
    ("GHK-Cu",                   "collagen matrix remodeling and copper peptide signaling"),
    ("Wolverine",                "combined tissue repair signaling and recovery pathways"),
    ("Semax",                    "brain neuron connections and BDNF signaling"),
    ("BPC-157",                  "tissue repair, blood vessel growth, and gut barrier biology"),
    ("Melanotan II",             "melanocyte pigment cell activity"),
    ("CJC-1295 / Ipamorelin",    "growth hormone pulse signaling and pituitary regulation"),
    ("IGF1 LR3",                 "IGF-1 receptor signaling and muscle cell growth pathways"),
    ("KLOW",                     "longevity signaling, metabolism, and cellular stress response"),
    ("Tesamorelin",              "growth hormone releasing hormone signaling and visceral fat research"),
    ("GLOW",                     "skin repair, collagen support, and antioxidant signaling"),
    ("Bacteriostatic Water",     "sterile diluent preparation and multi-dose vial handling"),
    ("MOTS-C",                   "mitochondrial energy signaling and metabolic stress response"),
    ("NAD+",                     "cellular energy metabolism and DNA repair support pathways"),
    ("SS-31",                    "mitochondrial membrane protection and oxidative stress response"),
]

def pick_peptide() -> tuple:
    now = datetime.datetime.now()
    idx = (now.timetuple().tm_yday * 2 + (1 if now.hour >= 12 else 0)) % len(PEPTIDES)
    return PEPTIDES[idx]

# ── main ──────────────────────────────────────────────────────────────────────
def main() -> None:
    cfg    = load_config()
    client = genai.Client(api_key=cfg["gemini_api_key"])
    peptide, circle_subject = pick_peptide()
    concept = pick_post_concept(peptide)

    print(f"[S1 Research] Generating post — {peptide}")
    print(f"  Post concept: {concept['name']}")

    print("  Fetching content...")
    content = gen_content(client, peptide, concept)

    print("  Generating hero image...")
    hero = gen_hero_image(client, peptide, circle_subject, concept)

    print("  Compositing slides...")
    summary = content["results"].get("summary") or None
    if summary == "":
        summary = None

    slides = [
        ("01_cover",
         slide_hero(content["headline_parts"], hero)),

        ("02_what_is",
         slide_text(content["what_is"].get("title") or f"What is {peptide}?",
                    content["what_is"]["paragraphs"])),

        ("03_the_study",
         slide_text(content["study"].get("title") or "The Study",
                    content["study"]["paragraphs"] +
                    [f"DOI: {content['study']['doi']}"])),

        ("04_the_results",
         slide_results(content["results"].get("title", "The Results"),
                       content["results"]["bullets"],
                       summary)),

        ("05_context",
         slide_text(content["context"]["title"],
                    content["context"]["paragraphs"],
                    is_last=True)),
    ]

    date_label = datetime.datetime.now().strftime("%Y-%m-%d")
    folder_peptide = peptide.replace("/", "-").replace(":", "-").strip()
    fname = f"{date_label} - {folder_peptide}"
    out_dir = Path(cfg.get("output_dir", Path.home() / "Desktop"))
    post_dir = out_dir / fname
    if post_dir.exists():
        n = 2
        while (out_dir / f"{fname} ({n})").exists():
            n += 1
        post_dir = out_dir / f"{fname} ({n})"
    post_dir.mkdir(parents=True, exist_ok=False)

    paths = []
    for name, img in slides:
        p = post_dir / f"{name}.png"
        img.save(p, "PNG")
        paths.append(p)
        print(f"    saved {p.name}")

    print(f"\n  Done → {post_dir}")


if __name__ == "__main__":
    main()
