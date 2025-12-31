import pandas as pd
import requests
import json
from datetime import datetime
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak, Image
from reportlab.lib.units import inch
import base64
from io import BytesIO
import os
from PIL import Image as PILImage
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock
import re

class INEAPITester:
    def __init__(self, base_url, api_key, max_workers=5):
        self.base_url = base_url
        self.api_key = api_key
        self.results = []
        self.start_time = datetime.now()
        self.max_workers = max_workers
        self.lock = Lock()

    def fix_image_orientation(self, image_path):
        """Corrige la orientación de la imagen según metadatos EXIF"""
        try:
            img = PILImage.open(image_path)
            try:
                exif = img._getexif()
                if exif is not None:
                    orientation = exif.get(274)
                    if orientation == 3: img = img.rotate(180, expand=True)
                    elif orientation == 6: img = img.rotate(270, expand=True)
                    elif orientation == 8: img = img.rotate(90, expand=True)
            except: pass
            img_buffer = BytesIO()
            img.save(img_buffer, format='JPEG')
            img_buffer.seek(0)
            return img_buffer
        except: return None

    def test_ine_validation(self, test_name, front_image_path, back_image_path,
                           reference_signature_path=None, document_type='ine',
                           crop_percentage=30):
        """Llamada al endpoint de validación"""
        url = f"{self.base_url}/api/v1/process-complete"
        test_result = {
            'test_name': test_name,
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'front_image': front_image_path,
            'back_image': back_image_path,
            'reference_signature': reference_signature_path
        }

        try:
            files = {
                'ine_image_front': ('front.jpg', open(front_image_path, 'rb'), 'image/jpeg'),
                'ine_image_back': ('back.jpg', open(back_image_path, 'rb'), 'image/jpeg')
            }
            if reference_signature_path:
                files['reference_signature'] = ('signature.jpg', open(reference_signature_path, 'rb'), 'image/jpeg')

            data = {'document_type': document_type, 'crop_percentage': crop_percentage}
            headers = {'accept': 'application/json', 'x-api-key': self.api_key}

            response = requests.post(url, headers=headers, files=files, data=data, timeout=45)
            test_result['status_code'] = response.status_code
            test_result['response_time'] = response.elapsed.total_seconds()

            if response.status_code == 200:
                json_response = response.json()
                test_result['response'] = json_response
                
                # Check similarity
                similitud = 0
                if 'comparacion' in json_response and 'similitud' in json_response['comparacion']:
                    similitud = json_response['comparacion']['similitud']
                
                if similitud > 80:
                    test_result['status'] = 'PASSED'
                else:
                    test_result['status'] = 'FAILED'
                
                test_result['details'] = f"Similitud: {similitud:.2f}%"
            else:
                test_result['status'] = 'FAILED'
                test_result['error'] = f'Error {response.status_code}'
                test_result['details'] = f'Error {response.status_code}'
                test_result['response'] = response.text[:500]

        except Exception as e:
            test_result['status'] = 'FAILED'
            test_result['error'] = str(e)
            test_result['details'] = str(e)

        with self.lock:
            self.results.append(test_result)
        return test_result

    def run_tests_concurrent(self, test_cases):
        """Ejecución concurrente"""
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {
                executor.submit(
                    self.test_ine_validation,
                    tc['name'], tc['front'], tc['back'], tc.get('reference_signature')
                ): tc for tc in test_cases
            }
            for future in as_completed(futures):
                res = future.result()
                sym = "✓" if res['status'] == 'PASSED' else "✗"
                print(f"{sym} {res['test_name']}: {res['status']}")

    def base64_to_image(self, base64_string, width=1.5*inch, height=0.9*inch):
        try:
            if ',' in base64_string: base64_string = base64_string.split(',', 1)[1]
            img_data = base64.b64decode(base64_string)
            return Image(BytesIO(img_data), width=width, height=height)
        except: return Paragraph("[Error]", getSampleStyleSheet()['Normal'])

    def generate_pdf_report(self, filename='ine_test_report.pdf'):
        doc = SimpleDocTemplate(filename, pagesize=letter, margin=(0.4*inch)*4)
        elements = []
        styles = getSampleStyleSheet()

        # Resumen
        total = len(self.results)
        passed = sum(1 for r in self.results if r['status'] == 'PASSED')
        duration = (datetime.now() - self.start_time).total_seconds()

        elements.append(Paragraph("INE Validation Test Report", styles['Heading1']))
        summary_data = [['Tests', str(total), 'Passed', str(passed), 'Failed', str(total-passed), 'Time', f'{duration:.1f}s']]
        t = Table(summary_data, colWidths=[0.7*inch]*8)
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),colors.lightgrey),('GRID',(0,0),(-1,-1),0.5,colors.grey)]))
        elements.append(t)
        elements.append(Spacer(1, 0.2*inch))

        for idx, result in enumerate(self.results, 1):
            color = colors.green if result['status'] == 'PASSED' else colors.red
            combined_details = f"{result['status']} - {result.get('details','OK')}"
            header = Table([[f"Test {idx}", f"{result.get('response_time',0):.2f}s", combined_details]], 
                          colWidths=[0.8*inch, 0.8*inch, 4.8*inch])
            header.setStyle(TableStyle([('BACKGROUND',(2,0),(2,0), color), ('TEXTCOLOR',(2,0),(2,0),colors.white), ('GRID',(0,0),(-1,-1),0.5,colors.grey)]))
            elements.append(header)

            # Nuevo Banner: Extraccion de firma credencial
            resp = result.get('response', {})
            s_status = 'N/A'
            s_msg = 'N/A'
            if isinstance(resp, dict):
                s_status = resp.get('status', 'N/A')
                s_msg = resp.get('mensaje', 'N/A')

            if s_status == 'warning':
                bg_color = colors.yellow
                txt_color = colors.black
            elif s_status == 'success':
                bg_color = colors.green
                txt_color = colors.white
            else:
                bg_color = colors.lightgrey
                txt_color = colors.black

            banner_row = ['Extraccion de firma credencial', s_status, s_msg]
            # Ajustamos anchos para sumar aprox 6.4 inch
            banner = Table([banner_row], colWidths=[2.4*inch, 1.0*inch, 3.0*inch])
            banner.setStyle(TableStyle([
                ('GRID', (0,0), (-1,-1), 0.5, colors.grey),
                ('BACKGROUND', (1,0), (1,0), bg_color),
                ('TEXTCOLOR', (1,0), (1,0), txt_color),
                ('VALIGN', (0,0), (-1,-1), 'MIDDLE')
            ]))
            elements.append(banner)

            # Fila de imágenes: Frontal, Trasera, Firma Extraída, Firma Redibujada, Firma Referencia
            row = []
            img_w = 1.35*inch
            img_h = 0.8*inch
            
            # Frontal
            f_img = self.fix_image_orientation(result['front_image'])
            row.append(Image(f_img, width=img_w, height=img_h) if f_img else "No Front")
            # Trasera
            b_img = self.fix_image_orientation(result['back_image'])
            row.append(Image(b_img, width=img_w, height=img_h) if b_img else "No Back")
            
            # Respuestas API
            if 'response' in result and isinstance(result['response'], dict):
                # Firma Extraída
                extracted = result['response'].get('firma', {}).get('firma_recortada_base64', '')
                if extracted:
                    row.append(self.base64_to_image(extracted, width=img_w, height=img_h))
                else:
                    row.append(Paragraph("Not Found", styles['Normal']))

                # Firma Redibujada (Nuevo)
                redrawn = result['response'].get('firma', {}).get('firma_redibujada_base64', '')
                if redrawn:
                    row.append(self.base64_to_image(redrawn, width=img_w, height=img_h))
                else:
                    row.append(Paragraph("No Redrawn", styles['Normal']))
                
                # Firma Referencia
                # Priorizar la respuesta del API como solicitó el usuario
                if 'comparacion' in result['response'] and 'firma_referencia_base64' in result['response']['comparacion']:
                    ref_b64 = result['response']['comparacion']['firma_referencia_base64']
                    row.append(self.base64_to_image(ref_b64, width=img_w, height=img_h))
                elif result.get('reference_signature') and os.path.exists(result.get('reference_signature')):
                    ref_path = result.get('reference_signature')
                    ref_img = self.fix_image_orientation(ref_path)
                    row.append(Image(ref_img, width=img_w, height=img_h) if ref_img else "Ref Error")
                else:
                    row.append("No Ref")
            else:
                row.extend(["", "", ""])

            img_table = Table([row], colWidths=[img_w]*5)
            img_table.setStyle(TableStyle([('GRID',(0,0),(-1,-1),0.5,colors.lightgrey),('VALIGN',(0,0),(-1,-1),'MIDDLE')]))
            elements.append(img_table)
            elements.append(Spacer(1, 0.1*inch))

        doc.build(elements)

