import requests
from bs4 import BeautifulSoup
import os
import smtplib
from email.message import EmailMessage

txt_file_name = 'call_history.txt'

bot_email = 'bot.notificaciones.minas@gmail.com'
bot_password = os.environ.get('BOT_PASSWORD')
my_email = 'sleonse@unal.edu.co'

url_minas = "https://medellin.unal.edu.co/estudiantes/convocatorias_estudiantes/Home.php?action=Mostrarcarpeta&repo_id=c9e06aa2-517f-451c-a742-a57f9dcb820c&dependencia=minas&unidad=MINAS"

def send_mail(new_call_name, new_date_name):
    msg = EmailMessage()
    msg['Subject'] = f'Nueva convocatoria publicada: {new_call_name}'
    msg['From'] = bot_email
    msg['To'] = my_email

    content = f"""Hola,

Se ha publicado una nueva convocatoria estudiantil de la Facultad de Minas:

Titulo: {new_call_name}
Fecha de publicacion: {new_date_name}

Puedes verla aqui: {url_minas}
"""
    msg.set_content(content)

    try:
        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as smtp:
            smtp.login(bot_email, bot_password)
            smtp.send_message(msg)
            print('Email sent successfully')
    except Exception as e:
        print(f'Cannot send email, error: {e}')

def main():
    last_registered_call = ''
    if os.path.exists(txt_file_name):
        with open(txt_file_name, "r", encoding="utf-8") as file:
            last_registered_call = file.read().strip()

    try:
        print("Trying to connect to the URL...")
        
        # Agregamos un User-Agent para evitar ser bloqueados por el servidor
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        respuesta = requests.get(url_minas, headers=headers)

        print("Status code:", respuesta.status_code)

        if respuesta.status_code == 200:
            print("\nSuccessfully joined")

            soup = BeautifulSoup(respuesta.text, 'html.parser')
            table_body = soup.find('tbody')
            
            # Validación de seguridad: Verificar si la tabla realmente existe en la página
            if not table_body:
                print("Error: No se encontró el cuerpo de la tabla (tbody) en el HTML.")
                return

            first_row = table_body.find('tr')
            if not first_row:
                print("Error: La tabla está vacía (no se encontraron etiquetas tr).")
                return

            columns = first_row.find_all('td')
            if len(columns) < 2:
                print("Error: Las columnas no tienen el formato esperado.")
                return

            label_a = columns[0].find('a')
            if not label_a:
                print("Error: No se encontró el enlace de la convocatoria.")
                return

            # Extraer nombre y fecha
            last_call_name = label_a.text.strip()
            last_call_date = columns[1].text.strip()
            
            if last_call_name != last_registered_call:
                print("\nNew call detected!")
                print(f"Name: {last_call_name}")
                print(f"Date: {last_call_date}")

                send_mail(last_call_name, last_call_date)
                    
                with open(txt_file_name, "w", encoding="utf-8") as file:
                    file.write(last_call_name)
            else:
                print(f"No new calls since {last_call_date}.")

    except Exception as e:
        print(f'Error execution: {e}')


if __name__ == "__main__":
    main()