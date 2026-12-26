import math
import gurobipy as gp
from gurobipy import GRB
import pandas as pd
import numpy as np

def resolver_optimizacion_padam_discreto(
    df_pacientes, 
    matriz_tiempos_discretos, 
    num_furgones=2, 
    tipo_jornada="Completa",      # "Completa", "Mañana", "Tarde"
    dotacion_inicial=2, 
    capacidad_furgon=4, 
    t_inicio_colacion=28,         # Bloque 28 (13:30)
    t_fin_colacion=33,            # Bloque 33 (14:30)
    tolerancia_almuerzo_min=20    # Tolerancia en minutos (20 min = 2 bloques)
):
    """
    Resuelve el problema de ruteo PADAM considerando:
    - Periodos discretos de 10 min (51 bloques totales: 09:00 a 17:30).
    - Flexibilidad horaria en colación (atraso/salida anticipada de hasta 20 min).
    - Tiempos de visita (tau_i) dinámicos por paciente.
    - Jornadas por turno (Mañana, Tarde, Completa).
    """
    num_pacientes = len(df_pacientes)
    if num_pacientes == 0:
        return None, None

    # --- DEFINICIÓN DE HORIZONTE Y CONJUNTOS ---
    periodos_totales = 51  # 51 bloques de 10 min
    T = list(range(1, periodos_totales + 1))
    
    I = list(range(1, num_pacientes + 1))  # Pacientes 1..N
    c = 0                                  # Nodo Central / Depósito
    Nodos = [c] + I
    
    # Mapeo de duraciones tau_i (en periodos de 10 min) desde el DataFrame
    tau = {}
    for i in I:
        row = df_pacientes.iloc[i-1]
        tiempo_min = row['tiempo_estimado'] if 'tiempo_estimado' in row and pd.notnull(row['tiempo_estimado']) else 30
        tau[i] = max(1, math.ceil(tiempo_min / 10.0))

    # Identificación de Urgentes vs Regulares
    U = [i for i in I if df_pacientes.iloc[i-1]['prioridad_compuesta'] >= 80]
    Regulares = [i for i in I if i not in U]
    
    K = list(range(1, num_furgones + 1))
    
    # Pesos Jerárquicos
    M1, M2, epsilon, gamma = 1000000.0, 10000.0, 0.5, 0.1
    BigM = periodos_totales + 100

    # --- MODELO GUROBI ---
    m = gp.Model("PADAM_Rutas_Discreto")
    m.Params.OutputFlag = 0

    # Variables de Decisión
    x_dejar = m.addVars([(i, t, k) for i in I for t in T for k in K], vtype=GRB.BINARY, name="x_dejar")
    x_retirar = m.addVars([(i, t, k) for i in I for t in T for k in K], vtype=GRB.BINARY, name="x_retirar")
    v = m.addVars([(nodo, t, k) for nodo in Nodos for t in T for k in K], vtype=GRB.BINARY, name="v")
    a = m.addVars([(i, t, k) for i in I for t in T for k in K], vtype=GRB.BINARY, name="a")
    D = m.addVars([(i, t) for i in I for t in T], vtype=GRB.BINARY, name="D")
    R = m.addVars([(i, t) for i in I for t in T], vtype=GRB.BINARY, name="R")
    sigma = m.addVars([(i, t) for i in I for t in T], vtype=GRB.BINARY, name="sigma")
    
    u = m.addVars(U, vtype=GRB.BINARY, name="u") if U else {}
    y = m.addVars(Regulares, vtype=GRB.BINARY, name="y") if Regulares else {}
    
    L = m.addVars([(t, k) for t in T for k in K], vtype=GRB.INTEGER, lb=0, ub=capacidad_furgon, name="L")
    e = m.addVars([(t, k) for t in T for k in K], vtype=GRB.BINARY, name="e")
    p = m.addVars([(i, t, k) for i in I for t in T for k in K], vtype=GRB.BINARY, name="p")
    W = m.addVars([(i, t, k) for i in I for t in T for k in K], vtype=GRB.CONTINUOUS, lb=0, name="W")

    # --- FUNCIÓN OBJETIVO ---
    costo_urgencias = gp.quicksum(u[i] for i in U) if U else 0
    cobertura_regulares = gp.quicksum(y[i] for i in Regulares) if Regulares else 0
    inactividad = gp.quicksum((1 - gp.quicksum(v[nodo, t, k] for nodo in Nodos)) for k in K for t in T)
    esperas_ociosas = gp.quicksum(W[i, t, k] for k in K for t in T for i in I)

    m.setObjective(
        M1 * costo_urgencias - M2 * cobertura_regulares + epsilon * inactividad + gamma * esperas_ociosas,
        GRB.MINIMIZE
    )

    # --- RESTRICCIONES DE TURNOS Y COLACIÓN FLEXIBLE ---
    bloques_tolerancia = math.ceil(tolerancia_almuerzo_min / 10.0)
    total_bloques_almuerzo = (t_fin_colacion - t_inicio_colacion + 1)
    min_bloques_en_central = max(1, total_bloques_almuerzo - bloques_tolerancia)

    for k in K:
        # A) Presencia flexible en Central durante el almuerzo
        m.addConstr(
            gp.quicksum(v[c, t, k] for t in range(t_inicio_colacion, t_fin_colacion + 1)) >= min_bloques_en_central,
            name=f"almuerzo_flexible_k{k}"
        )
        
        for t in T:
            # B) Prohibición absoluta de ATENCIÓN/VISITAS durante la ventana de almuerzo
            if t_inicio_colacion <= t <= t_fin_colacion:
                for i in I:
                    m.addConstr(v[i, t, k] == 0, name=f"no_visita_almuerzo_i{i}_t{t}_k{k}")
                    m.addConstr(x_dejar[i, t, k] == 0)
                    m.addConstr(x_retirar[i, t, k] == 0)

            # C) Máscaras de Jornada (Mañana / Tarde)
            if tipo_jornada == "Mañana":
                if t > t_inicio_colacion - 1:
                    for nodo in Nodos:
                        m.addConstr(v[nodo, t, k] == 0, name=f"mask_manana_t{t}_k{k}")
            elif tipo_jornada == "Tarde":
                if t < t_fin_colacion + 1:
                    for nodo in Nodos:
                        m.addConstr(v[nodo, t, k] == 0, name=f"mask_tarde_t{t}_k{k}")

    # --- RESTRICCIONES DE PRESENCIA Y FLUJO ---
    for k in K:
        # Inicio en la central
        if tipo_jornada != "Tarde":
            m.addConstr(v[c, 1, k] == 1, name=f"inicio_en_central_k{k}")
        else:
            m.addConstr(v[c, t_fin_colacion + 1, k] == 1, name=f"inicio_tarde_central_k{k}")

        for t in T:
            m.addConstr(gp.quicksum(v[nodo, t, k] for nodo in Nodos) <= 1, name=f"unicidad_nodo_t{t}_k{k}")
            for i in I:
                m.addConstr(x_dejar[i, t, k] + x_retirar[i, t, k] <= 1)
                m.addConstr(v[i, t, k] >= x_dejar[i, t, k])
                m.addConstr(v[i, t, k] >= x_retirar[i, t, k])
                m.addConstr(a[i, t, k] == x_dejar[i, t, k] + x_retirar[i, t, k])

    # --- RESTRICCIONES DE ESTADO DEL PACIENTE ---
    for i in I:
        for t in T:
            m.addConstr(D[i, t] == gp.quicksum(x_dejar[i, t_p, k] for t_p in range(1, t + 1) for k in K))
            m.addConstr(R[i, t] == gp.quicksum(x_retirar[i, t_p, k] for t_p in range(1, t + 1) for k in K))
            m.addConstr(sigma[i, t] == D[i, t] - R[i, t])

        # Retiro flexible con tiempo mínimo tau_i
        m.addConstr(
            gp.quicksum(x_retirar[i, t, k] for t in T for k in K) == gp.quicksum(x_dejar[i, t, k] for t in T for k in K)
        )
        for t in T:
            if t - tau[i] >= 1:
                m.addConstr(R[i, t] <= D[i, t - tau[i]])
            else:
                m.addConstr(R[i, t] == 0)

        # Nadie queda varado en el almuerzo
        m.addConstr(sigma[i, t_inicio_colacion - 1] == 0)

    # Cobertura y Metas
    for i in U:
        m.addConstr(gp.quicksum(x_dejar[i, t, k] for t in T for k in K) == 1 - u[i])
    for i in Regulares:
        m.addConstr(gp.quicksum(x_dejar[i, t, k] for t in T for k in K) == y[i])

    # --- INVENTARIO DE PROFESIONALES Y ESPERAS ---
    for k in K:
        m.addConstr(L[1, k] == dotacion_inicial)
        for t in range(2, periodos_totales + 1):
            m.addConstr(
                L[t, k] == L[t-1, k] - gp.quicksum(x_dejar[i, t, k] for i in I) + gp.quicksum(x_retirar[i, t, k] for i in I)
            )
        for t in T:
            L_ant = dotacion_inicial if t == 1 else L[t-1, k]
            for i in I:
                m.addConstr(x_dejar[i, t, k] <= L_ant)

            # Control de furgón vacío y esperas
            m.addConstr(e[t, k] >= 1 - L[t, k])
            m.addConstr(L[t, k] <= capacidad_furgon * (1 - e[t, k]))
            for i in I:
                m.addConstr(p[i, t, k] <= v[i, t, k])
                m.addConstr(p[i, t, k] <= e[t, k])
                m.addConstr(p[i, t, k] >= v[i, t, k] + e[t, k] - 1)
                m.addConstr(W[i, t, k] >= p[i, t, k] - BigM * (1 - sigma[i, t]))

        # Cierre obligatorio de turno/jornada
        if tipo_jornada != "Mañana":
            m.addConstr(v[c, periodos_totales, k] == 1)
            m.addConstr(L[periodos_totales, k] == dotacion_inicial)
        else:
            m.addConstr(v[c, t_inicio_colacion - 1, k] == 1)
            m.addConstr(L[t_inicio_colacion - 1, k] == dotacion_inicial)

    # --- RESTRICCIÓN CINEMÁTICA (MATRIZ DE TIEMPOS) ---
    if matriz_tiempos_discretos is not None:
        for k in K:
            for i in Nodos:
                for j in Nodos:
                    if i != j:
                        dist_ij = int(matriz_tiempos_discretos[i][j])
                        if dist_ij > 0:
                            for t in T:
                                for t_transit in range(t + 1, t + dist_ij + 1):
                                    if t_transit <= periodos_totales:
                                        m.addConstr(v[i, t, k] + v[j, t_transit, k] <= 1)

    # --- OPTIMIZACIÓN ---
    m.optimize()

    # --- EXTRACCIÓN Y REPORTE DE RESULTADOS ---
    if m.Status in [GRB.OPTIMAL, GRB.SUBOPTIMAL]:
        rutas = {}
        for k in K:
            itinerario = []
            eventos_estacionados = {}
            for t in T:
                for nodo in Nodos:
                    if v[nodo, t, k].X > 0.5:
                        eventos_estacionados[t] = nodo

            nodo_actual = c 
            for t in T:
                pasajeros = int(round(L[t, k].X))
                
                if t in eventos_estacionados:
                    nodo = eventos_estacionados[t]
                    nodo_actual = nodo 
                    if nodo in I:
                        if x_dejar[nodo, t, k].X > 0.5:
                            estado = "🔽 Dejar Profesional"
                        elif x_retirar[nodo, t, k].X > 0.5:
                            estado = "🔼 Retirar Profesional"
                        else:
                            estado = "⏳ Esperando en Domicilio"
                    else:
                        if t_inicio_colacion <= t <= t_fin_colacion:
                            estado = "🍱 En Colación (Central)"
                        else:
                            estado = "🏢 En Central Base"
                            
                    itinerario.append({"Periodo": t, "Ubicacion": f"Nodo {nodo}", "Estado": estado, "Pasajeros": pasajeros})
                else:
                    nodo_destino = None
                    for t_futuro in range(t + 1, periodos_totales + 1):
                        if t_futuro in eventos_estacionados:
                            nodo_destino = eventos_estacionados[t_futuro]
                            break
                    
                    if nodo_destino is not None:
                        estado = f"🚚 En tránsito (De Nodo {nodo_actual} ➔ Nodo {nodo_destino})"
                    else:
                        estado = "🅿️ Inactivo / Fin de Jornada"
                        
                    itinerario.append({"Periodo": t, "Ubicacion": "En Camino", "Estado": estado, "Pasajeros": pasajeros})
                    
            rutas[f"Furgon_{k}"] = itinerario
        
        urgencias_omitidas = [i for i in U if u[i].X > 0.5] if U else []
        return rutas, urgencias_omitidas
    else:
        print(f"⚠️ El modelo es infactible. Estado de Gurobi: {m.Status}")
        return None, None

