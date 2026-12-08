"""TuniChain Sovereign operations dashboard: REST-backed with a safe demo mode."""

import base64
import os
import unicodedata
from datetime import datetime, timedelta, timezone

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st
from streamlit_autorefresh import st_autorefresh
from web3 import Web3

API_DEFAULT = os.getenv("TUNISOVEREIGN_API_URL", "http://localhost:8000").rstrip("/")
N8N_DEFAULT = os.getenv("N8N_ALERT_WEBHOOK_URL", "http://localhost:5678/webhook/tunisovereign-boundary-alert")
GOVERNORATES = {
    "Kasserine": (35.1676, 8.8365), "Sidi Bouzid": (35.0382, 9.4858),
    "Gafsa": (34.4250, 8.7842), "Kairouan": (35.6781, 10.0963),
    "Tozeur": (33.9197, 8.1335), "Sfax": (34.7406, 10.7603),
    "Béja": (36.7256, 9.1817), "Tunis": (36.8065, 10.1815),
    "Gabès": (33.8815, 10.0982), "Médenine": (33.3549, 10.5055),
    "Jendouba": (36.5011, 8.7802), "Siliana": (36.0849, 9.3708),
    "Sousse": (35.8256, 10.6084), "Monastir": (35.7643, 10.8113),
    "Mahdia": (35.5047, 11.0622), "Nabeul": (36.4513, 10.7357),
    "Zaghouan": (36.4029, 10.1429), "Manouba": (36.8080, 10.0972),
    "Ben Arous": (36.7531, 10.2189), "Ariana": (36.8665, 10.1647),
    "Bizerte": (37.2744, 9.8739), "Le Kef": (36.1742, 8.7049),
    "Kebili": (33.7044, 8.9690), "Tataouine": (32.9297, 10.4518),
}

st.set_page_config(page_title="TuniChain Sovereign | Command Center", page_icon="🇹🇳", layout="wide")
st.title("🇹🇳 TuniChain Sovereign · Command Center")
st.caption("Live telemetry · Darja agent trace · boundary alerts · on-chain commitment verifier")

with st.sidebar:
    st.header("Connection")
    api_url = st.text_input("Django API", API_DEFAULT).rstrip("/")
    username = st.text_input("Username", key="api_username")
    password = st.text_input("Password", type="password", key="api_password")
    if st.button("Sign in to API", use_container_width=True):
        try:
            response = requests.post(f"{api_url}/api/auth/login/", json={"username": username, "password": password}, timeout=12)
            response.raise_for_status()
            st.session_state.api_token = response.json()["access"]
            st.success("API session ready")
        except requests.RequestException as exc:
            st.error(f"Sign-in failed: {exc}")
    token = st.text_input("Or paste JWT access token", type="password", value=st.session_state.get("api_token", ""))
    if token:
        st.session_state.api_token = token
    demo_mode = st.toggle("Demo data mode", value=not bool(st.session_state.get("api_token")))
    auto_refresh = st.toggle("Actualisation automatique (15 s)", value=not demo_mode)
    if auto_refresh and not demo_mode:
        st_autorefresh(interval=15_000, key="live_dashboard_refresh")
    st.caption("Live mode uses the authenticated Django REST API. Demo mode is local synthetic data.")


def api_get(path, params=None):
    headers = {"Authorization": f"Bearer {st.session_state.get('api_token', '')}"}
    response = requests.get(f"{api_url}/api/v1/{path}/", headers=headers, params=params, timeout=12)
    response.raise_for_status()
    data = response.json()
    return data.get("results", data) if isinstance(data, dict) else data


def demo_data():
    now = datetime.now(timezone.utc)
    rows = []
    for n, gov in enumerate(["Kasserine", "Sidi Bouzid", "Gafsa", "Kairouan", "Sfax"]):
        for i in range(24):
            ts = now - timedelta(minutes=15 * (23 - i))
            rows.extend([
                {"timestamp": ts.isoformat(), "metric_type": "MOISTURE", "value": 27 + n * 4 + i * .22, "node": n + 1, "node_code": f"{gov[:3].upper()}-NODE-{n+1}", "governorate": gov},
                {"timestamp": ts.isoformat(), "metric_type": "TEMP", "value": 24 + n + (i % 7) * .7, "node": n + 1, "node_code": f"{gov[:3].upper()}-NODE-{n+1}", "governorate": gov},
                {"timestamp": ts.isoformat(), "metric_type": "FLOW", "value": 85 + n * 8 + (i % 5) * 4, "node": n + 1, "node_code": f"{gov[:3].upper()}-NODE-{n+1}", "governorate": gov},
            ])
    return rows


