import csv
import io
from contextlib import asynccontextmanager
from typing import List, Optional
from fastapi import FastAPI, HTTPException, Depends, UploadFile, File, Query, status, Header
from pydantic import ValidationError

from server.db import get_connection, init_db, hash_password
from server.auth import (
    verify_password,
    create_access_token,
    revoke_token,
    get_current_user,
    require_admin,
    get_user_group_ids,
)
from server.modely import (
    UserRegister,
    UserLogin,
    TokenResponse,
    GroupCreate,
    ActivityCreate,
    ActivityUpdate,
    ActivityResponse,
    ImportResult,
    ImportErrorItem,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Športový denník - REST API",
    description="Semestrálne zadanie Tvorba softvéru v IKT (FastAPI + DuckDB)",
    version="1.0.0",
    lifespan=lifespan,
)


def _format_activity(row: tuple) -> dict:
    duration = float(row[5])
    distance = float(row[6])
    avg_speed = round((distance / (duration / 60.0)), 2) if duration > 0 else 0.0
    return {
        "id": row[0],
        "user_id": row[1],
        "group_id": row[2],
        "sport_type": row[3],
        "activity_date": row[4],
        "duration_min": duration,
        "distance_km": distance,
        "calories": row[7],
        "avg_heart_rate": row[8],
        "notes": row[9] or "",
        "username": row[10],
        "group_name": row[11],
        "avg_speed_kmh": avg_speed,
    }


@app.post("/auth/register", status_code=status.HTTP_201_CREATED, tags=["Autentifikácia"])
def register_user(payload: UserRegister):
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT id FROM users WHERE username = ?;", [payload.username]
        ).fetchone()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Používateľské meno už existuje."
            )
        pw_hash = hash_password(payload.password)
        row = conn.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?) RETURNING id, username, role;",
            [payload.username, pw_hash, payload.role]
        ).fetchone()
        return {"id": row[0], "username": row[1], "role": row[2]}
    finally:
        conn.close()


@app.post("/auth/login", response_model=TokenResponse, tags=["Autentifikácia"])
def login_user(payload: UserLogin):
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id, username, password_hash, role FROM users WHERE username = ?;",
            [payload.username]
        ).fetchone()
        if not row or not verify_password(payload.password, row[2]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Nesprávne používateľské meno alebo heslo."
            )
        user_data = {"id": row[0], "username": row[1], "role": row[3]}
        token = create_access_token(user_data)
        return TokenResponse(
            access_token=token,
            username=row[1],
            role=row[3],
            user_id=row[0]
        )
    finally:
        conn.close()


@app.post("/auth/logout", tags=["Autentifikácia"])
def logout_user(authorization: str = Header(None), user: dict = Depends(get_current_user)):
    token = authorization.split(" ", 1)[1].strip()
    revoke_token(token)
    return {"detail": "Úspešne odhlásený."}


@app.get("/groups", tags=["Tréningové skupiny"])
def list_groups(user: dict = Depends(get_current_user)):
    conn = get_connection()
    try:
        if user["role"] == "admin":
            rows = conn.execute("SELECT id, name, description FROM training_groups ORDER BY id;").fetchall()
        else:
            rows = conn.execute(
                """
                SELECT g.id, g.name, g.description
                FROM training_groups g
                JOIN user_groups ug ON g.id = ug.group_id
                WHERE ug.user_id = ?
                ORDER BY g.id;
                """,
                [user["id"]]
            ).fetchall()
        return [{"id": r[0], "name": r[1], "description": r[2]} for r in rows]
    finally:
        conn.close()


@app.post("/groups", status_code=status.HTTP_201_CREATED, tags=["Tréningové skupiny"])
def create_group(payload: GroupCreate, user: dict = Depends(get_current_user)):
    require_admin(user)
    conn = get_connection()
    try:
        existing = conn.execute("SELECT id FROM training_groups WHERE name = ?;", [payload.name]).fetchone()
        if existing:
            raise HTTPException(status_code=422, detail="Skupina s týmto názvom už existuje.")
        row = conn.execute(
            "INSERT INTO training_groups (name, description) VALUES (?, ?) RETURNING id, name, description;",
            [payload.name, payload.description]
        ).fetchone()
        conn.execute("INSERT INTO user_groups (user_id, group_id) VALUES (?, ?);", [user["id"], row[0]])
        return {"id": row[0], "name": row[1], "description": row[2]}
    finally:
        conn.close()


