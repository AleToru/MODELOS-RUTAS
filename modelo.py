# -*- coding: utf-8 -*-
"""
modelo.py — CVRP Florida Bebidas · Provincia de Guanacaste
===========================================================
Trabajo grupal II-1122 · Bloque 03 · Flujos de Redes (Clase 12-13)

Contiene:
  1. Datos de la provincia (hoja "6. Guanacaste" del Excel base):
     demanda por cantón (Imperial/Pilsen/Tropical) y matriz de
     distancias por carretera. Nodo 0 = CD Guanacaste (Liberia).
  2. NIVEL 1 — Diseño de viajes (CVRP):
     - Entrega dividida: cantones con demanda > 24 pallets se
       atienden con viajes de camión lleno + un remanente.
     - Heurística de ahorros Clarke-Wright para el remanente
       (la indicada en la lámina 2 del PPTX para la app).
  3. NIVEL 2 — Asignación de viajes a camiones físicos:
     jornada de 8 h, recarga de 20 min entre viajes
     (bin packing First-Fit Decreasing, lámina 4 del PPTX).
"""

import math

# ---------------------------------------------------------------------------
# 1. DATOS — hoja "6. Guanacaste" del Excel base
# ---------------------------------------------------------------------------

PROVINCIA = "Guanacaste"
CAPACIDAD = 24  # pallets por camión

# Nodo 0 = CD Guanacaste (depósito, colocalizado con Liberia)
NOMBRES = [
    "CD Guanacaste",  # 0
    "Liberia",        # 1
    "Nicoya",         # 2
    "Santa Cruz",     # 3
    "Bagaces",        # 4
    "Carrillo",       # 5
    "Cañas",          # 6
    "Abangares",      # 7
    "Tilarán",        # 8
    "Nandayure",      # 9
    "La Cruz",        # 10
    "Hojancha",       # 11
]

# Demanda semanal en pallets, split 50/25/25 (Imperial, Pilsen, Tropical)
DEMANDA_PRODUCTOS = {
    1:  (30, 15, 15),
    2:  (25, 12, 12),
    3:  (27, 14, 14),
    4:  (9, 4, 4),
    5:  (18, 9, 9),
    6:  (12, 6, 6),
    7:  (8, 4, 4),
    8:  (8, 4, 4),
    9:  (4, 2, 2),
    10: (10, 5, 5),
    11: (3, 2, 2),
}

DEMANDA = {i: sum(p) for i, p in DEMANDA_PRODUCTOS.items()}  # total por cantón

# Matriz de distancias por carretera (km), simétrica, del Excel base
DIST = [
    [0,  0,  70,  57,  30, 33,  57,  82,  71,  98,  69,  84],
    [0,  0,  70,  57,  30, 33,  57,  82,  71,  98,  69,  84],
    [70, 70,  0,  25,  62, 39,  65,  58,  83,  37, 135,  15],
    [57, 57, 25,   0,  60, 25,  74,  76,  93,  62, 116,  39],
    [30, 30, 62,  60,   0, 38,  27,  54,  42,  79,  95,  73],
    [33, 33, 39,  25,  38,  0,  58,  70,  76,  72,  96,  54],
    [57, 57, 65,  74,  27, 58,   0,  31,  19,  68, 120,  71],
    [82, 82, 58,  76,  54, 70,  31,   0,  38,  44, 148,  57],
    [71, 71, 83,  93,  42, 76,  19,  38,   0,  81, 128,  88],
    [98, 98, 37,  62,  79, 72,  68,  44,  81,   0, 166,  26],
    [69, 69, 135, 116, 95, 96, 120, 148, 128, 166,   0, 150],
    [84, 84, 15,  39,  73, 54,  71,  57,  88,  26, 150,   0],
]

# Coordenadas aproximadas de las cabeceras de cantón (solo para el mapa)
COORDS = {
    0:  (10.6346, -85.4407),  # CD Guanacaste (Liberia)
    1:  (10.6346, -85.4370),  # Liberia (ligero offset para que se vea junto al CD)
    2:  (10.1483, -85.4520),  # Nicoya
    3:  (10.2614, -85.5867),  # Santa Cruz
    4:  (10.5256, -85.2547),  # Bagaces
    5:  (10.4386, -85.5500),  # Carrillo (Filadelfia)
    6:  (10.4264, -85.0930),  # Cañas
    7:  (10.2807, -84.9594),  # Abangares (Las Juntas)
    8:  (10.4707, -84.9669),  # Tilarán
    9:  (9.9847,  -85.2519),  # Nandayure (Carmona)
    10: (11.0728, -85.6310),  # La Cruz
    11: (10.0608, -85.4192),  # Hojancha
}


