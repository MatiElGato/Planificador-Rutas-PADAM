import streamlit as st
import pandas as pd
import numpy as np

# Importar nuestros módulos
import database as db
import priorities as pr
import geo_services as geo
import optimizer as opt

# Configuración de la página
st.set_page_config(page_title="PADAM - Ruteo Inteligente", page_icon="🚐", layout="wide")

st.title("🚐 Sistema de Planificación PADAM")
st.markdown("Plataforma de asignación y ruteo para el programa de atención médica domiciliaria.")

# Inicializar Base de Datos si no existe
db.init_db()

# Crear Pestañas
tab1, tab2, tab3 = st.tabs(["👥 Gestión de Participantes", "🚨 Prioridades", "🗺️ Planificación Diaria"])

# ==========================================
# PESTAÑA 1: GESTIÓN DE PARTICIPANTES
# ==========================================
with tab1:
    st.header("Ingreso de Nuevos Participantes")
    
    with st.form("form_nuevo_participante"):
        col1, col2 = st.columns(2)
        with col1:
            rut = st.text_input("RUT (ej: 12345678-9)")
            nombre = st.text_input("Nombre Completo")
            edad = st.number_input("Edad", min_value=60, max_value=120, value=75)
        with col2:
            direccion = st.text_input("Dirección (ej: Plaza de Armas, Santiago)")
            telefono = st.text_input("Teléfono de Contacto (ej: +56912345678)")
            multiplicador = st.slider("Multiplicador de Gravedad", 1.0, 3.0, 1.0, 0.1)
            zona_roja = st.checkbox("¿Pertenece a Zona Roja? (Solo visitas joranda Mañana)")
            
        submit = st.form_submit_button("Guardar Participante")
        
        if submit:
            if rut and nombre and direccion:
                # 1. Buscar coordenadas
                lat, lng = geo.geocodifcar_coordenadas(direccion)
                # 2. Guardar en base de datos
                exito = db.agregar_participante(rut, nombre, direccion, lat, lng, edad, telefono, int(zona_roja), multiplicador)
                if exito:
                    st.success(f"Participante {nombre} guardado correctamente.")
                else:
                    st.error("Error al guardar. Verifica que el RUT no esté duplicado.")
            else:
                st.warning("RUT, Nombre y Dirección son obligatorios.")

    st.divider()
    st.subheader("Directorio de Activos")
    # Mostrar tabla de participantes
    activos = db.obtener_participantes_activos()
    if activos:
        df_activos = pd.DataFrame(activos, columns=['RUT', 'Nombre', 'Dirección', 'Lat', 'Lon', 'Edad', 'Teléfono', 'Zona Roja', 'Mult. Gravedad', 'Estado'])
        st.dataframe(df_activos, use_container_width=True)

# ==========================================
# PESTAÑA 2: PRIORIDADES
# ==========================================
with tab2:
    st.header("Ranking de Urgencias y Días de Rezago")
    st.info("El sistema cruza el historial de visitas con el factor de gravedad para sugerir quiénes deben ser visitados hoy.")
    
    if st.button("🔄 Actualizar Prioridades"):
        df_prioridades = pr.resumen_participantes_prioridad()
        if not df_prioridades.empty:
            st.dataframe(df_prioridades, use_container_width=True)
        else:
            st.warning("No hay datos suficientes o no hay participantes activos.")

