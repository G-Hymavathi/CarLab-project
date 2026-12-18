
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import random
import re

from datetime import datetime
from typing import Any
from urllib.parse import quote_plus

import requests
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, session
from groq import Groq


# ==================================================
# ENVIRONMENT CONFIGURATION
# ==================================================

load_dotenv()

app = Flask(__name__)

app.secret_key = os.getenv(
    "FLASK_SECRET_KEY",
    "development-only-change-this-secret"
)

app.config["SESSION_PERMANENT"] = False
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024

logging.basicConfig(level=logging.INFO)

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()

GROQ_MODEL = os.getenv(
    "GROQ_MODEL",
    "llama-3.3-70b-versatile"
).strip()

HF_API_KEY = os.getenv("HF_API_KEY", "").strip()

POLLINATIONS_API_KEY = os.getenv(
    "POLLINATIONS_API_KEY",
    ""
).strip()

HCAPTCHA_SITE_KEY = os.getenv(
    "HCAPTCHA_SITE_KEY",
    ""
).strip()

HCAPTCHA_SECRET = os.getenv(
    "HCAPTCHA_SECRET",
    ""
).strip()

HCAPTCHA_VERIFY_URL = (
    "https://api.hcaptcha.com/siteverify"
)


# ==================================================
# API CONFIGURATION
# ==================================================

HF_IMAGE_URL = (
    "https://router.huggingface.co/hf-inference/models/"
    "black-forest-labs/FLUX.1-schnell"
)

POLLINATIONS_IMAGE_URL = (
    "https://gen.pollinations.ai/image/"
)

POLLINATIONS_MODEL = (
    "black-forest-labs/flux.1-schnell"
)

groq_client = (
    Groq(api_key=GROQ_API_KEY)
    if GROQ_API_KEY
    else None
)

MAX_HISTORY = 12


# ==================================================
# DESIGN DATA
# ==================================================

STYLE_TAGS = {
    "Hypercar": [
        "aggressive aero",
        "track-born drama",
        "hero stance"
    ],
    "Luxury": [
        "quiet prestige",
        "clean surfacing",
        "executive cabin"
    ],
    "Off-Road": [
        "all-terrain muscle",
        "raised stance",
        "rugged utility"
    ],
    "EV": [
        "clean tech",
        "silent thrust",
        "future cockpit"
    ],
    "Retro-Future": [
        "heritage remix",
        "neo-classic curves",
        "concept nostalgia"
    ],
    "Street": [
        "night-run energy",
        "urban custom",
        "after-dark attitude"
    ],
}


MATERIAL_NOTES = {
    "Carbon Fiber": [
        "carbon composite shell",
        "forged aero fins",
        "lightweight chassis"
    ],
    "Aluminum": [
        "aluminum body frame",
        "precision-machined trim",
        "satin shell panels"
    ],
    "Titanium": [
        "titanium highlights",
        "heat-blued metal details",
        "ultra-premium structural spine"
    ],
    "Recycled Composite": [
        "recycled composite shell",
        "eco-performance weave",
        "sustainable cabin accents"
    ],
    "Glass & Metal": [
        "glass canopy roof",
        "brushed alloy bodywork",
        "framed light signature"
    ],
    "Mixed Performance": [
        "hybrid material shell",
        "performance mesh venting",
        "contrasting aero textures"
    ],
}


PRICE_BANDS = {
    "Daily Drive": "$58,000",
    "Track Day": "$210,000",
    "Adventure": "$96,000",
    "Collector Reveal": "$320,000",
    "City Tech": "$74,000",
    "Luxury Tourer": "$168,000",
}


# ==================================================
# GROQ DESIGN PROMPT
# ==================================================

# IMPORTANT:
# JSON braces are escaped because this prompt uses .format().

DESIGN_PROMPT = """
You are a visionary automotive concept designer.

Generate a complete futuristic car concept based on:

Style: {style}
Primary Color: {primary_color}
Accent Color: {accent_color}
Material: {material}
Occasion: {occasion}
Inspiration: {inspiration}

Respond with raw JSON only.
No markdown or explanations.

{{
  "name": "2-4 word creative car name",
  "tagline": "punchy tagline max 10 words",
  "description": "2-3 sentence cinematic concept description",
  "materials": ["mat1", "mat2", "mat3"],
  "colorways": [
    {{
      "name": "Launch Spec",
      "body": "#hex",
      "accent": "#hex",
      "wheels": "#hex",
      "cabin": "#hex"
    }}
  ],
  "features": ["feat1", "feat2", "feat3", "feat4"],
  "powertrain": "power system description",
  "cockpit_theme": "cockpit mood and interface idea",
  "target_driver": "who this concept is for",
  "retail_price": "$XXX,XXX",
  "style_tags": ["tag1", "tag2", "tag3"]
}}

Generate exactly 3 colorways.
All hex codes must be valid #RRGGBB.
"""


