# -*- coding: utf-8 -*-
"""
app.py — App Streamlit · CVRP Florida Bebidas · Provincia de Guanacaste
Trabajo grupal II-1122 · Bloque 03 · Flujos de Redes

Ejecutar localmente:  streamlit run app.py
"""

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

import modelo as m

st.set_page_config(
    page_title="CVRP Guanacaste · Florida Bebidas",
    page_icon="🚚",
    layout="wide",
)

# ---------------------------------------------------------------- Sidebar
st.sidebar.title("⚙️ Parámetros")
capacidad = st.sidebar.number_input("Capacidad del camión (pallets)", 1, 48, 24)
velocidad = st.sidebar.slider("Velocidad promedio (km/h)", 30, 90, 60)
servicio = st.sidebar.slider("Tiempo de servicio por parada (min)", 0, 60, 15)
jornada = st.sidebar.slider("Jornada laboral (h)", 4.0, 12.0, 8.0, 0.5)
recarga = st.sidebar.slider("Recarga en el CD entre viajes (min)", 0, 60, 20)
st.sidebar.caption(
    "Demanda semanal derivada de la población (censo INEC 2022): "
    "0.45 L/persona/sem · 600 L/pallet · split 50/25/25 "
    "(Imperial / Pilsen / Tropical). Distancias por carretera del Excel base."
)

# ---------------------------------------------------------------- Solución
viajes = m.construir_viajes(velocidad_kmh=velocidad, servicio_min=servicio,
                            capacidad=capacidad)
camiones = m.asignar_camiones(viajes, jornada_h=jornada, recarga_min=recarga)
r = m.resumen(viajes, camiones, capacidad=capacidad)

# ---------------------------------------------------------------- Encabezado
st.title("🚚 Distribución Florida Bebidas — Guanacaste")
st.markdown(
    "**CVRP con entrega dividida** · Cervecería Costa Rica → CD Guanacaste "
    "(Liberia) → 11 cantones · Heurística de ahorros **Clarke-Wright** + "
    "asignación de viajes a camiones (jornada de "
    f"{jornada:g} h, recarga {recarga} min)."
)

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Demanda semanal", f"{r['demanda_total']} pallets")
c2.metric("Flota mínima ⌈D/Q⌉", f"{r['flota_minima']} viajes")
c3.metric("Viajes diseñados", r["viajes"],
          delta=f"{r['utilizacion']:.0f}% utilización", delta_color="off")
c4.metric("Distancia total", f"{r['km_total']:,.0f} km")
c5.metric("Camiones físicos", r["camiones"])

tab_datos, tab_viajes, tab_camiones, tab_mapa = st.tabs(
    ["① Datos", "② Viajes (CVRP)", "③ Camiones", "④ Mapa de rutas"]
)

# ---------------------------------------------------------------- ① Datos
with tab_datos:
    st.subheader("Demanda por cantón (pallets/semana)")
    df_dem = pd.DataFrame(
        [
            {
                "Nodo": i,
                "Cantón": m.NOMBRES[i],
                "Imperial": m.DEMANDA_PRODUCTOS[i][0],
                "Pilsen": m.DEMANDA_PRODUCTOS[i][1],
                "Tropical": m.DEMANDA_PRODUCTOS[i][2],
                "Demanda dᵢ": m.DEMANDA[i],
            }
            for i in sorted(m.DEMANDA)
        ]
    )
    total = df_dem[["Imperial", "Pilsen", "Tropical", "Demanda dᵢ"]].sum()
    st.dataframe(df_dem, hide_index=True, width="stretch")
    st.caption(
        f"TOTAL: Imperial {total['Imperial']} · Pilsen {total['Pilsen']} · "
        f"Tropical {total['Tropical']} · **{total['Demanda dᵢ']} pallets/sem** "
        f"→ flota mínima ⌈{total['Demanda dᵢ']}/{capacidad}⌉ = "
        f"{r['flota_minima']} viajes."
    )

    st.subheader("Matriz de distancias por carretera (km)")
    nombres_cortos = [m.NOMBRES[i] for i in range(len(m.NOMBRES))]
    df_dist = pd.DataFrame(m.DIST, index=nombres_cortos, columns=nombres_cortos)
    st.dataframe(df_dist, width="stretch")
    st.caption("Nodo 0 = CD Guanacaste (depósito, colocalizado con Liberia, "
               "por eso d(CD, Liberia) = 0).")

