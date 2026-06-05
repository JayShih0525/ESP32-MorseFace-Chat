import base64
import json
import os
import uuid
from io import BytesIO

import numpy as np
from PIL import Image, ImageOps

# High accuracy engine. If installed, this project will use it first.
try:
    import face_recognition
    FACE_RECOGNITION_AVAILABLE = True
except Exception:
    face_recognition = None
    FACE_RECOGNITION_AVAILABLE = False

# Fallback engine.
try:
    import cv2
    OPENCV_AVAILABLE = True
except Exception:
    cv2 = None
    OPENCV_AVAILABLE = False

FACE_UPLOAD_DIR = os.path.join("uploads", "faces")
os.makedirs(FACE_UPLOAD_DIR, exist_ok=True)


def _strip_data_url(image_data):
    if not image_data:
        raise ValueError("No image data")
    if isinstance(image_data, bytes):
        return image_data
    if isinstance(image_data, str):
        if image_data.startswith("data:image") and "," in image_data:
            image_data = image_data.split(",", 1)[1]
        return base64.b64decode(image_data)
    raise ValueError("Unsupported image data format")


def _load_pil_image(image_data):
    raw = _strip_data_url(image_data)
    img = Image.open(BytesIO(raw))
    img = ImageOps.exif_transpose(img).convert("RGB")
    return img, raw


def _save_image(raw_bytes, prefix="face"):
    filename = f"{prefix}_{uuid.uuid4().hex}.jpg"
    path = os.path.join(FACE_UPLOAD_DIR, filename)
    with open(path, "wb") as f:
        f.write(raw_bytes)
    return path


def _pil_to_numpy_rgb(pil_img):
    return np.array(pil_img.convert("RGB"))


# ======================================================
# face_recognition 128D embedding engine
# ======================================================

def _face_recognition_encoding_from_image_data(image_data):
    if not FACE_RECOGNITION_AVAILABLE:
        raise RuntimeError("face_recognition is not available")

    pil_img, raw = _load_pil_image(image_data)
    img_np = _pil_to_numpy_rgb(pil_img)

    locations = face_recognition.face_locations(img_np, model="hog")
    if not locations:
        raise ValueError("No face detected")

    def area(loc):
        top, right, bottom, left = loc
        return max(0, right - left) * max(0, bottom - top)

    locations = sorted(locations, key=area, reverse=True)
    encodings = face_recognition.face_encodings(img_np, known_face_locations=[locations[0]])

    if not encodings:
        raise ValueError("Cannot create face encoding")

    return encodings[0].astype(float).tolist(), raw


def _face_recognition_distance(a, b):
    a_np = np.array(a, dtype=np.float64)
    b_np = np.array(b, dtype=np.float64)
    if a_np.shape != (128,) or b_np.shape != (128,):
        return 999999.0
    return float(np.linalg.norm(a_np - b_np))


# ======================================================
# OpenCV LBP fallback engine
# ======================================================

def _center_crop_face(pil_img):
    w, h = pil_img.size
    side = min(w, h)
    left = (w - side) // 2
    top = (h - side) // 2
    return pil_img.crop((left, top, left + side, top + side))


def _opencv_detect_largest_face(pil_img):
    if not OPENCV_AVAILABLE:
        return _center_crop_face(pil_img)

    img_rgb = _pil_to_numpy_rgb(pil_img)
    gray = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2GRAY)
    cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    detector = cv2.CascadeClassifier(cascade_path)
    faces = detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(80, 80))

    if len(faces) == 0:
        return _center_crop_face(pil_img)

    faces = sorted(faces, key=lambda r: r[2] * r[3], reverse=True)
    x, y, w, h = faces[0]
    margin = int(0.22 * max(w, h))
    left = max(0, x - margin)
    top = max(0, y - margin)
    right = min(pil_img.width, x + w + margin)
    bottom = min(pil_img.height, y + h + margin)
    return pil_img.crop((left, top, right, bottom))