# ==================================================
# PAGE ROUTES
# ==================================================

@app.route("/")
def index() -> str:
    return render_template("index.html")


@app.route("/studio")
def studio() -> str:
    return render_template(
        "studio.html",
        hcaptcha_site_key=HCAPTCHA_SITE_KEY
    )


@app.route("/history")
def history() -> str:
    return render_template(
        "history.html",
        designs=get_history()
    )


# ==================================================
# CONCEPT GENERATION ROUTE
# ==================================================

@app.route("/generate", methods=["POST"])
def generate() -> Any:

    data = request.get_json(silent=True) or request.form

    token = str(
        data.get("h-captcha-response", "")
    ).strip()

    if not token:
        return jsonify({
            "success": False,
            "error": "Please complete the CAPTCHA."
        }), 400

    if not verify_hcaptcha(token):
        return jsonify({
            "success": False,
            "error": "CAPTCHA verification failed."
        }), 400

    prefs = get_prefs(data)

    if any(not value for value in prefs.values()):
        return jsonify({
            "success": False,
            "error": "Please complete every field in the design brief."
        }), 400

    try:

        concept = generate_concept(prefs)

        concept["image_prompt"] = build_image_prompt(
            concept,
            prefs
        )

        # Retained for compatibility with existing frontend code.
        # Actual image generation happens through /generate-image.
        concept["image_url"] = build_image_url(
            concept,
            prefs
        )

        concept["brief"] = prefs

        concept["timestamp"] = datetime.now().strftime(
            "%d %b %Y, %I:%M %p"
        )

        concept["fingerprint"] = fingerprint(
            prefs,
            concept["name"]
        )

        add_to_history(concept)

        return jsonify({
            "success": True,
            "concept": concept,
            "prefs": prefs
        })

    except Exception as exc:

        app.logger.exception(
            "Concept generation failed."
        )

        return jsonify({
            "success": False,
            "error": f"Concept generation failed: {exc}"
        }), 500


# ==================================================
# IMAGE PROMPT GENERATION
# ==================================================

def hex_to_color_name(hex_color: str) -> str:

    hex_color = hex_color.lstrip("#").lower()

    try:
        r = int(hex_color[0:2], 16)
        g = int(hex_color[2:4], 16)
        b = int(hex_color[4:6], 16)

    except (ValueError, IndexError):
        return "custom color"

    maximum = max(r, g, b)
    minimum = min(r, g, b)

    brightness = maximum / 255

    saturation = (
        (maximum - minimum) / maximum
        if maximum else 0
    )

    if brightness < 0.15:
        return "black"

    if brightness > 0.88 and saturation < 0.15:
        return "white"

    if saturation < 0.18:
        return (
            "dark gray" if brightness < 0.4
            else "gray" if brightness < 0.65
            else "light gray"
        )

    if maximum == r:

        return (
            "orange" if g > 120
            else "dark orange"
        ) if g > b + 60 else (
            "magenta" if b > g + 40
            else "red"
        )

    if maximum == g:

        return (
            "yellow-green" if r > b + 60
            else "cyan-green" if b > r + 40
            else "green"
        )

    if maximum == b:

        return (
            "purple" if r > g + 60
            else "cyan" if g > r + 40
            else "blue"
        )

    return "colorful"


def build_image_prompt(
    concept: dict[str, Any],
    prefs: dict[str, str]
) -> str:

    primary = hex_to_color_name(
        prefs["primary_color"]
    )

    accent = hex_to_color_name(
        prefs["accent_color"]
    )

    return (
        f"Professional futuristic automotive concept photography of "
        f"{concept['name']}, "
        f"a {prefs['style']} car, "
        f"{primary} {prefs['material']} body, "
        f"{accent} accent details, "
        f"inspired by {prefs['inspiration']}, "
        f"front three-quarter view, "
        f"realistic automotive proportions, "
        f"premium studio lighting, "
        f"clean white studio background, "
        f"ultra detailed, photorealistic, 8k"
    )


