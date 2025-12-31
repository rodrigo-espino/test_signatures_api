import pandas as pd
import os

def filter_csv(input_file, output_file):
    if not os.path.exists(input_file):
        print(f"Error: No existe el archivo {input_file}")
        return

    print(f"Leyendo {input_file}...")
    df = pd.read_csv(input_file)
    
    # Asegurar tipo string para comparaciones
    df['es_firma_str'] = df['es_firma'].astype(str)
    
    # Agrupar por jugador
    grouped = df.groupby('id_jugador')
    
    valid_ids = []
    
    for id_jugador, group in grouped:
        # Verificar si tiene Credencial Elector (Front Y Back)
        # Ojo: El requerimiento dice "tenga tipo_credencial CREDENCIAL_ELECTOR y FIRMA"
        # Asumo que se refiere a que exista el registro, idealmente completo (Front+Back) para que sirva.
        # En el script de prueba validabamos Front y Back. Aqui seremos consistentes.
        
        has_cred_front = not group[(group['tipo_credencial'] == 'CREDENCIAL_ELECTOR') & (group['lado'] == 'Front')].empty
        has_cred_back = not group[(group['tipo_credencial'] == 'CREDENCIAL_ELECTOR') & (group['lado'] == 'Back')].empty
        
        # Verificar si tiene Firma
        # En el CSV se ve tipo_credencial='FIRMA' y es_firma=True
        has_signature = not group[group['es_firma_str'] == 'True'].empty
        
        # Condición estricta: Credencial (Front+Back) Y Firma
        if has_cred_front and has_cred_back and has_signature:
            valid_ids.append(id_jugador)
            
    print(f"Jugadores originales: {len(grouped)}")
    print(f"Jugadores válidos (con Credencial y Firma): {len(valid_ids)}")
    
    # Filtrar el dataframe original manteniendo solo los IDs válidos
    df_filtered = df[df['id_jugador'].isin(valid_ids)]
    
    # Eliminar columna auxiliar
    df_filtered = df_filtered.drop(columns=['es_firma_str'])
    
    print(f"Guardando en {output_file}...")
    df_filtered.to_csv(output_file, index=False)
    print("Listo.")

if __name__ == "__main__":
    filter_csv('/Users/rodrigo/Documents/test/credenciales_output.csv', '/Users/rodrigo/Documents/test/credenciales_output_filtrado.csv')
