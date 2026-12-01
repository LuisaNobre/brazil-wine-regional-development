"""Verificações sem rede da coleta MI Social."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import download_dados_sociais as m


class Response:
    status = 200
    url = m.API
    headers = {'Content-Type': 'application/json'}

    def __init__(self, value, url=None):
        self.body = value
        if url:
            self.url = url

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class SocialDownloadTests(unittest.TestCase):
    def test_cache_preserva_zero_e_nulo_sem_repetir_requisicao(self):
        value = {'responseHeader': {'status': 0}, 'response': {'docs': [{'a': 0, 'b': None}]}}
        with tempfile.TemporaryDirectory() as directory, patch.object(m, 'RAW', Path(directory)):
            with patch('urllib.request.urlopen', return_value=Response(json.dumps(value).encode())) as network:
                client = m.Client()
                self.assertEqual(client.request({'rows': 1}), value)
                self.assertEqual(client.request({'rows': 1}), value)
                self.assertEqual(network.call_count, 1)

    def test_html_redirecionado_nao_e_dado(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(m, 'RAW', Path(directory)):
            with patch('urllib.request.urlopen', return_value=Response(b'<html>aviso</html>', 'https://www.gov.br/mds/pt-br/avisos')):
                with self.assertRaises(RuntimeError):
                    m.Client().request({'rows': 1})
                self.assertEqual(len(list(Path(directory).glob('cache/*.json'))), 0)
                self.assertEqual(len(list(Path(directory).glob('requisicoes/*.json'))), 1)

    def test_paginacao_incompleta_e_rejeitada(self):
        client = unittest.mock.Mock()
        client.request.return_value = {'response': {'numFound': 2, 'docs': [{'id': '1'}]}, 'nextCursorMark': '*'}
        with self.assertRaisesRegex(RuntimeError, 'incompleta'):
            list(m.page_documents(client, 2020, ['campo']))

    def test_documento_repetido_e_rejeitado(self):
        client = unittest.mock.Mock()
        client.request.return_value = {'response': {'numFound': 2, 'docs': [{'id': '1'}, {'id': '1'}]}, 'nextCursorMark': '*'}
        with self.assertRaisesRegex(RuntimeError, 'repetido'):
            list(m.page_documents(client, 2020, ['campo']))


if __name__ == '__main__':
    unittest.main()