def normalize_rows(data):
    rows = []
    for item in data:
        node = item.get("node")
        node_code = item.get("node_code") or (node.get("node_code") if isinstance(node, dict) else str(node or "unknown"))
        rows.append({**item, "node_code": node_code, "timestamp": pd.to_datetime(item.get("timestamp"), utc=True, errors="coerce")})
    return rows


@st.cache_data(ttl=15, show_spinner=False)
def fetch_live(api, access_token):
    headers = {"Authorization": f"Bearer {access_token}"}
    output = {}
    for key in ("telemetry", "anomalies", "zk-receipts"):
        response = requests.get(f"{api}/api/v1/{key}/", headers=headers, params={"ordering": "-timestamp" if key == "telemetry" else "-detected_at", "page_size": 500}, timeout=12)
        response.raise_for_status()
        result = response.json()
        output[key] = result.get("results", result) if isinstance(result, dict) else result
    return output


if demo_mode:
    telemetry = normalize_rows(demo_data())
    anomalies, receipts = [], []
    st.info("Demo mode: synthetic readings shown; sign in to view live data and run settlement.")
else:
    try:
        live = fetch_live(api_url, st.session_state.get("api_token", ""))
        telemetry = normalize_rows(live["telemetry"])
        anomalies, receipts = live["anomalies"], live["zk-receipts"]
    except requests.RequestException as exc:
        telemetry, anomalies, receipts = [], [], []
        st.error(f"Could not load live API data: {exc}")

telemetry_df = pd.DataFrame(telemetry)
if not telemetry_df.empty:
    telemetry_df = telemetry_df.dropna(subset=["timestamp"])
    telemetry_df["metric_type"] = telemetry_df["metric_type"].fillna("UNKNOWN")
    telemetry_df["value"] = pd.to_numeric(telemetry_df["value"], errors="coerce")
    telemetry_df = telemetry_df.dropna(subset=["value"])

critical_count = sum(1 for a in anomalies if a.get("severity") in ("HIGH", "CRITICAL"))
c1, c2, c3, c4 = st.columns(4)
c1.metric("Telemetry readings", f"{len(telemetry_df):,}")
c2.metric("Nodes represented", telemetry_df.node_code.nunique() if not telemetry_df.empty else 0)
c3.metric("High / critical alerts", critical_count)
c4.metric("Verified receipts", sum(bool(r.get("is_verified_on_chain")) for r in receipts))

map_tab, telemetry_tab, agent_tab, chain_tab = st.tabs(["Governorate map", "Telemetry & anomalies", "Darja agent console", "Blockchain verifier"])