def load_test_cases_from_csv(csv_path):
    """Carga y empareja imágenes desde el archivo CSV"""
    if not os.path.exists(csv_path):
        print(f"Error: No se encuentra {csv_path}")
        return []

    df = pd.read_csv(csv_path)
    # Filtrar credenciales de elector o firmas explicitamente
    # Necesitamos filas donde (tipo_credencial == CREDENCIAL_ELECTOR) O (es_firma == True)
    df['es_firma_str'] = df['es_firma'].astype(str)
    df = df[
        (df['tipo_credencial'] == 'CREDENCIAL_ELECTOR') | 
        (df['es_firma_str'] == 'True')
    ]
    
    test_cases = []
    grouped = df.groupby('id_jugador')

    for id_jugador, group in grouped:
        front = group[group['lado'].str.lower() == 'front']
        back = group[group['lado'].str.lower() == 'back']

        if not front.empty and not back.empty:
            front_path = front.iloc[0]['ruta_imagen']
            back_path = back.iloc[0]['ruta_imagen']
            
            signature = group[group['es_firma_str'] == 'True']
            reference_signature_path = None
            if not signature.empty:
                reference_signature_path = signature.iloc[0]['ruta_imagen']

            # Validar que los archivos existan físicamente
            if os.path.exists(front_path) and os.path.exists(back_path):
                case = {
                    'name': f"ID: {id_jugador[:8]}",
                    'front': front_path,
                    'back': back_path
                }
                if reference_signature_path and os.path.exists(reference_signature_path):
                    case['reference_signature'] = reference_signature_path
                
                test_cases.append(case)
            else:
                print(f"Advertencia: Archivos no encontrados para {id_jugador}")
    
    return test_cases

