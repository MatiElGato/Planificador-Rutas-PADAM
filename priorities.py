from datetime import datetime
import pandas as pd
from database import get_connection

def resumen_participantes_prioridad(fecha_referencia=None):
    """Obtiene todos los participantes activos, calcula los días transcurridos desde su última visita y calucla su prioridad compuesta"""
    if fecha_referencia is None:
        fecha_referencia = datetime.now().date()
    elif isinstance(fecha_referencia, str):
        fecha_referencia = datetime.strptime(fecha_referencia, "%Y-%m-%d").date()
    conn = get_connection()

    query = """
    SELECT 
        p.rut,
        p.nombre,
        p.direccion,
        p.latitud,
        p.longitud,
        p.es_zona_roja,
        p.multiplicador_gravedad,
        MAX(h.fecha_visita) AS ultima_visita
    FROM participantes p
    LEFT JOIN Historial_Visitas h ON p.rut = h.rut_participante
    WHERE p.estado = 'Activo'
    GROUP BY p.rut;
    """
    try:
        df = pd.read_sql_query(query, conn)
    except Exception as e:
        print(f"Error al ejecutar la consulta: {e}")
        return pd.DataFrame()  # Retorna un DataFrame vacío en caso de error
    finally:
        conn.close()

    if df.empty:
        return df
    
    dias_sin_visitas = []
    prioridades = []

    for index, row in df.iterrows():
        if row['ultima_visita']:
            fecha_v = datetime.strptime(row['ultima_visita'], "%Y-%m-%d").date()
            dias = (fecha_referencia - fecha_v).days
        else:
            # Si nunca se ha visitado, le asignamos 90 días por defecto (alta urgencia)
            dias = 90

        dias_sin_visitas.append(max(dias, 0))
        
        # Prioridad Compuesta = Días sin visita * Multiplicador de gravedad
        prioridad = dias * row['multiplicador_gravedad']
        prioridades.append(round(prioridad, 2))

    df['dias_sin_visita'] = dias_sin_visitas
    df['prioridad_compuesta'] = prioridades

    # Ordenamos descendente por Prioridad Compuesta
    df = df.sort_values(by='prioridad_compuesta', ascending=False).reset_index(drop=True)
    
    return df

if __name__ == "__main__":
    df_prioridades = resumen_participantes_prioridad()
    print("\n--- RESUMEN DE PRIORIDADES CALCULADAS ---")
    print(df_prioridades[['rut', 'nombre', 'dias_sin_visita', 'multiplicador_gravedad', 'prioridad_compuesta']])