with map_tab:
    st.subheader("Tunisian governorate operations")
    gov_counts = {}
    if not telemetry_df.empty:
        for i, node_code in enumerate(telemetry_df.node_code.unique()):
            observed = telemetry_df.loc[telemetry_df.node_code == node_code, "governorate"] if "governorate" in telemetry_df else pd.Series(dtype=str)
            gov = str(observed.iloc[0]) if not observed.empty and str(observed.iloc[0]) in GOVERNORATES else next((name for name in GOVERNORATES if name.lower().replace(" ", "")[:3] in str(node_code).lower()), "Kasserine")
            gov_counts[gov] = gov_counts.get(gov, 0) + int((telemetry_df.node_code == node_code).sum())
    try:
        @st.cache_data(ttl=86400, show_spinner=False)
        def fetch_governorate_boundaries():
            url = "https://cdn.jsdelivr.net/gh/Alaa-Taieb/map-tunisia@main/dist/geojson/tunisia-governorates-medium.geojson"
            response = requests.get(url, timeout=12)
            response.raise_for_status()
            return response.json()

        boundary_geojson = fetch_governorate_boundaries()

        def key_text(value):
            return "".join(ch for ch in unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().lower() if ch.isalnum())

        known = {key_text(name): name for name in GOVERNORATES}
        known.update({"kef": "Le Kef", "elkef": "Le Kef"})
        for feature in boundary_geojson.get("features", []):
            props = feature.get("properties", {})
            candidates = [value for key, value in props.items() if any(part in key.lower() for part in ("name", "nom", "label"))]
            normalized = [key_text(value).replace("gouvernorat", "").replace("governorate", "").replace("wilaya", "") for value in candidates]
            matched = next((known[key] for key in normalized if key in known), None)
            if matched is None:
                matched = next((name for key in normalized for canonical, name in known.items() if len(canonical) >= 4 and key.endswith(canonical)), None)
            if matched:
                feature["id"] = matched
        map_df = pd.DataFrame([{"governorate": gov, "readings": gov_counts.get(gov, 0)} for gov in GOVERNORATES])
        if hasattr(px, "choropleth_map"):
            fig = px.choropleth_map(map_df, geojson=boundary_geojson, locations="governorate", featureidkey="id", color="readings", hover_name="governorate", hover_data={"readings": True}, color_continuous_scale="YlGnBu", map_style="open-street-map", zoom=4.8, center={"lat": 34.2, "lon": 9.6}, height=590, title="Governorate telemetry coverage")
        else:
            fig = px.choropleth_mapbox(map_df, geojson=boundary_geojson, locations="governorate", featureidkey="id", color="readings", hover_name="governorate", hover_data={"readings": True}, color_continuous_scale="YlGnBu", mapbox_style="open-street-map", zoom=4.8, center={"lat": 34.2, "lon": 9.6}, height=590, title="Governorate telemetry coverage")
    except (requests.RequestException, ValueError, KeyError) as exc:
        st.warning(f"Governorate boundary file unavailable. Showing reference points instead. ({exc})")
        map_data = [{"governorate": gov, "node": "—", "lat": point[0], "lon": point[1], "readings": gov_counts.get(gov, 0)} for gov, point in GOVERNORATES.items()]
        map_df = pd.DataFrame(map_data)
        if hasattr(px, "scatter_map"):
            fig = px.scatter_map(map_df, lat="lat", lon="lon", color="governorate", size="readings", hover_name="governorate", hover_data={"readings": True, "lat": False, "lon": False}, zoom=4.8, center={"lat": 34.2, "lon": 9.6}, map_style="open-street-map", height=590, title="Governorate reference points")
        else:
            fig = px.scatter_mapbox(map_df, lat="lat", lon="lon", color="governorate", size="readings", hover_name="governorate", hover_data={"readings": True, "lat": False, "lon": False}, zoom=4.8, center={"lat": 34.2, "lon": 9.6}, mapbox_style="open-street-map", height=590, title="Governorate reference points")
    fig.update_layout(margin={"l": 0, "r": 0, "t": 45, "b": 0}, legend_title_text="Governorate")
    st.plotly_chart(fig, use_container_width=True)
    st.caption("Governorate polygons show reading coverage, not water availability. Base boundaries: [Map Tunisia](https://github.com/Alaa-Taieb/map-tunisia), © OpenStreetMap contributors (ODbL). Private node coordinates are not collected or displayed.")

with telemetry_tab:
    st.subheader("Telemetry time series")
    if telemetry_df.empty:
        st.info("No readings available yet. Ingest telemetry or switch to demo mode.")
    else:
        metrics = sorted(telemetry_df.metric_type.unique())
        chosen = st.multiselect("Metrics", metrics, default=metrics)
        nodes = sorted(telemetry_df.node_code.unique())
        chosen_nodes = st.multiselect("Nodes", nodes, default=nodes[:8])
        view = telemetry_df[telemetry_df.metric_type.isin(chosen) & telemetry_df.node_code.isin(chosen_nodes)]
        chart = px.line(view, x="timestamp", y="value", color="node_code", facet_row="metric_type", markers=True, height=max(400, 190 * len(chosen)), title="Recent sensor readings")
        chart.update_yaxes(matches=None)
        st.plotly_chart(chart, use_container_width=True)
    st.subheader("Anomaly events")
    if anomalies:
        st.dataframe(pd.DataFrame(anomalies), use_container_width=True, hide_index=True)
    else:
        st.caption("No persisted anomaly events returned by the API.")

