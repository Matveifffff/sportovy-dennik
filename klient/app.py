import streamlit as st
import requests
import pandas as pd
from datetime import date

API_URL = "http://127.0.0.1:8000"

st.set_page_config(page_title="Športový denník", page_icon="🏃", layout="wide")


def get_headers():
    token = st.session_state.get("token")
    if token:
        return {"Authorization": f"Bearer {token}"}
    return {}


if "token" not in st.session_state:
    st.title("🏃 Športový denník")
    st.markdown("Prihláste sa alebo si vytvorte nový účet.")

    tab_login, tab_reg = st.tabs(["Prihlásenie", "Registrácia"])

    with tab_login:
        with st.form("login_form"):
            username = st.text_input("Používateľské meno", value="admin")
            password = st.text_input("Heslo", type="password", value="admin123")
            submitted = st.form_submit_button("Prihlásiť sa")

            if submitted:
                try:
                    res = requests.post(f"{API_URL}/auth/login", json={"username": username, "password": password})
                    if res.status_code == 200:
                        data = res.json()
                        st.session_state["token"] = data["access_token"]
                        st.session_state["username"] = data["username"]
                        st.session_state["role"] = data["role"]
                        st.session_state["user_id"] = data["user_id"]
                        st.rerun()
                    else:
                        st.error(res.json().get("detail", "Chyba prihlásenia"))
                except requests.exceptions.ConnectionError:
                    st.error("Server API nie je spustený! Spustite najprv FastAPI backend.")

    with tab_reg:
        with st.form("register_form"):
            new_user = st.text_input("Nové používateľské meno")
            new_pass = st.text_input("Heslo (min. 4 znaky)", type="password")
            new_role = st.selectbox("Rola", ["member", "admin"])
            reg_btn = st.form_submit_button("Zaregistrovať sa")

            if reg_btn:
                res = requests.post(
                    f"{API_URL}/auth/register",
                    json={"username": new_user, "password": new_pass, "role": new_role}
                )
                if res.status_code == 201:
                    st.success("Registrácia úspešná! Teraz sa môžete prihlásiť.")
                else:
                    st.error(res.json().get("detail", "Chyba registrácie"))

    st.info("💡 **Testovacie účty:** `admin` / `admin123` (rola admin) | `peter` / `peter123` (rola member)")
    st.stop()


with st.sidebar:
    st.header(f"👤 {st.session_state['username']}")
    st.caption(f"Rola: **{st.session_state['role'].upper()}**")
    if st.button("Odhlásiť sa", use_container_width=True):
        requests.post(f"{API_URL}/auth/logout", headers=get_headers())
        for key in ["token", "username", "role", "user_id"]:
            st.session_state.pop(key, None)
        st.rerun()

st.title("📊 Športový denník – Prehľad výkonu")

groups_res = requests.get(f"{API_URL}/groups", headers=get_headers())
groups_list = groups_res.json() if groups_res.status_code == 200 else []
group_map = {g["name"]: g["id"] for g in groups_list}

st.subheader("📋 Zoznam športových aktivít")

col_f1, col_f2 = st.columns([1, 3])
with col_f1:
    sport_filter = st.selectbox("Filtrovať podľa športu:", ["Všetky", "Beh", "Cyklistika", "Plávanie"])

params = {} if sport_filter == "Všetky" else {"sport_type": sport_filter}
act_res = requests.get(f"{API_URL}/activities", headers=get_headers(), params=params)

if act_res.status_code == 200:
    activities = act_res.json()
    df = pd.DataFrame(activities)
    if not df.empty:
        display_cols = [
            "id", "activity_date", "username", "sport_type", "distance_km",
            "duration_min", "avg_speed_kmh", "calories", "avg_heart_rate", "group_name", "notes"
        ]
        st.dataframe(df[display_cols], use_container_width=True, hide_index=True)
    else:
        st.warning("Žiadne aktivity pre zvolený filter.")
else:
    st.error("Nepodarilo sa načítať aktivity.")
    df = pd.DataFrame()

if not df.empty:
    st.subheader("📈 Vizualizácia výkonu")
    g_col1, g_col2 = st.columns(2)

    with g_col1:
        st.markdown("**Vývoj prejdenej vzdialenosti (km) v čase**")
        df_time = df.sort_values("activity_date").groupby("activity_date")["distance_km"].sum()
        st.line_chart(df_time)

    with g_col2:
        st.markdown("**Spálené kalórie podľa športu**")
        df_sport = df.groupby("sport_type")["calories"].sum()
        st.bar_chart(df_sport)

st.divider()
st.subheader("🧠 Analytické prehľady (SQL dotazy z DuckDB)")
ana_res = requests.get(f"{API_URL}/analytics", headers=get_headers())
if ana_res.status_code == 200:
    ana = ana_res.json()
    c1, c2, c3 = st.columns(3)

    with c1:
        st.markdown("**1. Výkon podľa typu športu**")
        st.dataframe(pd.DataFrame(ana["q1_by_sport"]), use_container_width=True, hide_index=True)

    with c2:
        st.markdown("**2. Rebríček športovcov (kalórie a tep)**")
        st.dataframe(pd.DataFrame(ana["q2_by_user"]), use_container_width=True, hide_index=True)

    with c3:
        st.markdown("**3. Štatistika tréningových skupín**")
        st.dataframe(pd.DataFrame(ana["q3_by_group"]), use_container_width=True, hide_index=True)