def _lbp_histogram(gray_np):
    gray = gray_np.astype(np.uint8)
    h, w = gray.shape
    if h < 3 or w < 3:
        return [0.0] * 256

    lbp = np.zeros((h - 2, w - 2), dtype=np.uint8)
    center = gray[1:h - 1, 1:w - 1]

    lbp |= ((gray[0:h - 2, 0:w - 2] >= center) << 7).astype(np.uint8)
    lbp |= ((gray[0:h - 2, 1:w - 1] >= center) << 6).astype(np.uint8)
    lbp |= ((gray[0:h - 2, 2:w] >= center) << 5).astype(np.uint8)
    lbp |= ((gray[1:h - 1, 2:w] >= center) << 4).astype(np.uint8)
    lbp |= ((gray[2:h, 2:w] >= center) << 3).astype(np.uint8)
    lbp |= ((gray[2:h, 1:w - 1] >= center) << 2).astype(np.uint8)
    lbp |= ((gray[2:h, 0:w - 2] >= center) << 1).astype(np.uint8)
    lbp |= ((gray[1:h - 1, 0:w - 2] >= center) << 0).astype(np.uint8)

    hist, _ = np.histogram(lbp.ravel(), bins=256, range=(0, 256))
    hist = hist.astype(np.float64)
    total = hist.sum()
    if total > 0:
        hist /= total
    return hist.tolist()


def _opencv_signature_from_image_data(image_data):
    pil_img, raw = _load_pil_image(image_data)
    face_img = _opencv_detect_largest_face(pil_img).convert("L").resize((128, 128))
    hist = _lbp_histogram(np.array(face_img))
    return hist, raw


def _opencv_distance(a, b):
    a_np = np.array(a, dtype=np.float64)
    b_np = np.array(b, dtype=np.float64)
    if a_np.shape != b_np.shape:
        return 999999.0
    eps = 1e-10
    return float(0.5 * np.sum(((a_np - b_np) ** 2) / (a_np + b_np + eps)))


# ======================================================
# Legacy dHash compatibility
# ======================================================

def _legacy_dhash_from_image_data(image_data):
    pil_img, raw = _load_pil_image(image_data)
    img = ImageOps.grayscale(pil_img)
    w, h = img.size
    side = min(w, h)
    left = (w - side) // 2
    top = (h - side) // 2
    img = img.crop((left, top, left + side, top + side)).resize((17, 16))
    pixels = list(img.getdata())

    bits = []
    for y in range(16):
        row = pixels[y * 17:(y + 1) * 17]
        for x in range(16):
            bits.append("1" if row[x] > row[x + 1] else "0")
    return hex(int("".join(bits), 2))[2:].zfill(64), raw


def _legacy_hamming_distance_hex(a, b):
    try:
        diff = int(a, 16) ^ int(b, 16)
        return bin(diff).count("1")
    except Exception:
        return 999999


# ======================================================
# Public API used by routes.py
# ======================================================

def create_face_signature(image_data):
    """Create one face signature. Prefer face_recognition, fallback to OpenCV, then legacy dHash."""
    if FACE_RECOGNITION_AVAILABLE:
        encoding, raw = _face_recognition_encoding_from_image_data(image_data)
        return {"engine": "face_recognition", "encoding": encoding}, raw

    if OPENCV_AVAILABLE:
        signature, raw = _opencv_signature_from_image_data(image_data)
        return {"engine": "opencv_lbp", "encoding": signature}, raw

    dhash, raw = _legacy_dhash_from_image_data(image_data)
    return {"engine": "legacy_dhash", "encoding": dhash}, raw


def _normalize_image_data_list(image_data=None, image_data_list=None, file_storage=None):
    images = []

    if image_data_list:
        try:
            parsed = json.loads(image_data_list) if isinstance(image_data_list, str) else image_data_list
            if isinstance(parsed, list):
                images.extend([x for x in parsed if x])
        except Exception:
            pass

    if image_data:
        images.append(image_data)

    if file_storage and getattr(file_storage, "filename", ""):
        images.append(file_storage.read())

    return images


