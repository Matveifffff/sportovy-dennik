import duckdb
import bcrypt
from pathlib import Path

# Указываем путь к файлу базы данных DuckDB в корне проекта
DB_PATH = Path(__file__).resolve().parent.parent / "sportovy_dennik.duckdb"

def get_connection():
    """Функция подключения к базе данных DuckDB."""
    return duckdb.connect(str(DB_PATH))

def hash_password(password: str) -> str:
    """Шифрует пароль в безопасный хэш через bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

def init_db():
    """Инициализирует таблицы и добавляет стартовые данные, если пусто."""
    conn = get_connection()
    try:
        # Создаем счетчики (последовательности) для генерации ID
        conn.execute("CREATE SEQUENCE IF NOT EXISTS seq_users START 1;")
        conn.execute("CREATE SEQUENCE IF NOT EXISTS seq_groups START 1;")
        conn.execute("CREATE SEQUENCE IF NOT EXISTS seq_activities START 1;")

        # Таблица пользователей
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY DEFAULT nextval('seq_users'),
                username VARCHAR UNIQUE NOT NULL,
                password_hash VARCHAR NOT NULL,
                role VARCHAR NOT NULL CHECK (role IN ('admin', 'member'))
            );
        """)

        # Таблица тренировочных групп
        conn.execute("""
            CREATE TABLE IF NOT EXISTS training_groups (
                id INTEGER PRIMARY KEY DEFAULT nextval('seq_groups'),
                name VARCHAR UNIQUE NOT NULL,
                description VARCHAR
            );
        """)

        # Связующая таблица M:N (Многие ко многим: пользователь <-> группа)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS user_groups (
                user_id INTEGER NOT NULL REFERENCES users(id),
                group_id INTEGER NOT NULL REFERENCES training_groups(id),
                joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, group_id)
            );
        """)

        # Главная таблица спортивных активностей
        conn.execute("""
            CREATE TABLE IF NOT EXISTS activities (
                id INTEGER PRIMARY KEY DEFAULT nextval('seq_activities'),
                user_id INTEGER NOT NULL REFERENCES users(id),
                group_id INTEGER REFERENCES training_groups(id),
                sport_type VARCHAR NOT NULL,
                activity_date DATE NOT NULL,
                duration_min DOUBLE NOT NULL,
                distance_km DOUBLE NOT NULL,
                calories INTEGER NOT NULL,
                avg_heart_rate INTEGER,
                notes VARCHAR
            );
        """)

        # Проверяем, есть ли пользователи в базе. Если нет — заполняем тестовыми.
        user_count = conn.execute("SELECT COUNT(*) FROM users;").fetchone()[0]
        if user_count == 0:
            admin_pw = hash_password("admin123")
            user1_pw = hash_password("peter123")
            user2_pw = hash_password("jana123")

            # Добавляем пользователей
            conn.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?), (?, ?, ?), (?, ?, ?);",
                ["admin", admin_pw, "admin", "peter", user1_pw, "member", "jana", user2_pw, "member"]
            )

            # Добавляем группы
            conn.execute(
                "INSERT INTO training_groups (name, description) VALUES (?, ?), (?, ?);",
                [
                    "Maratónsky klub BA", "Príprava na mestský maratón a polmaratón",
                    "Cyklo partia Karpaty", "Víkendové výjazdy po Malých Karpatoch"
                ]
            )

            # Связываем пользователей с группами (M:N)
            conn.execute(
                "INSERT INTO user_groups (user_id, group_id) VALUES (?, ?), (?, ?), (?, ?), (?, ?);",
                [1, 1, 1, 2, 2, 1, 3, 2]
            )

            # Добавляем стартовые активности
            sample_activities = [
                (2, 1, "Beh", "2026-10-01", 45.0, 8.5, 520, 152, "Ranný výklus po hrádzi"),
                (2, 1, "Beh", "2026-10-05", 62.0, 12.0, 740, 160, "Tempový beh"),
                (3, 2, "Cyklistika", "2026-10-03", 110.0, 42.0, 1150, 148, "Výjazd na Biely kríž"),
                (1, 1, "Beh", "2026-10-15", 50.0, 10.2, 630, 155, "Spoločný tréning skupiny"),
            ]
            conn.executemany(
                """
                INSERT INTO activities 
                (user_id, group_id, sport_type, activity_date, duration_min, distance_km, calories, avg_heart_rate, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                sample_activities
            )
    finally:
        conn.close()