# ==================================================
# IMAGE PROVIDER 1: HUGGING FACE
# ==================================================

def generate_huggingface_image(
    prompt: str
) -> str | None:

    if not HF_API_KEY:
        app.logger.info(
            "HF_API_KEY not configured. Skipping Hugging Face."
        )
        return None

    try:

        response = requests.post(
            HF_IMAGE_URL,

            headers={
                "Authorization": f"Bearer {HF_API_KEY}",
                "Content-Type": "application/json"
            },

            json={
                "inputs": prompt
            },

            timeout=120
        )

        content_type = response.headers.get(
            "content-type",
            ""
        )

        if (
            response.status_code == 200
            and content_type.startswith("image/")
            and response.content
        ):

            mime = content_type.split(";")[0].strip()

            app.logger.info(
                "Hugging Face image generated successfully."
            )

            return (
                f"data:{mime};base64,"
                f"{base64.b64encode(response.content).decode('utf-8')}"
            )

        app.logger.warning(
            "Hugging Face failed | Status: %s | Response: %s",
            response.status_code,
            response.text[:1000]
        )

    except requests.RequestException:

        app.logger.exception(
            "Hugging Face request failed."
        )

    return None


# ==================================================
# IMAGE PROVIDER 2: POLLINATIONS
# ==================================================

def generate_pollinations_image(
    prompt: str
) -> str | None:

    if not POLLINATIONS_API_KEY:

        app.logger.error(
            "POLLINATIONS_API_KEY is missing."
        )

        return None

    image_url = (
        POLLINATIONS_IMAGE_URL
        + quote_plus(prompt)
    )

    headers = {
        "Authorization": f"Bearer {POLLINATIONS_API_KEY}",
        "Accept": "image/*"
    }

    params = {
        "model": POLLINATIONS_MODEL,
        "width": 1024,
        "height": 640
    }

    for attempt in range(2):

        try:

            response = requests.get(
                image_url,
                headers=headers,
                params=params,
                timeout=180
            )

            content_type = response.headers.get(
                "content-type",
                ""
            )

            if (
                response.status_code == 200
                and content_type.startswith("image/")
                and response.content
            ):

                mime = content_type.split(";")[0].strip()

                app.logger.info(
                    "Pollinations image generated successfully."
                )

                return (
                    f"data:{mime};base64,"
                    f"{base64.b64encode(response.content).decode('utf-8')}"
                )

            app.logger.error(
                "Pollinations failed | Attempt: %s | Status: %s | Response: %s",
                attempt + 1,
                response.status_code,
                response.text[:1000]
            )

            if (
                response.status_code in (429, 503)
                and attempt == 0
            ):

                retry_after = response.headers.get(
                    "Retry-After",
                    "5"
                )

                try:
                    import time

                    delay = min(
                        max(int(retry_after), 1),
                        15
                    )

                except ValueError:
                    delay = 5

                app.logger.info(
                    "Retrying Pollinations in %s seconds.",
                    delay
                )

                time.sleep(delay)

                continue

            break

        except requests.RequestException:

            app.logger.exception(
                "Pollinations request failed."
            )

            break

    return None


# ==================================================
# IMAGE GENERATION ROUTE
# ==================================================

@app.route("/generate-image", methods=["POST"])
def generate_image() -> Any:

    data = request.get_json(silent=True) or {}

    prompt = str(
        data.get("image_prompt", "")
    ).strip()

    if not prompt:

        return jsonify({
            "success": False,
            "error": "No image prompt provided."
        }), 400

    # ----------------------------------------------
    # PROVIDER 1: HUGGING FACE
    # ----------------------------------------------

    image_data = generate_huggingface_image(
        prompt
    )

    if image_data:

        return jsonify({
            "success": True,
            "image_url": image_data,
            "source": "huggingface"
        })

    # ----------------------------------------------
    # PROVIDER 2: POLLINATIONS
    # ----------------------------------------------

    image_data = generate_pollinations_image(
        prompt
    )

    if image_data:

        return jsonify({
            "success": True,
            "image_url": image_data,
            "source": "pollinations"
        })

    # ----------------------------------------------
    # BOTH PROVIDERS FAILED
    # ----------------------------------------------

    app.logger.error(
        "All configured image providers failed."
    )

    return jsonify({
        "success": False,
        "error": (
            "Image generation failed. "
            "Your car concept is still available. "
            "Check the Flask terminal for provider errors."
        )
    }), 503