if st.session_state["role"] == "admin":
    st.divider()
    st.subheader("🛠️ Správa záznamov (iba Admin)")

    tab_add, tab_edit, tab_del, tab_imp = st.tabs([
        "➕ Pridať aktivitu", "✏️ Upraviť aktivitu", "🗑️ Zmazať aktivitu", "📥 Import CSV"
    ])

    with tab_add:
        with st.form("add_activity_form"):
            c1, c2, c3 = st.columns(3)
            sport = c1.text_input("Typ športu", value="Beh")
            act_date = c2.date_input("Dátum", value=date.today())
            dist = c3.number_input("Vzdialenosť (km)", min_value=0.0, value=5.0, step=0.5)

            c4, c5, c6 = st.columns(3)
            dur = c4.number_input("Trvanie (min)", min_value=1.0, value=30.0, step=1.0)
            cal = c5.number_input("Kalórie (kcal)", min_value=0, value=300, step=10)
            hr = c6.number_input("Priemerný tep (bpm)", min_value=40, max_value=230, value=145)

            grp_choice = st.selectbox("Tréningová skupina", ["Žiadna"] + list(group_map.keys()))
            notes = st.text_input("Poznámka")

            if st.form_submit_button("Uložiť aktivitu"):
                payload = {
                    "sport_type": sport,
                    "activity_date": str(act_date),
                    "distance_km": dist,
                    "duration_min": dur,
                    "calories": cal,
                    "avg_heart_rate": hr,
                    "group_id": group_map.get(grp_choice),
                    "notes": notes
                }
                r = requests.post(f"{API_URL}/activities", json=payload, headers=get_headers())
                if r.status_code == 201:
                    st.success("Aktivita bola pridaná!")
                    st.rerun()
                else:
                    st.error(r.json())

    with tab_edit:
        if not df.empty:
            edit_id = st.selectbox("Vyberte ID aktivity na úpravu:", df["id"].tolist())
            selected_row = df[df["id"] == edit_id].iloc[0]
            with st.form("edit_activity_form"):
                e_sport = st.text_input("Typ športu", value=selected_row["sport_type"])
                e_date = st.date_input("Dátum", value=pd.to_datetime(selected_row["activity_date"]).date())
                e_dist = st.number_input("Vzdialenosť (km)", min_value=0.0, value=float(selected_row["distance_km"]))
                e_dur = st.number_input("Trvanie (min)", min_value=1.0, value=float(selected_row["duration_min"]))
                e_cal = st.number_input("Kalórie", min_value=0, value=int(selected_row["calories"]))
                e_hr = st.number_input("Priemerný tep", min_value=40, max_value=230, value=int(selected_row["avg_heart_rate"] or 140))
                e_notes = st.text_input("Poznámka", value=selected_row["notes"] or "")

                if st.form_submit_button("Aktualizovať"):
                    payload = {
                        "sport_type": e_sport,
                        "activity_date": str(e_date),
                        "distance_km": e_dist,
                        "duration_min": e_dur,
                        "calories": e_cal,
                        "avg_heart_rate": e_hr,
                        "group_id": int(selected_row["group_id"]) if pd.notna(selected_row["group_id"]) else None,
                        "notes": e_notes
                    }
                    r = requests.put(f"{API_URL}/activities/{edit_id}", json=payload, headers=get_headers())
                    if r.status_code == 200:
                        st.success("Aktivita aktualizovaná!")
                        st.rerun()
                    else:
                        st.error(r.json())

    with tab_del:
        if not df.empty:
            del_id = st.selectbox("Vyberte ID aktivity na zmazanie:", df["id"].tolist(), key="del_select")
            if st.button("Zmazať vybranú aktivitu", type="primary"):
                r = requests.delete(f"{API_URL}/activities/{del_id}", headers=get_headers())
                if r.status_code == 200:
                    st.success("Aktivita zmazaná!")
                    st.rerun()
                else:
                    st.error(r.json())

    with tab_imp:
        st.markdown("Nahrajte CSV súbor s aktivitami (stĺpce: `sport_type,activity_date,duration_min,distance_km,calories,avg_heart_rate,group_id,user_id,notes`).")
        uploaded_file = st.file_uploader("Vyberte CSV súbor", type=["csv"])
        if uploaded_file is not None and st.button("Importovať dáta"):
            files = {"file": (uploaded_file.name, uploaded_file.getvalue(), "text/csv")}
            r = requests.post(f"{API_URL}/activities/import", files=files, headers=get_headers())
            if r.status_code == 200:
                res_data = r.json()
                st.success(f"Úspešne importovaných záznamov: {res_data['imported_count']}")
                if res_data["failed_count"] > 0:
                    st.warning(f"Počet chybných záznamov (neuložené): {res_data['failed_count']}")
                    st.json(res_data["errors"])
            else:
                st.error(r.json())