@app.get("/activities", response_model=List[ActivityResponse], tags=["Športové aktivity"])
def get_activities(
    sport_type: Optional[str] = Query(None, description="Filter podľa typu športu"),
    user: dict = Depends(get_current_user)
):
    conn = get_connection()
    try:
        base_sql = """
            SELECT a.id, a.user_id, a.group_id, a.sport_type, a.activity_date,
                   a.duration_min, a.distance_km, a.calories, a.avg_heart_rate, a.notes,
                   u.username, g.name
            FROM activities a
            JOIN users u ON a.user_id = u.id
            LEFT JOIN training_groups g ON a.group_id = g.id
        """
        conditions = []
        params = []

        if user["role"] != "admin":
            group_ids = get_user_group_ids(user["id"])
            if group_ids:
                placeholders = ", ".join(["?"] * len(group_ids))
                conditions.append(f"(a.user_id = ? OR a.group_id IN ({placeholders}))")
                params.append(user["id"])
                params.extend(group_ids)
            else:
                conditions.append("a.user_id = ?")
                params.append(user["id"])

        if sport_type:
            conditions.append("LOWER(a.sport_type) = LOWER(?)")
            params.append(sport_type.strip())

        if conditions:
            base_sql += " WHERE " + " AND ".join(conditions)

        base_sql += " ORDER BY a.activity_date DESC, a.id DESC;"
        rows = conn.execute(base_sql, params).fetchall()
        return [_format_activity(r) for r in rows]
    finally:
        conn.close()