# ==================================================
# HISTORY ROUTES
# ==================================================

@app.route("/clear-history", methods=["POST"])
def clear_history() -> Any:

    session["designs"] = []
    session.modified = True

    return jsonify({
        "success": True
    })


def get_history() -> list[dict[str, Any]]:

    return session.get(
        "designs",
        []
    )


def add_to_history(
    concept: dict[str, Any]
) -> None:

    current = session.get(
        "designs",
        []
    )

    deduped = [
        design
        for design in current
        if design.get("fingerprint") != concept["fingerprint"]
    ]

    session["designs"] = [
        concept
    ] + deduped[:MAX_HISTORY - 1]

    session.modified = True


# ==================================================
# HCAPTCHA VERIFICATION
# ==================================================

def verify_hcaptcha(
    token: str
) -> bool:

    if not HCAPTCHA_SECRET:

        app.logger.error(
            "HCAPTCHA_SECRET is not configured."
        )

        return False

    try:

        response = requests.post(
            HCAPTCHA_VERIFY_URL,

            data={
                "secret": HCAPTCHA_SECRET,
                "response": token,
                "remoteip": request.remote_addr
            },

            timeout=10
        )

        response.raise_for_status()

        result = response.json()

        if not result.get("success"):

            app.logger.warning(
                "hCaptcha verification failed: %s",
                result.get("error-codes", [])
            )

        return bool(
            result.get("success", False)
        )

    except requests.RequestException:

        app.logger.exception(
            "hCaptcha verification request failed."
        )

        return False


# ==================================================
# USER PREFERENCES
# ==================================================

def get_prefs(
    data: Any
) -> dict[str, str]:

    fields = [
        ("style", "Hypercar"),
        ("primary_color", "#1d4ed8"),
        ("accent_color", "#f97316"),
        ("material", "Carbon Fiber"),
        ("occasion", "City Tech"),
        ("inspiration", "Tokyo neon rain"),
    ]

    return {
        key: str(
            data.get(key, default)
        ).strip()

        for key, default in fields
    }


# ==================================================
# FINGERPRINT
# ==================================================

def fingerprint(
    prefs: dict[str, str],
    name: str
) -> str:

    raw = "|".join([
        *prefs.values(),
        name
    ])

    return hashlib.sha1(
        raw.encode("utf-8")
    ).hexdigest()[:14]


# ==================================================
# GROQ CONCEPT GENERATION
# ==================================================

def generate_concept(
    prefs: dict[str, str]
) -> dict[str, Any]:

    if groq_client:

        try:

            concept = generate_via_groq(
                prefs
            )

            if concept:
                return concept

        except Exception:

            app.logger.exception(
                "Groq generation failed. Using local fallback."
            )

    else:

        app.logger.warning(
            "GROQ_API_KEY missing. Using local concept generation."
        )

    return generate_local_concept(
        prefs
    )


def generate_via_groq(
    prefs: dict[str, str]
) -> dict[str, Any] | None:

    response = groq_client.chat.completions.create(

        model=GROQ_MODEL,

        messages=[
            {
                "role": "system",
                "content": (
                    "You are an automotive concept design expert. "
                    "Return valid JSON only."
                )
            },
            {
                "role": "user",
                "content": DESIGN_PROMPT.format(**prefs)
            },
        ],

        temperature=0.85,
        max_tokens=1800,

    )

    raw = (
        response.choices[0].message.content or ""
    ).strip()

    cleaned = clean_ai_json_text(
        raw
    )

    concept = json.loads(
        cleaned
    )

    if not is_valid_concept(concept):

        app.logger.warning(
            "Groq returned an incomplete concept."
        )

        return None

    return sanitize_concept(
        concept,
        prefs
    )


def clean_ai_json_text(
    raw: str
) -> str:

    if raw.startswith("```"):

        raw = raw.split("```", 1)[1]

        if raw.startswith("json"):
            raw = raw[4:]

    raw = raw.strip().rstrip("`").strip()

    match = re.search(
        r"\{[\s\S]*\}",
        raw
    )

    if not match:
        raise ValueError(
            "No valid JSON object found in Groq response."
        )

    return match.group(0)


