import sqlite3

DB_NAME = "padam.db"
#Conexión con la base de datos de SQLite.
def get_connection():
    """Establece una conexión a la base de datos SQLite y devuelve el objeto de conexión."""
    conn =sqlite3.connect(DB_NAME)
    conn.execute("PRAGMA foreign_keys = ON")  # Asegura que las claves foráneas estén habilitadas
    return conn

#Creación de la base de datos y las tablas necesarias.
def init_db():
    """Inicializa la base de datos creando las tablas necesarias si no existen."""
    conn = get_connection()
    cursor = conn.cursor()

    #1. Tabla de los participantes
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS participantes (
            rut TEXT PRIMARY KEY,
            nombre TEXT NOT NULL,
            direccion TEXT NOT NULL,
            latitud REAL,
            longitud REAL,
            edad INTEGER,
            telefono TEXT,
            es_zona_roja INTEGER DEFAULT 0, -- 0 = No, 1 = Sí
            multiplicador_gravedad REAL DEFAULT 1.0,
            estado TEXT DEFAULT 'Activo' -- "Activo" o "Egresado"
        );
    """)
    # Tabla historial de visitas
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS Historial_Visitas (
        id_visita INTEGER PRIMARY KEY AUTOINCREMENT,
        rut_participante TEXT NOT NULL,
        fecha_visita TEXT NOT NULL, -- Formato YYYY-MM-DD
        tipo_visita TEXT NOT NULL, -- "Seguimiento" o "Ingreso"
        tiempo_estimado INTEGER, -- en minutos
        tiempo_real INTEGER, -- en minutos
        FOREIGN KEY (rut_participante) REFERENCES participantes(rut) ON DELETE CASCADE
    );
    """)
    conn.commit()
    conn.close()
    print("Base de datos inicializada correctamente.")

#============================================
#Funciones para manipular la base de datos
#============================================

#Funcion para agregar un participante a la base de datos.
def agregar_participante(rut, nombre, direccion, latitud=None, longitud=None, edad=None, telefono="", es_zona_roja=0, multiplicador_gravedad=1.0):
    """Agrega un nuevo participante activo a la base de datos."""
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO participantes (rut, nombre, direccion, latitud, longitud, edad, telefono, es_zona_roja, multiplicador_gravedad)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
        """, (rut, nombre, direccion, latitud, longitud, edad, telefono, es_zona_roja, multiplicador_gravedad))
        conn.commit()
        print(f"Participante {nombre} ({rut}) agregado correctamente.")
        return True
    except sqlite3.IntegrityError as e:
        print(f"Error al agregar participante: {e}")
        return False
    finally:
        if conn:
            conn.close()

#funcion para cambiar el estado de un participante
def cambiar_estado_participante(rut, nuevo_estado):
    """Cambiar el estado de un participante a ("Activo" o "Egresado")."""
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE participantes
            SET estado = ?
            WHERE rut = ?;
        """, (nuevo_estado, rut))
        conn.commit()
        if cursor.rowcount == 0:
            print(f"No se encontró participante con RUT {rut}.")
            return False
        print(f"Estado del participante {rut} cambiado a {nuevo_estado}.")
        return True
    except sqlite3.Error as e:
        print(f"Error al cambiar estado del participante: {e}")
        return False
    finally:
        if conn:
            conn.close()

#función para registrar una visita en el historial de visitas.
def registrar_visita(rut_participante, fecha_visita, tipo_visita, tiempo_estimado=30, tiempo_real=30):
    """Registra una visita en el historial de visitas de un participante."""
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO Historial_Visitas (rut_participante, fecha_visita, tipo_visita, tiempo_estimado, tiempo_real)
            VALUES (?, ?, ?, ?, ?);
        """, (rut_participante, fecha_visita, tipo_visita, tiempo_estimado, tiempo_real))
        conn.commit()
        print(f"Visita registrada para participante {rut_participante} en fecha {fecha_visita}.")
        return True
    except sqlite3.Error as e:
        print(f"Error al registrar visita: {e}")
        return False
    finally:
        if conn:
            conn.close()

#función para obtener todos los participantes activos.
def obtener_participantes_activos():
    """Obtiene todos los participantes con estado 'Activo'."""
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM participantes WHERE estado = 'Activo';
        """)
        filas = cursor.fetchall()
        return filas
    except sqlite3.Error as e:
        print(f"Error al obtener participantes activos: {e}")
        return []
    finally:
        if conn:
            conn.close()




if __name__ == "__main__":
    init_db()
