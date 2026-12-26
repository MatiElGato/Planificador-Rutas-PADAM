import os 
import googlemaps
import pandas as pd
from dotenv import load_dotenv

load_dotenv() #carga información de .env sensible

API_KEY = os.getenv("GOOGLE_MAPS_API_KEY")

def obtener_cliente_gmaps():
    """Inicializar el cliente de Google Maps API."""
    if not API_KEY or API_KEY == "TU_API_KEY_AQUI":
        raise ValueError("La clave de API de Google Maps no está configurada correctamente.")
        return None
    try: 
        return googlemaps.Client(key=API_KEY)
    except Exception as e:
        print(f"Error al inicializar el cliente de Google Maps: {e}")
        return None

def geocodifcar_coordenadas(direccion_texto):
    """Convierte la dirección de texto en coordenadas geograficas, longitud y latitud"""
    gmaps = obtener_cliente_gmaps()
    if not gmaps:
        return None, None
    try:
        resultado = gmaps.geocode(direccion_texto)
        if resultado:
            location = resultado[0]['geometry']['location']
            return location['lat'], location['lng']
        else:
            print(f"No se encontraron resultados para la dirección: {direccion_texto}")
            return None, None
    except Exception as e:
        print(f"Error al geocodificar la dirección: {e}")
        return None, None

def calcular_matriz_tiempos(puntos_coors):
    """Dada una lista de tuplas de coordenadas retorna una matriz con los minutos de viaje que existe entre cada par de puntos, es deicr aqui es donde se definen todos los arcos de viaje"""
    gmaps = obtener_cliente_gmaps()
    n = len(puntos_coors)

    if not gmaps:
        print("genernando matriz sintetica de tiempos sin API de Google Maps ")
        import numpy as np 
        matriz = np.zeros((n,n))
        for i in range(n):
            for j in range(n):
                if i != j:
                    lat_diff = abs(puntos_coors[i][0] - puntos_coors[j][0])
                    lon_diff = abs(puntos_coors[i][1] - puntos_coors[j][1])
                    matriz[i][j] = round((lat_diff + lon_diff) * 100 + 5, 1)
        return matriz
    try: 
        origins = [f"{lat},{lng}" for lat, lng in puntos_coors]
        destinations = origins
        response = gmaps.distance_matrix(origins=origins, destinations=destinations, mode="driving", departure_time="now")
        import numpy as np
        matriz_tiempos = np.zeros((n, n))
        for i, row in enumerate(response['rows']):
            for j, element in enumerate(row['elements']):
                if element['status'] == 'OK':
                    matriz_tiempos[i][j] = element['duration']['value'] / 60.0
                    matriz_tiempos[i][j] = round(matriz_tiempos[i][j], 1)
                else:
                    matriz_tiempos[i][j] = float('inf')
        return matriz_tiempos
    except Exception as e:
        print(f"Error al calcular la matriz de tiempos: {e}")
        return None

if __name__ == "__main__":
    print("--- PRUEBA DE MÓDULO GEOGRÁFICO ---")
    
    # Prueba de geocodificación
    lat, lng = geocodifcar_coordenadas("Plaza de Armas, Santiago, Chile")
    print(f"Coordenadas obtenidas: Lat = {lat}, Lng = {lng}")

    # Prueba de matriz con coordenadas ficticias de Santiago
    coords_prueba = [
        (-33.4372, -70.6506),  # Plaza de Armas
        (-33.4170, -70.6060),  # Costanera Center
        (-33.4569, -70.6482)   # Parque O'Higgins
    ]
    
    matriz = calcular_matriz_tiempos(coords_prueba)
    print("\nMatriz de Tiempos (minutos):")
    print(matriz)