with agent_tab:
    st.subheader("Interactive Darja voice / text agent")
    st.caption("The API runs the LangGraph loop, records skills/MCP calls, and returns a settlement receipt when available.")
    with st.form("agent_console"):
        left, right = st.columns(2)
        node_code = left.text_input("Registered resource node", "KAS-SBEITLA-PLOT-04")
        darja_text = right.text_input("Darja / French request", "Ya khouya fi Kasserine el sonda habtet 28% wel skhana 37 darja, lazmenna maa urgent!")
        audio = st.file_uploader("Or upload a voice note (WAV/MP3/M4A, up to 25 MB)", type=["wav", "mp3", "m4a", "webm"])
        a, b, c = st.columns(3)
        moisture = a.slider("Moisture / stock (%)", 0.0, 100.0, 28.4)
        temp_c = b.slider("Temperature (°C)", -10.0, 60.0, 37.2)
        flow = c.slider("Flow / dispense rate", 0.0, 500.0, 182.0)
        run_agent = st.form_submit_button("Run agent loop", type="primary", disabled=demo_mode)
    if run_agent:
        payload = {"node_code": node_code, "darja_input": darja_text, "moisture_pct": moisture, "temp_c": temp_c, "flow_l_min": flow, "thread_id": f"dashboard-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"}
        if audio:
            payload["audio_base64"] = base64.b64encode(audio.getvalue()).decode("ascii")
            payload["audio_filename"] = audio.name
        try:
            with st.spinner("Demande envoyée à l’API… l’agent peut prendre jusqu’à 3 minutes."):
                response = requests.post(f"{api_url}/api/v1/darja-intent/", json=payload, headers={"Authorization": f"Bearer {st.session_state.get('api_token', '')}"}, timeout=180)
            response.raise_for_status()
            result = response.json()
            st.session_state.last_agent_result = result
            st.success(result.get("final_explanation", "Agent loop completed."))
            receipt = result.get("zk_receipt") or {}
            severity = (result.get("anomaly_report") or {}).get("severity")
            if severity in ("HIGH", "CRITICAL"):
                try:
                    alert = requests.post(N8N_DEFAULT, json={"severity": severity, "node_code": node_code, "governorate": (result.get("parsed_intent") or {}).get("governorate"), "anomaly": result.get("anomaly_report"), "final_explanation": result.get("final_explanation"), "receipt": receipt}, timeout=12)
                    alert.raise_for_status()
                    st.info("Boundary alert forwarded to n8n.")
                except requests.RequestException as alert_error:
                    st.warning(f"Agent succeeded, but n8n alert could not be delivered: {alert_error}")
            else:
                st.info(f"Agent terminé (sévérité {severity or 'non renseignée'}). Aucune alerte n8n n’est envoyée sauf pour HIGH ou CRITICAL.")
        except requests.RequestException as exc:
            st.error(f"Agent request failed: {exc}")
    result = st.session_state.get("last_agent_result")
    if result:
        st.markdown("#### Loop trace inspector")
        trace = result.get("skills_trace", [])
        if trace:
            st.plotly_chart(go.Figure(go.Funnel(y=list(range(len(trace))), x=[1] * len(trace), text=trace, textposition="inside", hoverinfo="text")).update_layout(yaxis={"visible": False}, xaxis={"visible": False}, height=max(160, 45 * len(trace)), margin={"l": 8, "r": 8, "t": 8, "b": 8}), use_container_width=True)
            st.code(" → ".join(trace))
        for label, key in [("Parsed intent", "parsed_intent"), ("Anomaly report", "anomaly_report"), ("MCP allocation", "mcp_allocation"), ("ZK receipt", "zk_receipt")]:
            with st.expander(label):
                st.json(result.get(key, {}))

with chain_tab:
    st.subheader("Transaction and salted commitment verifier")
    st.warning("This project anchors a salted SHA-256 commitment and quota witness; it does not implement a cryptographic zero-knowledge proof.")
    rpc_url = st.text_input("EVM JSON-RPC", os.getenv("WEB3_RPC_URL", "http://localhost:8545"))
    receipt_rows = list(receipts)
    recent = st.session_state.get("last_agent_result", {}).get("zk_receipt")
    if recent and recent.get("tx_hash"):
        receipt_rows.insert(0, {**recent, "is_verified_on_chain": recent.get("is_verified_on_chain", False)})
    if not receipt_rows:
        st.info("No transaction receipts returned. Run the agent loop or load persisted receipts.")
    for index, item in enumerate(receipt_rows[:20]):
        with st.container(border=True):
            tx = item.get("tx_hash", "")
            st.write(f"**{item.get('network_name', item.get('network', 'EVM'))}** · block {item.get('block_number', '—')}")
            st.code(tx or "Transaction hash unavailable")
            st.caption(f"Commitment: {item.get('zk_commitment_hash', '—')}")
            if st.button("Verify against RPC", key=f"verify_{index}", disabled=not bool(tx)):
                try:
                    w3 = Web3(Web3.HTTPProvider(rpc_url, request_kwargs={"timeout": 8}))
                    chain_receipt = w3.eth.get_transaction_receipt(tx)
                    transaction = w3.eth.get_transaction(tx)
                    ok = chain_receipt is not None and int(chain_receipt.status) == 1 and transaction is not None
                    st.success(f"Found on chain {w3.eth.chain_id}; status={chain_receipt.status}; block={chain_receipt.blockNumber}." if ok else "Transaction failed or is missing.")
                except Exception as exc:
                    st.error(f"RPC verification failed: {exc}")

st.caption(f"Data refreshed at {datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S %Z')} · API: {api_url}")