# ---------------------------------------------------------------- ② Viajes
with tab_viajes:
    st.subheader("Nivel 1 · Diseño de viajes (CVRP)")
    st.markdown(
        "- Cantones con demanda > capacidad se sirven con **viajes de camión "
        "lleno** (entrega dividida) y su remanente entra al ruteo.\n"
        "- El remanente se rutea con la heurística de ahorros "
        "**Clarke-Wright**: s(i,j) = d(0,i) + d(0,j) − d(i,j)."
    )
    df_v = pd.DataFrame(
        [
            {
                "Viaje": v["id"],
                "Tipo": v["tipo"],
                "Ruta": f"CD → {v['nombres']} → CD",
                "Carga (pallets)": v["carga"],
                "Distancia (km)": v["km"],
                "Duración (h)": round(v["horas"], 2),
            }
            for v in viajes
        ]
    )
    st.dataframe(df_v, hide_index=True, width="stretch")
    st.caption(
        f"Resultado: **{r['viajes']} viajes**, {r['km_total']:,.0f} km y "
        f"{r['horas_total']:.1f} h totales · utilización media de la "
        f"capacidad {r['utilizacion']:.0f}%."
    )

# ---------------------------------------------------------------- ③ Camiones
with tab_camiones:
    st.subheader("Nivel 2 · Asignación de viajes a camiones físicos")
    st.markdown(
        "Un camión encadena varios viajes en su jornada: entrega, regresa al "
        f"CD, recarga ({recarga} min) y sale de nuevo. Asignación por "
        "**First-Fit Decreasing** respetando la jornada de "
        f"{jornada:g} h. *Camiones físicos ≪ número de viajes.*"
    )
    df_c = pd.DataFrame(
        [
            {
                "Camión": c["id"],
                "Viajes asignados": " + ".join(f"#{v['id']}" for v in c["viajes"]),
                "N° viajes": len(c["viajes"]),
                "Jornada usada (h)": round(c["horas"], 2),
                "Distancia (km)": c["km"],
                "Pallets entregados": c["pallets"],
            }
            for c in camiones
        ]
    )
    st.dataframe(df_c, hide_index=True, width="stretch")
    st.success(
        f"**{r['viajes']} viajes → {r['camiones']} camiones físicos** "
        f"(reducción del {(1 - r['camiones'] / r['viajes']) * 100:.0f}%), "
        "porque los camiones vuelven al CD y recargan."
    )

# ---------------------------------------------------------------- ④ Mapa
with tab_mapa:
    st.subheader("Mapa de rutas — Guanacaste")
    colores = ["red", "blue", "green", "purple", "orange", "darkred",
               "cadetblue", "darkgreen", "darkblue", "darkpurple", "pink",
               "lightblue", "lightgreen", "gray", "black", "beige"]

    centro = m.COORDS[0]
    mapa = folium.Map(location=[10.45, -85.35], zoom_start=9, tiles="OpenStreetMap")

    folium.Marker(
        centro,
        tooltip="CD Guanacaste (Liberia) — depósito",
        icon=folium.Icon(color="black", icon="industry", prefix="fa"),
    ).add_to(mapa)

    for i in sorted(m.DEMANDA):
        folium.CircleMarker(
            m.COORDS[i], radius=5 + m.DEMANDA[i] / 8,
            color="#1f6feb", fill=True, fill_opacity=0.7,
            tooltip=f"{m.NOMBRES[i]} · {m.DEMANDA[i]} pallets/sem",
        ).add_to(mapa)

    solo_rutas = st.checkbox(
        "Mostrar solo rutas multi-parada (ocultar viajes de camión lleno)",
        value=False,
    )
    for v in viajes:
        if solo_rutas and v["tipo"] == "Camión lleno":
            continue
        puntos = [centro] + [m.COORDS[i] for i in v["ruta"]] + [centro]
        folium.PolyLine(
            puntos, weight=3, opacity=0.8,
            color=colores[(v["id"] - 1) % len(colores)],
            tooltip=(f"Viaje #{v['id']} · {v['carga']} pallets · "
                     f"{v['km']} km · {v['horas']:.1f} h"),
        ).add_to(mapa)

    st_folium(mapa, width=None, height=550, returned_objects=[])
    st.caption(
        "Líneas rectas entre cabeceras de cantón (visualización); las "
        "distancias del modelo son por carretera, tomadas del Excel base. "
        "El tamaño del círculo es proporcional a la demanda."
    )

st.divider()
st.caption(
    "II-1122 · Modelos de Optimización Industrial · Bloque 03 — Trabajo "
    "grupal · Provincia de Guanacaste · UCR Sede Alajuela · I-2026"
)
