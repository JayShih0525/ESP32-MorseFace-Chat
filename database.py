import mysql.connector
from werkzeug.security import generate_password_hash, check_password_hash

DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "",
    "database": "Embedded-System",
}


def get_db_connection():
    return mysql.connector.connect(**DB_CONFIG)

def init_db():
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INT AUTO_INCREMENT PRIMARY KEY,
            username VARCHAR(50) NOT NULL UNIQUE,
            password_hash VARCHAR(255) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

            face_enabled BOOLEAN NOT NULL DEFAULT FALSE,
            face_hash LONGTEXT NULL,
            face_image_path VARCHAR(255) NULL,

            buzzer_enabled BOOLEAN NOT NULL DEFAULT TRUE
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS methods (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(100) NOT NULL UNIQUE,
            description VARCHAR(255)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS method_rules (
            id INT AUTO_INCREMENT PRIMARY KEY,
            method_id INT NOT NULL,
            plain_text VARCHAR(1) NOT NULL,
            encoded_text VARCHAR(30) NOT NULL,

            UNIQUE KEY uniq_method_plain (method_id, plain_text),
            UNIQUE KEY uniq_method_encoded (method_id, encoded_text),

            FOREIGN KEY (method_id) REFERENCES methods(id) ON DELETE CASCADE
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS chat_rooms (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            is_group BOOLEAN NOT NULL DEFAULT TRUE,
            created_by INT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE CASCADE
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS room_members (
            room_id INT NOT NULL,
            user_id INT NOT NULL,

            PRIMARY KEY (room_id, user_id),

            FOREIGN KEY (room_id) REFERENCES chat_rooms(id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INT AUTO_INCREMENT PRIMARY KEY,
            room_id INT NOT NULL,
            sender_id INT NOT NULL,
            method_id INT NOT NULL,
            plain_text TEXT NOT NULL,
            encoded_text TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (room_id) REFERENCES chat_rooms(id) ON DELETE CASCADE,
            FOREIGN KEY (sender_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (method_id) REFERENCES methods(id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS room_read_states (
            room_id INT NOT NULL,
            user_id INT NOT NULL,
            last_read_message_id INT NOT NULL DEFAULT 0,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

            PRIMARY KEY (room_id, user_id),

            FOREIGN KEY (room_id) REFERENCES chat_rooms(id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS morse_signal_logs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT DEFAULT NULL,
            esp32_ip VARCHAR(50) DEFAULT NULL,

            morse_signal VARCHAR(10) NOT NULL,

            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

            KEY idx_signal_user_created (user_id, created_at),
            KEY idx_morse_signal (morse_signal)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS morse_decode_logs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT DEFAULT NULL,
            esp32_ip VARCHAR(50) DEFAULT NULL,
            page VARCHAR(50) DEFAULT NULL,

            method_id INT DEFAULT NULL,

            morse_code VARCHAR(100) NOT NULL,
            dot_count INT NOT NULL DEFAULT 0,
            dash_count INT NOT NULL DEFAULT 0,

            success BOOLEAN NOT NULL DEFAULT FALSE,
            decoded_char VARCHAR(20) DEFAULT NULL,

            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

            KEY idx_decode_user_created (user_id, created_at),
            KEY idx_decode_page (page),
            KEY idx_decode_method_id (method_id),
            KEY idx_decode_success (success),
            KEY idx_decode_char (decoded_char)
        )
    """)

    conn.commit()
    cur.close()
    conn.close()

    ensure_default_method()

def fetch_one(query, params=()):
    conn = get_db_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute(query, params)
    row = cur.fetchone()
    cur.close()
    conn.close()
    return row


def fetch_all(query, params=()):
    conn = get_db_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute(query, params)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows


def execute(query, params=()):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(query, params)
    conn.commit()
    last_id = cur.lastrowid
    cur.close()
    conn.close()
    return last_id


def create_user(username, password, face_hash=None, face_image_path=None, face_enabled=False):
    username = username.strip()
    if not username or not password:
        raise ValueError("Username and password are required")
    return execute(
        """
        INSERT INTO users (username, password_hash, face_enabled, face_hash, face_image_path)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (username, generate_password_hash(password), bool(face_enabled and face_hash), face_hash, face_image_path),
    )


def verify_user(username, password):
    user = fetch_one("SELECT * FROM users WHERE username=%s", (username.strip(),))
    if user and check_password_hash(user["password_hash"], password):
        return user
    return None


def get_user(user_id):
    return fetch_one("SELECT id, username, buzzer_enabled, face_enabled FROM users WHERE id=%s", (user_id,))


def update_username(user_id, new_username):
    new_username = (new_username or "").strip()
    if not new_username:
        raise ValueError("Username cannot be empty")
    execute("UPDATE users SET username=%s WHERE id=%s", (new_username, user_id))


def update_password(user_id, new_password):
    if not new_password:
        raise ValueError("Password cannot be empty")
    execute("UPDATE users SET password_hash=%s WHERE id=%s", (generate_password_hash(new_password), user_id))


def update_buzzer_enabled(user_id, enabled):
    execute("UPDATE users SET buzzer_enabled=%s WHERE id=%s", (bool(enabled), user_id))


def update_user_face(user_id, face_hash, face_image_path):
    execute(
        "UPDATE users SET face_enabled=%s, face_hash=%s, face_image_path=%s WHERE id=%s",
        (bool(face_hash), face_hash, face_image_path, user_id),
    )


def disable_user_face(user_id):
    execute("UPDATE users SET face_enabled=FALSE, face_hash=NULL, face_image_path=NULL WHERE id=%s", (user_id,))


def get_face_enabled_users():
    return fetch_all(
        "SELECT id, username, face_hash FROM users WHERE face_enabled=TRUE AND face_hash IS NOT NULL"
    )


def get_user_buzzer_enabled(user_id):
    row = fetch_one("SELECT buzzer_enabled FROM users WHERE id=%s", (user_id,))
    return bool(row and row.get("buzzer_enabled"))


def get_users_except(user_id):
    return fetch_all("SELECT id, username FROM users WHERE id <> %s ORDER BY username", (user_id,))


def get_methods():
    return fetch_all("SELECT id, name, description FROM methods ORDER BY id")


def get_method(method_id):
    return fetch_one("SELECT id, name, description FROM methods WHERE id=%s", (method_id,))


def get_method_by_name(method_name):
    return fetch_one("SELECT id, name, description FROM methods WHERE name=%s LIMIT 1", (method_name,))


def get_method_rules(method_id):
    return fetch_all(
        "SELECT plain_text, encoded_text FROM method_rules WHERE method_id=%s ORDER BY plain_text",
        (method_id,),
    )


def get_rule_maps(method_id):
    rules = get_method_rules(method_id)
    plain_to_encoded = {r["plain_text"]: r["encoded_text"] for r in rules}
    encoded_to_plain = {r["encoded_text"]: r["plain_text"] for r in rules}
    return plain_to_encoded, encoded_to_plain


def parse_and_validate_rules(rules_text):
    required = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")
    plain_set, encoded_set, parsed = set(), set(), []
    for line_no, line in enumerate(rules_text.strip().splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        if "=" not in line:
            raise ValueError(f"Line {line_no}: missing '='")
        plain, encoded = line.split("=", 1)
        plain, encoded = plain.strip().upper(), encoded.strip()
        if len(plain) != 1 or plain not in required:
            raise ValueError(f"Line {line_no}: plain text must be A-Z or 0-9")
        if not encoded or any(ch not in ".-" for ch in encoded):
            raise ValueError(f"Line {line_no}: encoded text can only contain . and -")
        if plain in plain_set:
            raise ValueError(f"Duplicate plain text: {plain}")
        if encoded in encoded_set:
            raise ValueError(f"Duplicate encoded text: {encoded}")
        plain_set.add(plain)
        encoded_set.add(encoded)
        parsed.append((plain, encoded))
    missing = required - plain_set
    if missing:
        raise ValueError("Missing rules for: " + ", ".join(sorted(missing)))
    return parsed


def create_method_with_rules(name, description, rules_text):
    parsed = parse_and_validate_rules(rules_text)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO methods (name, description) VALUES (%s, %s)", (name.strip(), description.strip()))
        method_id = cur.lastrowid
        for plain, encoded in parsed:
            cur.execute(
                "INSERT INTO method_rules (method_id, plain_text, encoded_text) VALUES (%s, %s, %s)",
                (method_id, plain, encoded),
            )
        conn.commit()
        return method_id
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def delete_method(method_id):
    execute("DELETE FROM methods WHERE id=%s", (method_id,))


def ensure_default_method():
    if get_method_by_name("Morse Code"):
        return
    create_method_with_rules("Morse Code", "Default dot/dash Morse mapping", DEFAULT_RULES)


def encode_text(text, method_id):
    text = text.upper().strip()
    plain_to_encoded, _ = get_rule_maps(method_id)
    result = []
    for ch in text:
        if ch == " ":
            result.append("|")
        elif ch in plain_to_encoded:
            result.append(plain_to_encoded[ch])
        else:
            raise ValueError("Only A-Z, 0-9 and spaces are supported")
    return " / ".join(result)


def decode_text(encoded, method_id):
    _, encoded_to_plain = get_rule_maps(method_id)
    out = []
    for part in [p.strip() for p in encoded.split("/")]:
        if part == "|":
            out.append(" ")
        elif part in encoded_to_plain:
            out.append(encoded_to_plain[part])
        else:
            raise ValueError(f"Cannot decode: {part}")
    return "".join(out)


def create_group_room(name, creator_id, member_ids):
    room_id = execute(
        "INSERT INTO chat_rooms (name, is_group, created_by) VALUES (%s, TRUE, %s)",
        (name.strip(), creator_id),
    )
    add_room_member(room_id, creator_id)
    for mid in set(member_ids):
        add_room_member(room_id, int(mid))
    return room_id


def get_existing_direct_room(user_id, other_user_id):
    """Return the existing 1-to-1 room for the same two users, regardless of order."""
    user_id = int(user_id)
    other_user_id = int(other_user_id)
    return fetch_one(
        """
        SELECT r.id, r.name
        FROM chat_rooms r
        JOIN room_members rm ON rm.room_id = r.id
        WHERE r.is_group = FALSE
          AND rm.user_id IN (%s, %s)
        GROUP BY r.id, r.name
        HAVING COUNT(DISTINCT rm.user_id) = 2
           AND (SELECT COUNT(*) FROM room_members x WHERE x.room_id = r.id) = 2
        LIMIT 1
        """,
        (user_id, other_user_id),
    )


def create_direct_room(user_id, other_user_id):
    user_id = int(user_id)
    other_user_id = int(other_user_id)
    if user_id == other_user_id:
        raise ValueError("You cannot create a direct room with yourself")

    existing = get_existing_direct_room(user_id, other_user_id)
    if existing:
        return existing["id"]

    other = get_user(other_user_id)
    me = get_user(user_id)
    if not other or not me:
        raise ValueError("User not found")

    # Stable room name, so A+B and B+A look the same in the room list.
    names = sorted([me["username"], other["username"]])
    name = f"{names[0]} & {names[1]}"
    room_id = execute(
        "INSERT INTO chat_rooms (name, is_group, created_by) VALUES (%s, FALSE, %s)",
        (name, user_id),
    )
    add_room_member(room_id, user_id)
    add_room_member(room_id, other_user_id)
    return room_id


def add_room_member(room_id, user_id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("INSERT IGNORE INTO room_members (room_id, user_id) VALUES (%s, %s)", (room_id, user_id))
    conn.commit()
    cur.close()
    conn.close()


def get_user_rooms(user_id):
    return fetch_all(
        """
        SELECT r.id, r.name, r.is_group, r.created_at,
               COALESCE((
                   SELECT COUNT(*)
                   FROM messages m
                   LEFT JOIN room_read_states rs
                     ON rs.room_id = r.id AND rs.user_id = %s
                   WHERE m.room_id = r.id
                     AND m.sender_id <> %s
                     AND m.id > COALESCE(rs.last_read_message_id, 0)
               ), 0) AS unread_count
        FROM chat_rooms r
        JOIN room_members rm ON rm.room_id = r.id
        WHERE rm.user_id = %s
        ORDER BY r.created_at DESC, r.id DESC
        """,
        (user_id, user_id, user_id),
    )


def is_room_member(room_id, user_id):
    return fetch_one("SELECT 1 FROM room_members WHERE room_id=%s AND user_id=%s", (room_id, user_id)) is not None


def get_room_member_ids(room_id):
    rows = fetch_all("SELECT user_id FROM room_members WHERE room_id=%s", (room_id,))
    return [int(r["user_id"]) for r in rows]


def mark_room_read(room_id, user_id):
    row = fetch_one("SELECT COALESCE(MAX(id), 0) AS max_id FROM messages WHERE room_id=%s", (room_id,))
    last_id = int(row["max_id"] or 0)
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO room_read_states (room_id, user_id, last_read_message_id)
        VALUES (%s, %s, %s)
        ON DUPLICATE KEY UPDATE last_read_message_id=VALUES(last_read_message_id)
        """,
        (room_id, user_id, last_id),
    )
    conn.commit()
    cur.close()
    conn.close()


def save_message(room_id, sender_id, method_id, plain_text):
    encoded = encode_text(plain_text, method_id)
    return execute(
        "INSERT INTO messages (room_id, sender_id, method_id, plain_text, encoded_text) VALUES (%s, %s, %s, %s, %s)",
        (room_id, sender_id, method_id, plain_text.upper().strip(), encoded),
    )


def get_messages(room_id, limit=80):
    messages = fetch_all(
        """
        SELECT 
            m.id,
            m.plain_text,
            m.encoded_text,
            m.created_at,
            u.username,
            meth.name AS method_name
        FROM messages m
        JOIN users u ON u.id = m.sender_id
        JOIN methods meth ON meth.id = m.method_id
        WHERE m.room_id = %s
        ORDER BY m.id DESC
        LIMIT %s
        """,
        (room_id, limit),
    )[::-1]

    for m in messages:
        if m.get("created_at"):
            try:
                m["created_at"] = m["created_at"].strftime("%Y-%m-%d %H:%M:%S")
            except AttributeError:
                m["created_at"] = str(m["created_at"])

    return messages

def update_user_face(user_id, face_hash, face_image_path=None):
    execute(
        """
        UPDATE users
        SET face_enabled = 1,
            face_hash = %s,
            face_image_path = %s
        WHERE id = %s
        """,
        (face_hash, face_image_path, user_id),
    )

def log_morse_signal(user_id=None, esp32_ip=None, morse_signal=None):
    return execute(
        """
        INSERT INTO morse_signal_logs
        (user_id, esp32_ip, morse_signal)
        VALUES (%s, %s, %s)
        """,
        (
            user_id,
            esp32_ip,
            morse_signal,
        ),
    )

def log_morse_decode(user_id=None, esp32_ip=None, page=None,
                     method_id=None,
                     morse_code=None, dot_count=0, dash_count=0,
                     success=False,
                     decoded_char=None):
    return execute(
        """
        INSERT INTO morse_decode_logs
        (
            user_id, esp32_ip, page,
            method_id,
            morse_code,
            dot_count, dash_count,
            success,
            decoded_char
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            user_id,
            esp32_ip,
            page,
            method_id,
            morse_code,
            dot_count,
            dash_count,
            1 if success else 0,
            decoded_char,
        ),
    )

DEFAULT_RULES = """A=.-
B=-...
C=-.-.
D=-..
E=.
F=..-.
G=--.
H=....
I=..
J=.---
K=-.-
L=.-..
M=--
N=-.
O=---
P=.--.
Q=--.-
R=.-.
S=...
T=-
U=..-
V=...-
W=.--
X=-..-
Y=-.--
Z=--..
0=-----
1=.----
2=..---
3=...--
4=....-
5=.....
6=-....
7=--...
8=---..
9=----."""