
from flask import Flask, request, jsonify, send_file
import requests
from PIL import Image
from io import BytesIO
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode
import os

app = Flask(__name__)
executor = ThreadPoolExecutor(max_workers=10)
session = requests.Session()

# --- Configuration ---
API_KEY = "MARUF"
BACKGROUND_FILENAME = "outfit.png"
IMAGE_TIMEOUT = 8
CANVAS_SIZE = (800, 800)

# --- NEW PLAYER API ---
PLAYER_API = "https://info.killersharmabot.online/player-info"


def fetch_player_info(uid: str):
    try:
        url = f"{PLAYER_API}?{urlencode({'uid': uid})}"
        resp = session.get(url, timeout=IMAGE_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException:
        return None
    except ValueError:
        return None


def fetch_image(url):
    try:
        r = session.get(url, timeout=IMAGE_TIMEOUT)
        r.raise_for_status()
        return Image.open(BytesIO(r.content)).convert("RGBA")
    except Exception:
        return None


@app.route('/outfit-image', methods=['GET'])
def outfit_image():

    uid = request.args.get('uid')
    key = request.args.get('key')

    if key != API_KEY:
        return jsonify({'error': 'Invalid API key'}), 401

    if not uid:
        return jsonify({'error': 'Missing uid'}), 400

    # ------- PLAYER INFO -------
    data = fetch_player_info(uid)

    if not data:
        return jsonify({'error': 'Player not found or API unavailable'}), 502

    # ------- NEW API JSON PATHS -------
    outfit_ids = (
        data.get("profileInfo", {}).get("clothes", []) or []
    )

    weapon_ids = (
        data.get("basicInfo", {}).get("weaponSkinShows", []) or []
    )

    # ------- 7 OUTFIT SLOTS -------
    required_starts = [
        "211", "214", "211", "203",
        "204", "205", "203"
    ]

    fallback_ids = [
        "211000000", "214000000", "208000000",
        "203000000", "204000000", "205000000",
        "212000000"
    ]

    used_ids = set()
    selected_ids = []

    for idx, code in enumerate(required_starts):

        matched = None

        for oid in outfit_ids:
            s = str(oid)

            if s.startswith(code) and s not in used_ids:
                matched = s
                used_ids.add(s)
                break

        if not matched:
            matched = fallback_ids[idx]

        selected_ids.append(matched)

    # ------- FETCH OUTFIT IMAGES -------
    futures = [
        executor.submit(
            fetch_image,
            f"https://iconapi.wasmer.app/{item_id}"
        )
        for item_id in selected_ids
    ]

    # ------- WEAPON SKIN IMAGE -------
    weapon_img = None

    if weapon_ids:
        weapon_img = fetch_image(
            f"https://iconapi.wasmer.app/{weapon_ids[0]}"
        )

    # ------- BACKGROUND -------
    bg_path = os.path.join(
        os.path.dirname(__file__),
        BACKGROUND_FILENAME
    )

    if not os.path.exists(bg_path):
        return jsonify({'error': 'Background image not found'}), 500

    try:
        bg = Image.open(bg_path).convert("RGBA")
    except Exception:
        return jsonify({'error': 'Background image error'}), 500

    bg_w, bg_h = bg.size
    canvas_w, canvas_h = CANVAS_SIZE

    scale = max(
        canvas_w / bg_w,
        canvas_h / bg_h
    )

    new_w = int(bg_w * scale)
    new_h = int(bg_h * scale)

    bg = bg.resize(
        (new_w, new_h),
        Image.LANCZOS
    )

    offset_x = (canvas_w - new_w) // 2
    offset_y = (canvas_h - new_h) // 2

    canvas = Image.new(
        "RGBA",
        (canvas_w, canvas_h),
        (0, 0, 0, 255)
    )

    canvas.paste(bg, (offset_x, offset_y), bg)

    # ------- ORIGINAL POSITIONS -------
    positions = [
        {'x': 350, 'y': 30},
        {'x': 575, 'y': 130},
        {'x': 665, 'y': 350},
        {'x': 575, 'y': 550},
        {'x': 350, 'y': 654},
        {'x': 135, 'y': 570},
        {'x': 135, 'y': 130},
    ]

    # ------- PASTE OUTFITS -------
    for idx, future in enumerate(futures):

        img = future.result()

        if not img:
            continue

        paste_x = offset_x + int(
            positions[idx]['x'] * scale
        )

        paste_y = offset_y + int(
            positions[idx]['y'] * scale
        )

        size = int(150 * scale)

        img = img.resize(
            (size, size),
            Image.LANCZOS
        )

        canvas.paste(
            img,
            (paste_x, paste_y),
            img
        )

    # ------- WEAPON SLOT -------
    if weapon_img:

        size = int(150 * scale)

        weapon_x = offset_x + int(60 * scale)
        weapon_y = offset_y + int(350 * scale)

        weapon_img = weapon_img.resize(
            (size, size),
            Image.LANCZOS
        )

        canvas.paste(
            weapon_img,
            (weapon_x, weapon_y),
            weapon_img
        )

    # ------- OUTPUT -------
    output = BytesIO()

    canvas.save(output, format='PNG')
    output.seek(0)

    return send_file(
        output,
        mimetype='image/png',
        download_name='outfit.png'
    )


# Vercel / Turmix ready