# ==========================================
# PESTAÑA 3: PLANIFICACIÓN (EL MOTOR GUROBI)
# ==========================================
with tab3:
    st.header("Generación de Itinerarios (Decisión Profesional)")

    #selector de la jornada 
    jornada_select = st.selectbox("Seleccionar Jornada", options=["Completa", "Mañana", "Tarde"])
    # 1. Configuración de Furgones
    colA, colB = st.columns(2)
    with colA:
        num_vehiculos = st.number_input("Cantidad de Furgones", min_value=1, max_value=5, value=1)
    with colB:
        dotacion = st.number_input("Profesionales por Furgón", min_value=1, max_value=10, value=2)
        
    st.divider()
    st.subheader("📋 Selección de Pacientes y Ajuste Clínico")
    st.markdown("El sistema te sugiere pacientes según su urgencia. **Marca la casilla 'Incluir' para enviarlos a Gurobi y edita el 'Multiplicador' si su estado clínico cambió.**")

    # 2. Cargar Candidatos
    df_candidatos = pr.resumen_participantes_prioridad()
    
    if df_candidatos.empty:
        st.info("No hay participantes activos en el sistema.")
    else:
        # Pre-seleccionar automáticamente a los más urgentes (ej. prioridad >= 50)
        df_candidatos.insert(0, 'Incluir_en_Ruta', df_candidatos['prioridad_compuesta'] >= 50)
        
        # Mostrar Editor de Datos (Data Editor)
        df_editado = st.data_editor(
            df_candidatos,
            column_config={
                "Incluir_en_Ruta": st.column_config.CheckboxColumn("✅ Incluir", help="Selecciona si se visitará hoy"),
                "multiplicador_gravedad": st.column_config.NumberColumn("⚠️ Multiplicador", min_value=0.1, max_value=5.0, step=0.1, format="%.1f"),
                "rut": st.column_config.TextColumn("RUT", disabled=True),
                "nombre": st.column_config.TextColumn("Nombre", disabled=True),
                "dias_sin_visita": st.column_config.NumberColumn("Días sin Visita", disabled=True),
                "prioridad_compuesta": st.column_config.NumberColumn("Prioridad (Sug.)", disabled=True),
                "direccion": None, # Ocultamos columnas técnicas en la vista para no saturar
                "latitud": None,
                "longitud": None,
                "es_zona_roja": st.column_config.CheckboxColumn("Zona Roja", disabled=True)
            },
            hide_index=True,
            use_container_width=True
        )

        if st.button("🚀 Optimizar Rutas con la Selección", type="primary"):
            with st.spinner("Actualizando datos, calculando tiempos y ejecutando Gurobi..."):
                
                # A. Detectar cambios en multiplicadores y guardarlos en la Base de Datos
                conn = db.get_connection()
                cursor = conn.cursor()
                for i, row in df_editado.iterrows():
                    mult_original = df_candidatos.loc[i, 'multiplicador_gravedad']
                    mult_nuevo = row['multiplicador_gravedad']
                    if mult_nuevo != mult_original:
                        # Si el médico lo cambió en la tabla, se guarda para siempre en SQLite
                        cursor.execute("UPDATE Participantes SET multiplicador_gravedad = ? WHERE rut = ?", (mult_nuevo, row['rut']))
                conn.commit()
                conn.close()

                # B. Filtrar solo los pacientes que el profesional decidió incluir
                df_final = df_editado[df_editado['Incluir_en_Ruta'] == True].copy()
                
                # Recalcular la prioridad compuesta por si el multiplicador fue modificado
                df_final['prioridad_compuesta'] = df_final['dias_sin_visita'] * df_final['multiplicador_gravedad']
                
                if df_final.empty:
                    st.error("Debes seleccionar al menos un paciente para crear la ruta.")
                else:
                    # C. Generar Matriz de Tiempos
                    coords = [(row['latitud'], row['longitud']) for _, row in df_final.iterrows()]
                    coords_central = (-33.4372, -70.6506) # Central
                    coords_totales = [coords_central] + coords
                    
                    # Limpieza por si no hay API Key de Google
                    coords_limpias = [(c[0] if c[0] else 0, c[1] if c[1] else 0) for c in coords_totales]
                    matriz = geo.calcular_matriz_tiempos(coords_limpias)
                    
                    # D. Llamar al Optimizador
                    rutas, omitidas = opt.resolver_optimizacion_padam_discreto(
                        df_final, 
                        matriz_tiempos_discretos=matriz,
                        num_furgones=num_vehiculos,
                        tipo_jornada=jornada_select,
                        dotacion_inicial=dotacion
                    )
                    
                    if rutas:
                        st.success("¡Itinerario generado con éxito!")
                        
                        if omitidas:
                            st.warning(f"🚨 Urgencias que quedaron fuera por falta de tiempo: {omitidas}")
                            
                        # Mostrar Itinerario Final
                        for furgon, itinerario in rutas.items():
                            st.subheader(f"📍 {furgon}")
                            st.dataframe(pd.DataFrame(itinerario), use_container_width=True)
                    else:
                        st.error("Gurobi no encontró una solución factible. Intenta aumentar los bloques de tiempo o reducir pacientes.")