"""Baixa e atualiza os arquivos originais do PIB municipal, sem tratar dados.

Execute na raiz ou de qualquer diretório: python download_pib_municipios.py
Usa somente a biblioteca padrão. Não lê tabelas nem integra dados ao dashboard.
Origens, períodos, hashes e datas ficam em dados/IBGE/PIB_Municipios/manifesto.json.
"""
from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import time
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import Request, urlopen
import zipfile


ROOT = Path(__file__).resolve().parent
DESTINATION = Path('dados/IBGE/PIB_Municipios')
SOURCE = 'https://ftp.ibge.gov.br/Pib_Municipios/'
MINIMUM_PERIOD = (2002, 2023)
USER_AGENT = 'PIB-Municipios-Download/1.0 (local research archive)'


def now():
    return datetime.now(timezone.utc).isoformat()


def relative(path):
    return path.relative_to(ROOT).as_posix()


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def request(url, headers=None):
    """Repete apenas falhas transitórias; 304 é tratado pelo chamador."""
    for attempt in range(3):
        try:
            return urlopen(Request(url, headers={'User-Agent': USER_AGENT,
                'Accept-Encoding': 'identity', **(headers or {})}), timeout=90)
        except HTTPError as error:
            if error.code not in {408, 429, 500, 502, 503, 504} or attempt == 2:
                raise
        except (URLError, TimeoutError):
            if attempt == 2:
                raise
        time.sleep(2 ** attempt)


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.links.extend(value for key, value in attrs if key == 'href' and value)


def listing(url):
    with request(url) as response:
        parser = Links()
        raw = response.read()
        encoding = response.headers.get_content_charset()
        try:
            html = raw.decode(encoding or 'utf-8')
        except UnicodeDecodeError:
            html = raw.decode('latin-1')
        parser.feed(html)
    result = []
    for href in parser.links:
        target = urljoin(url, href)
        parsed = urlsplit(target)
        if (parsed.scheme, parsed.netloc) != ('https', 'ftp.ibge.gov.br'):
            continue
        if parsed.query or parsed.fragment or not target.startswith(url):
            continue
        suffix = target[len(url):].strip('/')
        if suffix and '/' not in suffix:
            result.append(target)
    return sorted(set(result))


def years(text):
    values = [int(value) for value in re.findall(r'(?<!\d)(?:19|20)\d{2}(?!\d)', text)]
    return (min(values), max(values)) if values else None


def discover():
    """Descobre publicações mais recentes e completa lacunas com as anteriores."""
    releases = []
    for url in listing(SOURCE):
        name = unquote(url.rstrip('/').rsplit('/', 1)[-1])
        if url.endswith('/') and re.fullmatch(r'\d{4}(?:_\d{4})?', name):
            releases.append((years(name)[1], name, url))
    if not releases:
        raise RuntimeError('Nenhuma publicação anual encontrada no índice do IBGE.')
    required_end = max(MINIMUM_PERIOD[1], max(year for year, _, _ in releases))
    covered, files = set(), []
    for _, release, url in sorted(releases, reverse=True):
        base = next((u for u in listing(url)
                     if u.rstrip('/').rsplit('/', 1)[-1].lower() == 'base'), None)
        if not base:
            continue
        candidates = []
        for source in listing(base):
            filename = unquote(source.rsplit('/', 1)[-1])
            period = years(filename)
            if filename.lower().endswith('.zip') and period:
                candidates.append({'url': source, 'publicacao': release,
                    'nome_original': filename,
                    'periodo_referencia': {'inicio': period[0], 'fim': period[1]}})
        # Seleciona todos os formatos disponíveis para cada período necessário.
        needed = [f for f in candidates if set(range(f['periodo_referencia']['inicio'],
            f['periodo_referencia']['fim'] + 1)) - covered]
        files.extend(needed)
        for item in needed:
            period = item['periodo_referencia']
            covered.update(range(period['inicio'], period['fim'] + 1))
        if set(range(MINIMUM_PERIOD[0], required_end + 1)) <= covered:
            break
    if not set(range(MINIMUM_PERIOD[0], required_end + 1)) <= covered:
        raise RuntimeError('Os nomes dos arquivos não comprovam a cobertura histórica '
                           'completa. Nada será baixado; revise a estrutura da fonte.')
    return files, required_end


def save_manifest(path, manifest):
    temporary = path.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n',
                         encoding='utf-8')
    replace_file(temporary, path)


def replace_file(source, destination):
    """Tolera bloqueios breves de sincronizadores de arquivos no Windows."""
    for attempt in range(6):
        try:
            source.replace(destination)
            return
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(0.25 * (attempt + 1))


def extracted_ok(record, digest):
    if record.get('sha256_original_extraido') != digest or not record.get('extraidos'):
        return False
    return all((ROOT / item['caminho']).is_file()
               and (ROOT / item['caminho']).stat().st_size == item['bytes']
               and sha256(ROOT / item['caminho']) == item['sha256']
               for item in record['extraidos'])