# --- BLOQUE DE PRUEBA LOCAL ---
if __name__ == "__main__":
    df_demo = pd.DataFrame({
        'rut': ['11111111-1', '22222222-2', '33333333-3'],
        'nombre': ['Ana Torres', 'Carlos Ruiz', 'Elena Gómez'],
        'prioridad_compuesta': [90.0, 40.0, 85.0],
        'tiempo_estimado': [30, 40, 30]  # Minutos por paciente
    })
    
    # Matriz sintética (4x4) en periodos de 10 minutos (ej: 2 = 20 min de viaje)
    matriz_demo = np.array([
        [0, 2, 3, 2],
        [2, 0, 1, 2],
        [3, 1, 0, 1],
        [2, 2, 1, 0]
    ])
    
    rutas, omitidas = resolver_optimizacion_padam_discreto(
        df_demo,
        matriz_demo,
        num_furgones=1,
        tipo_jornada="Completa",
        dotacion_inicial=2,
        capacidad_furgon=4,
        t_inicio_colacion=28,
        t_fin_colacion=33,
        tolerancia_almuerzo_min=20
    )
    
    if rutas:
        print("\n--- ITINERARIO GENERADO ---")
        df_resumen = pd.DataFrame(rutas['Furgon_1'])
        print(df_resumen.to_string(index=False))