def is_valid_concept(
    concept: Any
) -> bool:

    required = {
        "name",
        "tagline",
        "description",
        "materials",
        "features",
        "powertrain",
        "cockpit_theme",
        "target_driver",
        "retail_price",
        "style_tags",
        "colorways",
    }

    return (
        isinstance(concept, dict)
        and required.issubset(concept.keys())
        and isinstance(concept.get("colorways"), list)
    )


def sanitize_concept(
    concept: dict[str, Any],
    brief: dict[str, str]
) -> dict[str, Any]:

    return {

        "name": str(
            concept.get(
                "name",
                "Concept X"
            )
        ).strip(),

        "tagline": str(
            concept.get(
                "tagline",
                "Future in motion."
            )
        ).strip(),

        "description": str(
            concept.get(
                "description",
                ""
            )
        ).strip(),

        "materials": [
            str(item).strip()
            for item in concept.get("materials", [])
        ][:5] or MATERIAL_NOTES.get(
            brief["material"],
            []
        )[:3],

        "features": [
            str(item).strip()
            for item in concept.get("features", [])
        ][:6] or [
            "Adaptive aero body surfaces",
            "Panoramic digital cockpit",
            "Active rear light blade",
            "Predictive drive intelligence"
        ],

        "powertrain": str(
            concept.get(
                "powertrain",
                "Quad-motor electric performance"
            )
        ).strip(),

        "cockpit_theme": str(
            concept.get(
                "cockpit_theme",
                "Minimal driver-first cockpit"
            )
        ).strip(),

        "target_driver": str(
            concept.get(
                "target_driver",
                "Design-forward performance drivers"
            )
        ).strip(),

        "retail_price": str(
            concept.get(
                "retail_price",
                PRICE_BANDS.get(
                    brief["occasion"],
                    "$120,000"
                )
            )
        ).strip(),

        "style_tags": [
            str(item).strip()
            for item in concept.get("style_tags", [])
        ][:3] or STYLE_TAGS.get(
            brief["style"],
            [
                "future-ready",
                "bold stance",
                "concept energy"
            ]
        )[:3],

        "colorways": normalize_colorways(
            concept.get("colorways", []),
            brief
        ),
    }


# ==================================================
# COLORWAY UTILITIES
# ==================================================

def normalize_colorways(
    colorways: list[dict[str, Any]],
    brief: dict[str, str]
) -> list[dict[str, str]]:

    fallback = [

        {
            "name": "Launch Spec",
            "body": brief["primary_color"],
            "accent": brief["accent_color"],
            "wheels": "#1b1e28",
            "cabin": "#d9dce5"
        },

        {
            "name": "Midnight Pulse",
            "body": shift_hex(
                brief["primary_color"],
                -18
            ),
            "accent": brief["accent_color"],
            "wheels": "#0f1218",
            "cabin": "#c7d2e2"
        },

        {
            "name": "Solar Echo",
            "body": shift_hex(
                brief["primary_color"],
                18
            ),
            "accent": shift_hex(
                brief["accent_color"],
                20
            ),
            "wheels": "#2b2f3e",
            "cabin": "#f4f1eb"
        },

    ]

    if not isinstance(colorways, list):
        colorways = []

    cleaned: list[dict[str, str]] = []

    for idx, item in enumerate(colorways[:3]):

        if not isinstance(item, dict):
            item = {}

        cleaned.append({

            "name": str(
                item.get(
                    "name",
                    fallback[idx]["name"]
                )
            ).strip(),

            "body": normalize_hex(
                str(
                    item.get(
                        "body",
                        fallback[idx]["body"]
                    )
                ).strip(),
                fallback[idx]["body"]
            ),

            "accent": normalize_hex(
                str(
                    item.get(
                        "accent",
                        fallback[idx]["accent"]
                    )
                ).strip(),
                fallback[idx]["accent"]
            ),

            "wheels": normalize_hex(
                str(
                    item.get(
                        "wheels",
                        fallback[idx]["wheels"]
                    )
                ).strip(),
                fallback[idx]["wheels"]
            ),

            "cabin": normalize_hex(
                str(
                    item.get(
                        "cabin",
                        fallback[idx]["cabin"]
                    )
                ).strip(),
                fallback[idx]["cabin"]
            ),

        })

    while len(cleaned) < 3:

        cleaned.append(
            fallback[len(cleaned)]
        )

    return cleaned