def extract(archive, target):
    """Extrai sem modificar conteúdo, verificando CRC e caminhos do ZIP."""
    output = []
    with zipfile.ZipFile(archive) as source:
        seen = set()
        for member in source.infolist():
            name = PurePosixPath(member.filename.replace('\\', '/'))
            if (name.is_absolute() or '..' in name.parts or ':' in str(name)
                    or stat.S_ISLNK(member.external_attr >> 16)):
                raise ValueError(f'Caminho não permitido no ZIP: {member.filename}')
            destination = target.joinpath(*name.parts)
            if member.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
                continue
            key = str(destination).casefold()
            if key in seen:
                raise ValueError(f'Nome duplicado no ZIP: {member.filename}')
            seen.add(key)
            destination.parent.mkdir(parents=True, exist_ok=True)
            partial = destination.with_name(destination.name + '.partial')
            try:
                with source.open(member) as incoming, partial.open('wb') as outgoing:
                    shutil.copyfileobj(incoming, outgoing, length=1024 * 1024)
                if partial.stat().st_size != member.file_size:
                    raise ValueError(f'Tamanho extraído divergente: {member.filename}')
                replace_file(partial, destination)
            finally:
                partial.unlink(missing_ok=True)
            output.append({'nome_no_zip': member.filename, 'caminho': relative(destination),
                'bytes': member.file_size, 'crc32': f'{member.CRC:08x}',
                'sha256': sha256(destination)})
    if not output:
        raise ValueError(f'ZIP sem arquivos: {archive.name}')
    return output


def sync(item, previous, folder):
    archive = folder/'originais'/item['publicacao']/item['nome_original']
    archive.parent.mkdir(parents=True, exist_ok=True)
    local_hash = sha256(archive) if archive.exists() else None
    trusted = local_hash and local_hash == previous.get('sha256')
    headers = {}
    if trusted:
        if previous.get('etag'):
            headers['If-None-Match'] = previous['etag']
        if previous.get('last_modified'):
            headers['If-Modified-Since'] = previous['last_modified']
    checked = now()
    partial = archive.with_name(archive.name + '.partial')
    downloaded, unchanged = None, False
    try:
        try:
            response = request(item['url'], headers)
        except HTTPError as error:
            if error.code != 304 or not trusted:
                raise
            error.close()
            response = None
            unchanged = True
        if response is not None:
            with response:
                metadata = {'etag': response.headers.get('ETag'),
                            'last_modified': response.headers.get('Last-Modified')}
                expected_size = response.headers.get('Content-Length')
                with partial.open('wb') as target:
                    shutil.copyfileobj(response, target, length=1024 * 1024)
            if expected_size and partial.stat().st_size != int(expected_size):
                raise ValueError(f'Download incompleto: {item["nome_original"]}')
            if not zipfile.is_zipfile(partial):
                raise ValueError(f'A resposta não é um ZIP: {item["url"]}')
            with zipfile.ZipFile(partial) as incoming:
                bad = incoming.testzip()
                if bad:
                    raise ValueError(f'CRC inválido no ZIP: {bad}')
            digest = sha256(partial)
            downloaded = now()
            unchanged = trusted and digest == local_hash
            if archive.exists() and digest != local_hash:
                backup = folder/'versoes_anteriores'/item['publicacao']/local_hash/archive.name
                backup.parent.mkdir(parents=True, exist_ok=True)
                if backup.exists() and sha256(backup) != local_hash:
                    raise ValueError('Conflito com original arquivado anteriormente.')
                if not backup.exists():
                    shutil.copy2(archive, backup)
            replace_file(partial, archive)
            record = {**previous, **item, **metadata, 'sha256': digest,
                'caminho_original': relative(archive), 'bytes': archive.stat().st_size,
                'data_download_utc': downloaded,
                'primeiro_download_utc': previous.get('primeiro_download_utc', downloaded)}
        else:
            record = {**previous, **item}
        record['ultima_verificacao_utc'] = checked
        record['resultado_verificacao'] = 'sem_alteracao' if unchanged else 'baixado'
        digest = record['sha256']
        if not extracted_ok(record, digest):
            target = folder/'extraidos'/item['publicacao']/archive.stem/digest[:16]
            record['extraidos'] = extract(archive, target)
            record['sha256_original_extraido'] = digest
            record['data_extracao_utc'] = now()
        print(f'{"Sem alteração" if unchanged else "Baixado"}: {item["nome_original"]} '
              f'({record["bytes"]:,} bytes; {len(record["extraidos"])} arquivos extraídos)',
              flush=True)
        return record
    finally:
        partial.unlink(missing_ok=True)


def main():
    folder = ROOT/DESTINATION
    folder.mkdir(parents=True, exist_ok=True)
    path = folder/'manifesto.json'
    manifest = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {
        'schema': 1, 'origem_indice': SOURCE, 'arquivos': {}, 'historico': []}
    items, end = discover()
    print(f'Fonte: {SOURCE}\nCobertura pelos nomes oficiais: 2002–{end}; '
          f'{len(items)} arquivos compactados. Destino: {DESTINATION.as_posix()}', flush=True)
    manifest['ultima_consulta_indice_utc'] = now()
    manifest['periodo_referencia_disponivel'] = {'inicio': 2002, 'fim': end}
    manifest['urls_selecionadas'] = [item['url'] for item in items]
    save_manifest(path, manifest)
    for item in items:
        previous = manifest['arquivos'].get(item['url'], {})
        record = sync(item, previous, folder)
        if previous and previous.get('sha256') != record['sha256']:
            archived = {**previous}
            archived['caminho_original'] = relative(folder/'versoes_anteriores'/
                item['publicacao']/previous['sha256']/item['nome_original'])
            manifest['historico'].append(archived)
        manifest['arquivos'][item['url']] = record
        save_manifest(path, manifest)
    manifest['ultima_execucao_concluida_utc'] = now()
    save_manifest(path, manifest)
    print('Concluído: originais e extrações íntegros; manifesto atualizado. '
          'Nenhuma tabela foi tratada ou analisada.', flush=True)


if __name__ == '__main__':
    main()