# ---------------------------------------------------------------------------
# 2. NIVEL 1 — DISEÑO DE VIAJES (CVRP con entrega dividida + Clarke-Wright)
# ---------------------------------------------------------------------------

def dividir_demanda(demanda, capacidad=CAPACIDAD):
    """Entrega dividida (lámina 2): un cantón con demanda > capacidad se
    atiende con viajes de camión lleno (CD -> cantón -> CD con 24 pallets)
    y deja un remanente <= capacidad que entra al ruteo Clarke-Wright.

    Devuelve (viajes_llenos, remanente):
      viajes_llenos: lista de (nodo, carga=capacidad)
      remanente: dict nodo -> demanda restante (0 < r <= capacidad)
    """
    viajes_llenos = []
    remanente = {}
    for i, d in demanda.items():
        llenos, resto = divmod(d, capacidad)
        if resto == 0 and llenos > 0:        # demanda múltiplo exacto de 24
            llenos, resto = llenos - 1, capacidad
        viajes_llenos += [(i, capacidad)] * llenos
        if resto > 0:
            remanente[i] = resto
    return viajes_llenos, remanente


def clarke_wright(remanente, dist=DIST, capacidad=CAPACIDAD):
    """Heurística de ahorros Clarke-Wright (versión paralela).
    s(i,j) = d(0,i) + d(0,j) - d(i,j). Fusiona rutas por sus extremos
    mientras la carga combinada no exceda la capacidad del camión.
    Devuelve lista de rutas, cada una como lista de nodos cliente.
    """
    rutas = {i: [i] for i in remanente}        # ruta de cada nodo
    carga = {i: remanente[i] for i in remanente}
    ruta_de = {i: i for i in remanente}        # nodo -> id de su ruta

    ahorros = sorted(
        (
            (dist[0][i] + dist[0][j] - dist[i][j], i, j)
            for i in remanente for j in remanente if i < j
        ),
        reverse=True,
    )

    for s, i, j in ahorros:
        if s < 0:   # ahorro 0 sí se acepta: une rutas sin aumentar km
            break
        ri, rj = ruta_de[i], ruta_de[j]
        if ri == rj:
            continue
        if carga[ri] + carga[rj] > capacidad:
            continue
        Ri, Rj = rutas[ri], rutas[rj]
        # i y j deben ser extremos de sus rutas para poder unirlas
        if Ri[-1] == i and Rj[0] == j:
            nueva = Ri + Rj
        elif Rj[-1] == j and Ri[0] == i:
            nueva = Rj + Ri
        elif Ri[0] == i and Rj[0] == j:
            nueva = Ri[::-1] + Rj
        elif Ri[-1] == i and Rj[-1] == j:
            nueva = Ri + Rj[::-1]
        else:
            continue
        rutas[ri] = nueva
        carga[ri] += carga[rj]
        del rutas[rj], carga[rj]
        for n in nueva:
            ruta_de[n] = ri

    return [rutas[r] for r in rutas]


def distancia_ruta(ruta, dist=DIST):
    """Distancia CD -> ruta -> CD en km."""
    km = dist[0][ruta[0]]
    for a, b in zip(ruta, ruta[1:]):
        km += dist[a][b]
    km += dist[ruta[-1]][0]
    return km


