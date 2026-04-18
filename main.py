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

    content = f"""
    Hola,

    Se ha publicado una nueva convocatoria estudiandil de la facultad de minas:

    Titulo: {new_call_name}
    Fecha de pulicacion: {new_date_name}

    Puedes verla aqui: {url_minas}

    
    """
    msg.set_content(content)

    try:
        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as smtp:
            smtp.login(bot_email, bot_password)
            smtp.send_message(msg)
            print('email sent successfully')
    except Exception as e:
            print(f' cannot sent email, error: {e}')

def main():
    last_registered_call = ''
    if os.path.exists(txt_file_name):

        with open(txt_file_name, "r", encoding="utf-8") as file:
            last_registered_call = file.read().strip()

    try:
        print("trying to connect to the url")

        respuesta = requests.get(url_minas)

        print("Status code:", respuesta.status_code)


        if respuesta.status_code == 200:
            print("\nSuccesfully joined")


            soup = BeautifulSoup(respuesta.text, 'html.parser')
            table_body = soup.find('tbody')
            first_row = table_body.find('tr')
            columns = first_row.find_all('td')
            label_a = columns[0].find('a')

            # name and date of the call

            last_call_name = label_a.text.strip()
            last_call_date = columns[1].text.strip()
            if last_call_name != last_registered_call:
                print("\nnew call detected")
                print(f"name: {last_call_name}")
                print(f"date: {last_call_date}")


                send_mail(last_call_name, last_call_date)
                    

                with open(txt_file_name, "w", encoding="utf-8") as file:
                        file.write(last_call_name)
            else:
                print(f"not new calls since {last_call_date}")

    except Exception as e:
        print(f'error: {e}')


if __name__ == "__main__":
    main()