if __name__ == "__main__":
    # URL y API KEY según tu cURL
    # BASE_URL = "https://extractcomparesignatures-production.up.railway.app"
    BASE_URL = "http://localhost:8000"
    API_KEY = "Pw66LM7WSm!vORQPdRcnX"

    tester = INEAPITester(BASE_URL, API_KEY, max_workers=5)
    
    csv_file = 'credenciales_output_filtrado.csv'
    # csv_file = 'credenciales_output2.csv'
    print(f"Cargando casos desde {csv_file}...")
    casos = load_test_cases_from_csv(csv_file)

    if casos:
        print(f"Iniciando {len(casos)} pruebas...")
        tester.run_tests_concurrent(casos)
        
        print("Generando reporte PDF...")
        tester.generate_pdf_report('ine_validation_report_final.pdf')
        
        print("Generando reporte CSV...")
        import csv
        with open('ine_validation_results_final.csv', 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            # Headers solicitados
            writer.writerow(['Test Name', 'Status', 'Mensaje', 'Similitud', 'Firma Extraida (Base64)', 'Firma Referencia'])
            
            for res in tester.results:
                status = res.get('status', 'FAILED')
                details = res.get('details', '')
                
                extracted_sig = ""
                ref_sig = ""
                
                if 'response' in res and isinstance(res['response'], dict):
                    resp = res['response']
                    extracted_sig = resp.get('firma', {}).get('firma_recortada_base64', '')
                    ref_sig = resp.get('comparacion', {}).get('firma_referencia_base64', '')
                    if not ref_sig:
                        ref_sig = res.get('reference_signature', '')

                writer.writerow([
                    res['test_name'],
                    status,
                    details,
                    details, # Repetimos porque 'details' contiene "Similitud: XX%" o el error
                    extracted_sig,
                    ref_sig
                ])
        print("Reporte CSV generado: ine_validation_results_final.csv")
    else:
        print("No se encontraron pares válidos para procesar.")