def construir_viajes(velocidad_kmh=60.0, servicio_min=15.0,
                     capacidad=CAPACIDAD, demanda=None):
    """NIVEL 1 completo. Devuelve lista de viajes, cada uno:
    {id, ruta (nodos), nombres, carga, km, horas, paradas}
    horas = km/velocidad + paradas * servicio_min/60
    """
    demanda = dict(DEMANDA if demanda is None else demanda)
    llenos, remanente = dividir_demanda(demanda, capacidad)
    viajes = []

    for nodo, carga in llenos:  # viajes de camión lleno (entrega dividida)
        km = dist_ida_vuelta = DIST[0][nodo] * 2
        horas = km / velocidad_kmh + servicio_min / 60.0
        viajes.append(dict(ruta=[nodo], carga=carga, km=km, horas=horas,
                           tipo="Camión lleno"))

    for ruta in clarke_wright(remanente, capacidad=capacidad):
        km = distancia_ruta(ruta)
        carga = sum(remanente[i] for i in ruta)
        horas = km / velocidad_kmh + len(ruta) * servicio_min / 60.0
        viajes.append(dict(ruta=ruta, carga=carga, km=km, horas=horas,
                           tipo="Ruta Clarke-Wright"))

    # ordenar: primero las rutas más largas (lectura más natural en la tabla)
    viajes.sort(key=lambda v: (-v["km"], -v["carga"]))
    for k, v in enumerate(viajes, 1):
        v["id"] = k
        v["nombres"] = " → ".join(NOMBRES[i] for i in v["ruta"])
        v["paradas"] = len(v["ruta"])
        v["cargas_nodo"] = {
            i: (capacidad if v["tipo"] == "Camión lleno"
                else dividir_demanda(demanda, capacidad)[1][i])
            for i in v["ruta"]
        }
    return viajes


# ---------------------------------------------------------------------------
# 3. NIVEL 2 — ASIGNACIÓN DE VIAJES A CAMIONES (lámina 4)
# ---------------------------------------------------------------------------

def asignar_camiones(viajes, jornada_h=8.0, recarga_min=20.0):
    """Un camión encadena varios viajes en su jornada: entrega, vuelve,
    recarga (recarga_min) y sale otra vez. First-Fit Decreasing:
    se ordenan los viajes por duración y cada uno se asigna al primer
    camión donde quepa; si no cabe en ninguno, se abre un camión nuevo.

    Devuelve lista de camiones: {id, viajes, horas, km, pallets}
    """
    recarga_h = recarga_min / 60.0
    camiones = []
    for v in sorted(viajes, key=lambda v: -v["horas"]):
        colocado = False
        for c in camiones:
            extra = v["horas"] + recarga_h  # recarga antes de salir de nuevo
            if c["horas"] + extra <= jornada_h:
                c["viajes"].append(v)
                c["horas"] += extra
                colocado = True
                break
        if not colocado:
            camiones.append(dict(viajes=[v], horas=v["horas"]))
    for k, c in enumerate(camiones, 1):
        c["id"] = k
        c["km"] = sum(v["km"] for v in c["viajes"])
        c["pallets"] = sum(v["carga"] for v in c["viajes"])
        c["viajes"].sort(key=lambda v: v["id"])
    return camiones


# ---------------------------------------------------------------------------
# 4. RESUMEN / KPIs
# ---------------------------------------------------------------------------

def resumen(viajes, camiones, capacidad=CAPACIDAD):
    demanda_total = sum(DEMANDA.values())
    return dict(
        provincia=PROVINCIA,
        cantones=len(DEMANDA),
        demanda_total=demanda_total,
        flota_minima=math.ceil(demanda_total / capacidad),
        viajes=len(viajes),
        km_total=sum(v["km"] for v in viajes),
        horas_total=sum(v["horas"] for v in viajes),
        camiones=len(camiones),
        utilizacion=demanda_total / (len(viajes) * capacidad) * 100,
    )


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    viajes = construir_viajes()
    camiones = asignar_camiones(viajes)
    r = resumen(viajes, camiones)
    print(f"Provincia: {r['provincia']} · {r['cantones']} cantones · "
          f"{r['demanda_total']} pallets/sem · flota mínima {r['flota_minima']}")
    print(f"Viajes: {r['viajes']} · {r['km_total']:.0f} km · "
          f"{r['horas_total']:.1f} h · utilización {r['utilizacion']:.0f}%")
    for v in viajes:
        print(f"  Viaje {v['id']:>2} [{v['tipo']:<18}] CD → {v['nombres']} → CD"
              f" · {v['carga']} pallets · {v['km']} km · {v['horas']:.1f} h")
    print(f"Camiones físicos: {r['camiones']}")
    for c in camiones:
        ids = " + ".join(f"#{v['id']}" for v in c["viajes"])
        print(f"  Camión {c['id']:>2}: viajes {ids} · {c['horas']:.1f} h · "
              f"{c['km']} km · {c['pallets']} pallets")