def normalize_hex(
    value: str,
    fallback: str
) -> str:

    value = (
        value
        if value.startswith("#")
        else f"#{value}"
    )

    return (
        value
        if re.fullmatch(
            r"#[0-9a-fA-F]{6}",
            value
        )
        else fallback
    )


def shift_hex(
    hex_color: str,
    amount: int
) -> str:

    hex_color = normalize_hex(
        hex_color,
        "#667eea"
    )

    parts = [
        int(hex_color[i:i + 2], 16)
        for i in (1, 3, 5)
    ]

    shifted = [
        max(
            0,
            min(255, part + amount)
        )
        for part in parts
    ]

    return "#" + "".join(
        f"{part:02x}"
        for part in shifted
    )


# ==================================================
# LOCAL CONCEPT FALLBACK
# ==================================================

def generate_local_concept(
    brief: dict[str, str]
) -> dict[str, Any]:

    seed = int(
        hashlib.sha1(
            json.dumps(
                brief,
                sort_keys=True
            ).encode("utf-8")
        ).hexdigest(),
        16
    )

    rng = random.Random(
        seed + random.randint(1, 9999)
    )

    first = [
        "Nova",
        "Aero",
        "Volt",
        "Phantom",
        "Zenith",
        "Pulse",
        "Halo",
        "Rift"
    ]

    second = [
        "GT",
        "Flux",
        "One",
        "Racer",
        "Drive",
        "Arc",
        "XR",
        "Vision"
    ]

    name = (
        f"{rng.choice(first)} "
        f"{rng.choice(second)}"
    )

    return {

        "name": name,

        "tagline": rng.choice([
            "Built for tomorrow's roads.",
            "Where concept meets velocity.",
            "Electric drama. Precision control.",
            "Designed to steal the skyline.",
        ]),

        "description": (
            f"{name} is a {brief['style'].lower()} concept shaped for "
            f"{brief['occasion'].lower()} moments. "
            f"It pairs {brief['material'].lower()} surfaces with "
            f"{brief['primary_color']} as the hero tone and "
            f"{brief['accent_color']} as the visual pulse. "
            f"The whole build channels {brief['inspiration']} "
            f"into a cinematic road presence."
        ),

        "materials": MATERIAL_NOTES.get(
            brief["material"],
            MATERIAL_NOTES["Mixed Performance"]
        )[:3],

        "features": [
            f"{brief['style']} silhouette with active aero channels",
            f"{brief['occasion']} tuned suspension package",
            "Full-width reactive light blade",
            "Augmented HUD with route intelligence",
            f"Cabin accents inspired by {brief['inspiration']}",
        ],

        "powertrain": rng.choice([
            "Tri-motor electric vector drive",
            "Hydrogen-electric hybrid thrust system",
            "Dual-motor grand touring EV platform",
        ]),

        "cockpit_theme": rng.choice([
            "Wraparound holo-dash with floating controls",
            "Pilot-inspired cabin with layered ambient light",
            "Minimal glass cockpit with tactile drive spine",
        ]),

        "target_driver": rng.choice([
            "Trend-forward urban performance drivers",
            "Collectors chasing a cinematic concept feel",
            "Drivers who want tech presence with everyday usability",
        ]),

        "retail_price": PRICE_BANDS.get(
            brief["occasion"],
            "$120,000"
        ),

        "style_tags": STYLE_TAGS.get(
            brief["style"],
            [
                "future-ready",
                "bold stance",
                "concept energy"
            ]
        ),

        "colorways": normalize_colorways(
            [],
            brief
        ),
    }


# ==================================================
# IMAGE URL BUILDER
# ==================================================

def build_image_url(
    concept: dict[str, Any],
    brief: dict[str, str]
) -> str:

    prompt = (
        f"futuristic concept car studio render, "
        f"{concept['name']}, "
        f"{brief['style']} design, "
        f"{brief['material']} body details, "
        f"primary {brief['primary_color']}, "
        f"accent {brief['accent_color']}, "
        f"inspired by {brief['inspiration']}, "
        f"front three quarter angle, "
        f"premium automotive product photography, "
        f"clean background, ultra detailed"
    )

    return (
        "https://image.pollinations.ai/prompt/"
        f"{quote_plus(prompt)}"
        "?width=1024&height=640&seed=7"
    )


# ==================================================
# RUN APPLICATION
# ==================================================

if __name__ == "__main__":

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )
