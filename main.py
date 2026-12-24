import json
import os
import smtplib
import ssl
import time
import traceback
from email.headerregistry import Address
from email.message import EmailMessage
from email.policy import SMTP
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

MAX_CALLS_PER_EMAIL = 5
# Leave room for MIME encoding within the Gmail attachment limit.
MAX_ATTACHMENT_BYTES = 18_000_000

load_dotenv(Path(__file__).with_name('.env'))

txt_file_name = os.environ.get('TXT_FILE_NAME')
bot_email = os.environ.get('BOT_EMAIL')
bot_password = os.environ.get('BOT_PASSWORD')
url_minas = os.environ.get('URL')


class PublishedCall(NamedTuple):
    name: str
    date: str
    href: str


def load_recipients():
    recipients = {}
    for position, entry in enumerate(os.environ.get('RECIPIENTS', '').split(','), 1):
        address = entry.strip()
        if not address:
            continue

        try:
            recipient = Address(addr_spec=address)
            if not recipient.username or not recipient.domain:
                raise ValueError('Missing mailbox or domain.')
        except ValueError as exc:
            raise ValueError(f'Invalid email address at position {position} in RECIPIENTS.') from exc

        recipients[recipient.addr_spec] = None

    if not recipients:
        raise ValueError('Add at least one email address to RECIPIENTS.')
    return list(recipients)


def download_pdf(session, url, byte_limit):
    portal_host = urlsplit(url_minas).netloc

    for _ in range(4):
        location = urlsplit(url)
        if location.scheme != 'https' or location.netloc.lower() != portal_host:
            raise ValueError('PDF URL is outside the UNAL portal.')

        with session.get(url, stream=True, timeout=(5, 15), allow_redirects=False) as response:
            if response.is_redirect:
                url = urljoin(url, response.headers['Location'])
                continue

            response.raise_for_status()
            if response.status_code != 200:
                raise ValueError(f'Unexpected PDF response (HTTP {response.status_code}).')

            content = bytearray()
            for chunk in response.iter_content(chunk_size=64 * 1024):
                if len(content) + len(chunk) > byte_limit:
                    raise ValueError('PDF exceeds the remaining attachment budget.')
                content.extend(chunk)

            if not content.startswith(b'%PDF-'):
                raise ValueError('The UNAL portal response is not a PDF.')
            return bytes(content)

    raise ValueError('Too many redirects while downloading the PDF.')


def download_attachments(session, page_url, calls):
    attachments = []
    remaining_bytes = MAX_ATTACHMENT_BYTES
    for call in calls:
        if remaining_bytes == 0:
            break
        if not call.href or call.href.startswith('#'):
            print(f'Skipping PDF for {call.name}: no download URL.')
            continue

        try:
            content = download_pdf(session, urljoin(page_url, call.href), remaining_bytes)
        except (requests.RequestException, ValueError) as exc:
            print(f'Skipping PDF for {call.name}: {exc}')
            continue

        filename = Path(call.name.replace('\\', '/')).name or 'convocatoria'
        if not filename.lower().endswith('.pdf'):
            filename += '.pdf'
        attachments.append((filename, content))
        remaining_bytes -= len(content)

    return attachments


def send_mail(calls, remaining_count, attachments):
    recipients = load_recipients()
    if not bot_password:
        raise ValueError('BOT_PASSWORD is not configured.')

    msg = EmailMessage(policy=SMTP.clone(cte_type='7bit'))
    if len(calls) == 1:
        msg['Subject'] = f'Nueva convocatoria publicada: {calls[0].name}'
        intro = 'Se ha publicado una nueva convocatoria estudiantil de la Facultad de Minas.'
    else:
        msg['Subject'] = f'{len(calls)} nuevas convocatorias de la Facultad de Minas'
        intro = f'Se han publicado {len(calls)} nuevas convocatorias estudiantiles de la Facultad de Minas.'
    msg['From'] = bot_email
    msg['To'] = 'undisclosed-recipients:;'

    entries = '\n\n'.join(
        f'{index}. {call.name}\n   Fecha de publicación: {call.date}'
        for index, call in enumerate(calls, start=1)
    )
    content = f'Hola,\n\n{intro}\n\n{entries}'
    if remaining_count == 1:
        content += '\n\nY 1 convocatoria más.'
    elif remaining_count > 1:
        content += f'\n\nY otras {remaining_count} convocatorias más.'
    msg.set_content(f'{content}\n\nConsulta las convocatorias aquí: {url_minas}\n')
    for filename, pdf in attachments:
        msg.add_attachment(pdf, maintype='application', subtype='pdf', filename=filename)

    with smtplib.SMTP('smtp.gmail.com', 587, timeout=30) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        smtp.login(bot_email, bot_password)

        code, response = smtp.mail(bot_email)
        if code != 250:
            raise smtplib.SMTPSenderRefused(code, response, bot_email)

        # Submit the message only after every recipient has been accepted.
        for recipient in recipients:
            code, response = smtp.rcpt(recipient)
            if code not in (250, 251):
                raise smtplib.SMTPRecipientsRefused({recipient: (code, response)})

        code, response = smtp.data(msg.as_bytes())
        if code != 250:
            raise smtplib.SMTPDataError(code, response)

    print(f'Email accepted by Gmail for {len(recipients)} recipient(s).')