@app.get("/activities/{activity_id}", response_model=ActivityResponse, tags=["Športové aktivity"])
def get_activity(activity_id: int, user: dict = Depends(get_current_user)):
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT a.id, a.user_id, a.group_id, a.sport_type, a.activity_date,
                   a.duration_min, a.distance_km, a.calories, a.avg_heart_rate, a.notes,
                   u.username, g.name
            FROM activities a
            JOIN users u ON a.user_id = u.id
            LEFT JOIN training_groups g ON a.group_id = g.id
            WHERE a.id = ?;
            """,
            [activity_id]
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Aktivita nebola nájdená.")

        if user["role"] != "admin":
            allowed_groups = get_user_group_ids(user["id"])
            if row[1] != user["id"] and row[2] not in allowed_groups:
                raise HTTPException(status_code=403, detail="Nemáte prístup k tejto aktivite.")

        return _format_activity(row)
    finally:
        conn.close()


@app.post("/activities", response_model=ActivityResponse, status_code=status.HTTP_201_CREATED, tags=["Športové aktivity"])
def create_activity(payload: ActivityCreate, user: dict = Depends(get_current_user)):
    require_admin(user)
    target_user_id = payload.user_id if payload.user_id is not None else user["id"]

    conn = get_connection()
    try:
        u_exists = conn.execute("SELECT id FROM users WHERE id = ?;", [target_user_id]).fetchone()
        if not u_exists:
            raise HTTPException(status_code=422, detail="Zadaný user_id neexistuje.")

        if payload.group_id is not None:
            g_exists = conn.execute("SELECT id FROM training_groups WHERE id = ?;", [payload.group_id]).fetchone()
            if not g_exists:
                raise HTTPException(status_code=422, detail="Zadaný group_id neexistuje.")

        inserted_id = conn.execute(
            """
            INSERT INTO activities 
            (user_id, group_id, sport_type, activity_date, duration_min, distance_km, calories, avg_heart_rate, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            RETURNING id;
            """,
            [
                target_user_id, payload.group_id, payload.sport_type, payload.activity_date,
                payload.duration_min, payload.distance_km, payload.calories, payload.avg_heart_rate, payload.notes
            ]
        ).fetchone()[0]
    finally:
        conn.close()

    return get_activity(inserted_id, user)


@app.put("/activities/{activity_id}", response_model=ActivityResponse, tags=["Športové aktivity"])
def update_activity(activity_id: int, payload: ActivityUpdate, user: dict = Depends(get_current_user)):
    require_admin(user)
    conn = get_connection()
    try:
        exists = conn.execute("SELECT id FROM activities WHERE id = ?;", [activity_id]).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Aktivita na úpravu neexistuje.")

        if payload.group_id is not None:
            g_exists = conn.execute("SELECT id FROM training_groups WHERE id = ?;", [payload.group_id]).fetchone()
            if not g_exists:
                raise HTTPException(status_code=422, detail="Zadaný group_id neexistuje.")

        conn.execute(
            """
            UPDATE activities
            SET sport_type = ?, activity_date = ?, duration_min = ?, distance_km = ?,
                calories = ?, avg_heart_rate = ?, group_id = ?, notes = ?
            WHERE id = ?;
            """,
            [
                payload.sport_type, payload.activity_date, payload.duration_min, payload.distance_km,
                payload.calories, payload.avg_heart_rate, payload.group_id, payload.notes, activity_id
            ]
        )
    finally:
        conn.close()

    return get_activity(activity_id, user)


@app.delete("/activities/{activity_id}", tags=["Športové aktivity"])
def delete_activity(activity_id: int, user: dict = Depends(get_current_user)):
    require_admin(user)
    conn = get_connection()
    try:
        exists = conn.execute("SELECT id FROM activities WHERE id = ?;", [activity_id]).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Aktivita na zmazanie neexistuje.")
        conn.execute("DELETE FROM activities WHERE id = ?;", [activity_id])
        return {"detail": f"Aktivita ID {activity_id} bola úspešne zmazaná."}
    finally:
        conn.close()


@app.post("/activities/import", response_model=ImportResult, tags=["Import dát"])
async def import_activities_csv(file: UploadFile = File(...), user: dict = Depends(get_current_user)):
    require_admin(user)
    if not file.filename.endswith(".csv"):
        raise HTTPException(status_code=422, detail="Podporovaný je iba formát .csv")

    raw_bytes = await file.read()
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=422, detail="Súbor musí byť v kódovaní UTF-8.")

    reader = csv.DictReader(io.StringIO(text))
    imported_count = 0
    errors: List[ImportErrorItem] = []

    conn = get_connection()
    try:
        for row_idx, row in enumerate(reader, start=2):
            try:
                clean_row = {
                    "sport_type": row.get("sport_type", ""),
                    "activity_date": row.get("activity_date", ""),
                    "duration_min": row.get("duration_min", ""),
                    "distance_km": row.get("distance_km", ""),
                    "calories": row.get("calories", ""),
                    "avg_heart_rate": int(row["avg_heart_rate"]) if row.get("avg_heart_rate") else None,
                    "group_id": int(row["group_id"]) if row.get("group_id") else None,
                    "user_id": int(row["user_id"]) if row.get("user_id") else user["id"],
                    "notes": row.get("notes", ""),
                }
                validated = ActivityCreate(**clean_row)

                u_ok = conn.execute("SELECT id FROM users WHERE id = ?;", [validated.user_id]).fetchone()
                if not u_ok:
                    raise ValueError(f"Používateľ s user_id={validated.user_id} neexistuje.")

                if validated.group_id is not None:
                    g_ok = conn.execute("SELECT id FROM training_groups WHERE id = ?;", [validated.group_id]).fetchone()
                    if not g_ok:
                        raise ValueError(f"Skupina s group_id={validated.group_id} neexistuje.")

                conn.execute(
                    """
                    INSERT INTO activities 
                    (user_id, group_id, sport_type, activity_date, duration_min, distance_km, calories, avg_heart_rate, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    [
                        validated.user_id, validated.group_id, validated.sport_type,
                        validated.activity_date, validated.duration_min, validated.distance_km,
                        validated.calories, validated.avg_heart_rate, validated.notes
                    ]
                )
                imported_count += 1
            except (ValidationError, ValueError) as exc:
                errors.append(ImportErrorItem(row=row_idx, data=dict(row), error=str(exc)))
    finally:
        conn.close()

    return ImportResult(
        imported_count=imported_count,
        failed_count=len(errors),
        errors=errors
    )


@app.get("/analytics", tags=["Analytika"])
def get_analytics(user: dict = Depends(get_current_user)):
    conn = get_connection()
    try:
        q1_rows = conn.execute("""
            SELECT 
                sport_type,
                COUNT(*) AS pocet_treningov,
                ROUND(SUM(distance_km), 2) AS celkova_vzdialenost_km,
                ROUND(SUM(duration_min), 1) AS celkovy_cas_min,
                ROUND(SUM(distance_km) / (SUM(duration_min) / 60.0), 2) AS priemerna_rychlost_kmh
            FROM activities
            GROUP BY sport_type
            ORDER BY celkova_vzdialenost_km DESC;
        """).fetchall()

        q1_data = [
            {
                "sport_type": r[0],
                "pocet_treningov": r[1],
                "celkova_vzdialenost_km": r[2],
                "celkovy_cas_min": r[3],
                "priemerna_rychlost_kmh": r[4],
            }
            for r in q1_rows
        ]

        q2_rows = conn.execute("""
            SELECT 
                u.username,
                COUNT(a.id) AS pocet_aktivit,
                SUM(a.calories) AS celkove_kalorie,
                ROUND(AVG(a.avg_heart_rate), 1) AS priemerny_tep
            FROM users u
            JOIN activities a ON u.id = a.user_id
            GROUP BY u.username
            ORDER BY celkove_kalorie DESC;
        """).fetchall()

        q2_data = [
            {
                "username": r[0],
                "pocet_aktivit": r[1],
                "celkove_kalorie": r[2],
                "priemerny_tep": r[3],
            }
            for r in q2_rows
        ]

        q3_rows = conn.execute("""
            SELECT 
                COALESCE(g.name, 'Individuálny tréning') AS skupina,
                COUNT(a.id) AS pocet_treningov,
                ROUND(SUM(a.distance_km), 2) AS spolu_km,
                SUM(a.calories) AS spolu_kcal
            FROM activities a
            LEFT JOIN training_groups g ON a.group_id = g.id
            GROUP BY skupina
            ORDER BY spolu_km DESC;
        """).fetchall()

        q3_data = [
            {
                "skupina": r[0],
                "pocet_treningov": r[1],
                "spolu_km": r[2],
                "spolu_kcal": r[3],
            }
            for r in q3_rows
        ]

        return {
            "q1_by_sport": q1_data,
            "q2_by_user": q2_data,
            "q3_by_group": q3_data,
        }
    finally:
        conn.close()