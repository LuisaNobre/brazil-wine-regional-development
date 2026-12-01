"""Abra o mapa local com: python visualizar_mapa.py (Ctrl+C para encerrar)."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import webbrowser


def main():
    folder = Path(__file__).resolve().parent / 'site'
    if not (folder / 'public/data/fabricantes.geojson').exists():
        raise SystemExit('Gere os dados do mapa antes de visualizar.')
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=str(folder)))
    url = f'http://127.0.0.1:{server.server_port}/'
    print(f'Mapa local: {url}\nUse Ctrl+C para encerrar.', flush=True)
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nServidor encerrado.')
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