def read_history(history):
    try:
        text = history.read_text(encoding='utf-8-sig').strip()
    except FileNotFoundError:
        return set(), ''

    if not text.startswith('{'):
        return set(), text

    read_calls = json.loads(text)['read_calls']
    if not isinstance(read_calls, list) or any(not isinstance(name, str) or not name for name in read_calls):
        raise ValueError(f'Invalid read_calls in {history.name}.')
    return set(read_calls), ''


def published_calls(table_body):
    calls = {}
    for row in table_body.find_all('tr'):
        columns = row.find_all('td', recursive=False)
        if len(columns) < 2:
            continue

        link = columns[0].find('a')
        name = link.text.strip() if link else ''
        if name:
            href = link.get('href', '').strip()
            calls.setdefault(name, PublishedCall(name, columns[1].text.strip(), href))

    # Publication dates use YYYY-MM-DD. Keep the page order for equal dates.
    return sorted(calls.values(), key=lambda call: call.date, reverse=True)


def legacy_read_calls(calls, checkpoint):
    for index, call in enumerate(calls):
        if call.name == checkpoint:
            return {older_call.name for older_call in calls[index:]}
    return {checkpoint}


def fetch_portal(session):
    retry_delays = (2, 4, None)
    for attempt, delay in enumerate(retry_delays, start=1):
        print(f'Connecting to the UNAL portal ({attempt}/{len(retry_delays)})...', flush=True)
        try:
            response = session.get(url_minas, timeout=20)
        except (requests.ConnectionError, requests.Timeout) as exc:
            if delay is None:
                raise
            print(f'{type(exc).__name__}: retrying in {delay} seconds.', flush=True)
            time.sleep(delay)
        else:
            response.raise_for_status()
            return response


def main():
    missing = [name for name, value in (
        ('TXT_FILE_NAME', txt_file_name),
        ('BOT_EMAIL', bot_email),
        ('URL', url_minas),
        ('RECIPIENTS', os.environ.get('RECIPIENTS')),
    ) if not value or not value.strip()]
    if missing:
        print(f'Missing environment variables: {", ".join(missing)}.', flush=True)
        return 1

    history = Path(txt_file_name)
    sent_receipt = history.with_name(f'.{history.name}.sent')
    session = requests.Session()

    try:
        # Recover a confirmed send if the previous history replacement failed.
        if sent_receipt.exists():
            sent_receipt.replace(history)
        read_calls, legacy_checkpoint = read_history(history)

        # Agregamos un User-Agent para evitar ser bloqueados por el servidor
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        session.headers.update(headers)
        respuesta = fetch_portal(session)

        print("Status code:", respuesta.status_code)

        if respuesta.status_code == 200:
            print("\nSuccessfully joined")

            soup = BeautifulSoup(respuesta.text, 'html.parser')
            table_body = soup.find('tbody')
            
            # Validación de seguridad: Verificar si la tabla realmente existe en la página
            if not table_body:
                print("Error: No se encontró el cuerpo de la tabla (tbody) en el HTML.")
                return

            calls = published_calls(table_body)
            if legacy_checkpoint:
                read_calls.update(legacy_read_calls(calls, legacy_checkpoint))

            new_calls = [call for call in calls if call.name not in read_calls]
            if not new_calls:
                print('No new calls detected.' if calls else 'No calls found in the table.')
                return

            calls_to_send = new_calls[:MAX_CALLS_PER_EMAIL]
            remaining_count = len(new_calls) - len(calls_to_send)

            print(f'\nNew calls in this email: {len(calls_to_send)}')
            for call in calls_to_send:
                print(f'- {call.name} ({call.date})')
            if remaining_count:
                print(f'Additional calls covered by this email: {remaining_count}')

            read_calls.update(call.name for call in new_calls)
            history_text = json.dumps({'read_calls': sorted(read_calls)}, ensure_ascii=False, indent=2)
            with TemporaryDirectory(dir=history.parent) as directory:
                next_history = Path(directory) / history.name
                next_history.write_text(history_text + '\n', encoding='utf-8')

                try:
                    attachments = download_attachments(session, respuesta.url, calls_to_send)
                    send_mail(calls_to_send, remaining_count, attachments)
                except Exception as exc:
                    print(f'Cannot send email, error: {exc}', flush=True)
                    traceback.print_exc()
                    return 1

                next_history.replace(sent_receipt)
                sent_receipt.replace(history)

    except requests.RequestException as exc:
        print(f'Cannot read the UNAL portal: {exc}', flush=True)
        return 1
    except Exception as exc:
        print(f'Error execution: {exc}', flush=True)
        traceback.print_exc()
        return 1
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