def process_face_samples(image_data_list, save_prefix="face"):
    if not image_data_list:
        raise ValueError("No face image provided")

    samples = []
    first_saved_path = None
    errors = []

    for image_data in image_data_list:
        if not image_data:
            continue
        try:
            sample, raw = create_face_signature(image_data)
            samples.append(sample)
            if first_saved_path is None:
                first_saved_path = _save_image(raw, save_prefix)
        except Exception as e:
            errors.append(str(e))

    if not samples:
        if errors:
            raise ValueError("Face processing failed: " + "; ".join(errors[:3]))
        raise ValueError("No valid face sample")

    payload = {
        "version": 2,
        "engine": samples[0].get("engine", "unknown"),
        "samples": samples,
    }
    return json.dumps(payload), first_saved_path


def process_face_input(image_data=None, file_storage=None, username=None, image_data_list=None, save_prefix=None, **_kwargs):
    """Backward-compatible register helper used by routes.py."""
    prefix = save_prefix or (f"face_{username}" if username else "face")
    images = _normalize_image_data_list(image_data=image_data, image_data_list=image_data_list, file_storage=file_storage)
    return process_face_samples(images, save_prefix=prefix)


def process_face_probe(image_data):
    sample, _raw = create_face_signature(image_data)
    return sample


def process_face_probe_list(image_data_list):
    probes = []
    for image_data in image_data_list or []:
        if not image_data:
            continue
        try:
            probes.append(process_face_probe(image_data))
        except Exception:
            pass
    return probes


def parse_stored_face_data(face_hash):
    if not face_hash:
        return []

    try:
        data = json.loads(face_hash)
        if isinstance(data, dict):
            if isinstance(data.get("samples"), list):
                return data["samples"]
            if "encoding" in data:
                return [data]
        if isinstance(data, list) and len(data) == 128:
            return [{"engine": "face_recognition", "encoding": data}]
    except Exception:
        pass

    if isinstance(face_hash, str) and len(face_hash.strip()) >= 16:
        return [{"engine": "legacy_dhash", "encoding": face_hash.strip()}]

    return []


def face_sample_distance(probe, stored):
    if not probe or not stored:
        return 999999.0

    p_engine = probe.get("engine")
    s_engine = stored.get("engine")
    p_encoding = probe.get("encoding")
    s_encoding = stored.get("encoding")

    if p_encoding is None or s_encoding is None:
        return 999999.0

    if p_engine == "face_recognition" and s_engine == "face_recognition":
        return _face_recognition_distance(p_encoding, s_encoding)
    if p_engine == "opencv_lbp" and s_engine == "opencv_lbp":
        return _opencv_distance(p_encoding, s_encoding)
    if p_engine == "legacy_dhash" and s_engine == "legacy_dhash":
        return float(_legacy_hamming_distance_hex(p_encoding, s_encoding))

    return 999999.0


def get_threshold_for_engine(engine):
    if engine == "face_recognition":
        return 0.42
        return 0.55
    if engine == "opencv_lbp":
        return 0.42
    if engine == "legacy_dhash":
        return 38.0
    return 0.0


def find_best_face_match(probes, users):
    if isinstance(probes, dict):
        probes = [probes]
    if not probes:
        return None, 999999.0

    best_user = None
    best_distance = 999999.0
    best_engine = None

    for user in users:
        stored_samples = parse_stored_face_data(user.get("face_hash"))
        if not stored_samples:
            continue

        for probe in probes:
            for stored in stored_samples:
                distance = face_sample_distance(probe, stored)
                if distance < best_distance:
                    best_distance = distance
                    best_user = dict(user)
                    best_engine = probe.get("engine")

    if best_user is None:
        return None, best_distance

    threshold = get_threshold_for_engine(best_engine)
    best_user["face_match_model"] = best_engine
    best_user["face_match_score"] = best_distance

    if best_distance <= threshold:
        return best_user, best_distance

    return None, best_distance


def get_face_engine_name():
    if FACE_RECOGNITION_AVAILABLE:
        return "face_recognition"
    if OPENCV_AVAILABLE:
        return "opencv_lbp"
    return "legacy_dhash"
