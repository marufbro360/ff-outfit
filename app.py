
from flask import Flask, request, jsonify, send_file
import requests
from PIL import Image
from io import BytesIO
from concurrent.futures import ThreadPoolExecutor
import os

app = Flask(__name__)

executor = ThreadPoolExecutor(max_workers=10)
session = requests.Session()

# ================= CONFIGURATION =================

API_KEY = "MARUF"

PLAYER_API = "https://info.killersharmabot.online/player-info?uid={uid}"

ICON_API = "https://iconapi.wasmer.app/{}"

BACKGROUND_FILENAME = "outfit.png"

IMAGE_TIMEOUT = 20

CANVAS_SIZE = (800, 800)


# ================= PLAYER INFO API =================

def fetch_player_info(uid):

    try:

        url = PLAYER_API.format(uid=uid)

        response = session.get(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "Mozilla/5.0"
            },
            timeout=IMAGE_TIMEOUT
        )

        response.raise_for_status()

        data = response.json()

        if not isinstance(data, dict):
            print("Invalid API response format")
            return None

        # New API response structure
        if "basicInfo" not in data:
            print("basicInfo missing:", data)
            return None

        if "profileInfo" not in data:
            print("profileInfo missing:", data)
            return None

        return data

    except requests.exceptions.RequestException as e:

        print("Player API Connection Error:", str(e))
        return None

    except ValueError as e:

        print("Player API JSON Error:", str(e))
        return None

    except Exception as e:

        print("Player API Error:", str(e))
        return None


# ================= IMAGE FETCH =================

def fetch_image(url):

    try:

        response = session.get(
            url,
            timeout=IMAGE_TIMEOUT
        )

        response.raise_for_status()

        return Image.open(
            BytesIO(response.content)
        ).convert("RGBA")

    except Exception as e:

        print("Image Error:", url, str(e))
        return None


# ================= OUTFIT IMAGE ROUTE =================

@app.route('/outfit-image', methods=['GET'])
def outfit_image():

    uid = request.args.get('uid')

    key = request.args.get('key')

    if key != API_KEY:

        return jsonify({
            'error': 'Invalid API key'
        }), 401

    if not uid:

        return jsonify({
            'error': 'Missing uid'
        }), 400

    # ------- PLAYER INFO -------

    data = fetch_player_info(uid)

    if not data:

        return jsonify({
            'error': 'Player info unavailable'
        }), 502

    # ------- NEW API DATA PATHS -------

    profile_info = data.get("profileInfo", {})

    basic_info = data.get("basicInfo", {})

    outfit_ids = profile_info.get("clothes", []) or []

    weapon_ids = basic_info.get("weaponSkinShows", []) or []

    # ------- 7 OUTFIT SLOTS -------

    required_starts = [
        "211",
        "214",
        "211",
        "203",
        "204",
        "205",
        "203"
    ]

    fallback_ids = [
        "211000000",
        "214000000",
        "208000000",
        "203000000",
        "204000000",
        "205000000",
        "212000000"
    ]

    used_ids = set()

    selected_ids = []

    # ------- MATCH OUTFIT IDS -------

    for idx, code in enumerate(required_starts):

        matched = None

        for oid in outfit_ids:

            item_id = str(oid)

            if (
                item_id.startswith(code)
                and item_id not in used_ids
            ):

                matched = item_id

                used_ids.add(item_id)

                break

        if not matched:

            matched = fallback_ids[idx]

        selected_ids.append(matched)

    # ------- FETCH 7 OUTFIT IMAGES -------

    futures = []

    for item_id in selected_ids:

        image_url = ICON_API.format(item_id)

        futures.append(
            executor.submit(
                fetch_image,
                image_url
            )
        )

    # ------- WEAPON SKIN -------

    weapon_img = None

    if weapon_ids:

        weapon_url = ICON_API.format(
            weapon_ids[0]
        )

        weapon_img = fetch_image(weapon_url)

    # ------- BACKGROUND -------

    bg_path = os.path.join(
        os.path.dirname(__file__),
        BACKGROUND_FILENAME
    )

    if not os.path.exists(bg_path):

        return jsonify({
            'error': 'Background image not found'
        }), 500

    try:

        bg = Image.open(bg_path).convert("RGBA")

    except Exception as e:

        print("Background Error:", str(e))

        return jsonify({
            'error': 'Background image error'
        }), 500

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

    canvas.paste(
        bg,
        (offset_x, offset_y),
        bg
    )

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

        if img is None:
            continue

        paste_x = (
            offset_x
            + int(positions[idx]['x'] * scale)
        )

        paste_y = (
            offset_y
            + int(positions[idx]['y'] * scale)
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

    # ------- PASTE WEAPON -------

    if weapon_img is not None:

        size = int(150 * scale)

        weapon_x = (
            offset_x
            + int(60 * scale)
        )

        weapon_y = (
            offset_y
            + int(350 * scale)
        )

        weapon_img = weapon_img.resize(
            (size, size),
            Image.LANCZOS
        )

        canvas.paste(
            weapon_img,
            (weapon_x, weapon_y),
            weapon_img
        )

    # ------- OUTPUT PNG -------

    output = BytesIO()

    canvas.save(
        output,
        format='PNG'
    )

    output.seek(0)

    return send_file(
        output,
        mimetype='image/png',
        download_name='outfit.png'
    )


# ================= HEALTH CHECK =================

@app.route('/', methods=['GET'])
def home():

    return jsonify({
        'status': 'online',
        'message': 'MARUF Outfit Image API',
        'endpoint': '/outfit-image?uid=PLAYER_UID&key=MARUF'
    })


# ================= VERCEL / HOSTING READY =================
