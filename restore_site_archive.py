"""Independently verify or restore a local static-Site gzip pack, without HTTP."""

import argparse
from hashlib import sha1, sha256
import json
from pathlib import Path, PurePosixPath
import re
import zlib


HASH = re.compile(r'[a-f0-9]{64}')
MEDIA = {
    '.svg': 'image/svg+xml; charset=utf-8', '.pdf': 'application/pdf',
    '.zip': 'application/zip', '.gz': 'application/gzip', '.xz': 'application/x-xz',
    '.json': 'application/json; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
    '.css': 'text/css; charset=utf-8', '.html': 'text/html; charset=utf-8',
    '.woff': 'font/woff', '.woff2': 'font/woff2', '.png': 'image/png',
    '.htm': 'text/html; charset=utf-8', '.tar': 'application/x-tar',
    '.map': 'application/json; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8',
    '.cjs': 'text/javascript; charset=utf-8', '.xml': 'application/xml; charset=utf-8',
    '.csv': 'text/csv; charset=utf-8', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
    '.gif': 'image/gif', '.webp': 'image/webp', '.avif': 'image/avif',
    '.ico': 'image/x-icon', '.ttf': 'font/ttf', '.otf': 'font/otf',
    '.eot': 'application/vnd.ms-fontobject', '.wasm': 'application/wasm',
}
PLAIN_TEXT = {'.md', '.mmd', '.txt', '.ts', '.log', '.lock', '.py', '.swift',
              '.c', '.h', '.patch', '.yaml', '.yml'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'Duplicate JSON key: ' + key)
        result[key] = value
    return result


def load(path):
    def reject_constant(value):
        raise ValueError('Nonfinite JSON value: ' + value)
    return json.loads(path.read_text(), object_pairs_hook=no_duplicates, parse_constant=reject_constant)


def safe_relative(name):
    require(isinstance(name, str) and bool(name) and not name.startswith('/')
            and not any(part in ('', '.', '..') for part in name.split('/'))
            and '\\' not in name and not any(ord(char) < 32 for char in name)
            and not any(char in name for char in '?#%'), 'Unsafe file path: ' + repr(name))
    return PurePosixPath(name).as_posix()


def checked_file(root, relative):
    relative = safe_relative(relative)
    current = root
    for part in relative.split('/'):
        current = current / part
        require(not current.is_symlink(), 'Symlink in verified file path: ' + relative)
    require(current.is_file(), 'Missing file: ' + relative)
    return current


def integer(value, minimum=0):
    return type(value) is int and value >= minimum


def original_inventory(data, kind):
    require(isinstance(data, dict) and type(data.get('schemaVersion')) is int
            and data['schemaVersion'] == 1 and data.get('kind') == kind,
            'Invalid original inventory schema')
    require(isinstance(data.get('sourceSiteCommit'), str) and re.fullmatch('[a-f0-9]{40}', data['sourceSiteCommit'])
            and data.get('sourceDirectory') == 'dist'
            and all(isinstance(data.get(key), str) and HASH.fullmatch(data[key])
                    for key in ('sourceInventorySHA256', 'sourceInstallationSHA256')),
            'Invalid original inventory provenance')
    files = data.get('files')
    require(isinstance(files, dict) and files, 'Empty original inventory')
    require(integer(data.get('fileCount')) and data['fileCount'] == len(files), 'Original file count differs')
    total = 0
    for route, entry in files.items():
        require(isinstance(route, str) and route.startswith('/'), 'Invalid original route')
        safe_relative(route[1:])
        require(isinstance(entry, dict) and integer(entry.get('bytes'))
                and isinstance(entry.get('sha256'), str) and HASH.fullmatch(entry['sha256'])
                and isinstance(entry.get('gitBlobSHA1'), str) and re.fullmatch('[a-f0-9]{40}', entry['gitBlobSHA1']),
                'Invalid original byte identity')
        total += entry['bytes']
    require(integer(data.get('totalBytes')) and data['totalBytes'] == total, 'Original byte total differs')
    return files


def verify(archive, source=None, restore=None):
    archive = Path(archive).resolve()
    source = Path(source).resolve() if source else None
    restore = Path(restore).resolve() if restore else None
    if restore:
        require(not restore.exists(), 'The restoration destination already exists')
        require(restore != archive and not archive.is_relative_to(restore), 'Restoration would contain the archive')
        if source:
            require(restore != source and not restore.is_relative_to(source) and not source.is_relative_to(restore),
                    'Restoration and original source must be disjoint')
    manifest_path = checked_file(archive, 'manifest.json')
    original_path = checked_file(archive, 'original-files.json')
    history_path = checked_file(archive, 'original-history.json')
    manifest, original, history = map(load, (manifest_path, original_path, history_path))
    require(isinstance(manifest, dict) and set(manifest) == {'schemaVersion', 'baseURL', 'packs', 'routes'}
            and type(manifest['schemaVersion']) is int and manifest['schemaVersion'] == 1,
            'Invalid pack manifest schema')
    require(isinstance(manifest['baseURL'], str) and bool(manifest['baseURL']), 'Missing asset base URL')
    original_files = original_inventory(original, 'site-original-files')
    historical_files = original_inventory(history, 'site-original-history')
    for key in ('sourceSiteCommit', 'sourceDirectory', 'sourceInventorySHA256', 'sourceInstallationSHA256'):
        require(original.get(key) == history.get(key), 'Original manifest provenance differs')
    require(all(original_files.get(route) == entry for route, entry in historical_files.items()),
            'Historical inventory differs from original files')
    routes, packs = manifest['routes'], manifest['packs']
    require(isinstance(routes, dict) and set(routes) == set(original_files), 'Route set differs from original files')
    require(isinstance(packs, dict) and packs, 'Missing packs')
    ranges = {name: {} for name in packs}
    actual_packs = {path.relative_to(archive).as_posix() for path in (archive / 'archive').rglob('*') if path.is_file()}
    require(actual_packs == set(packs), 'Pack file set differs from manifest')
    paths = {}
    for name, identity in packs.items():
        require(re.fullmatch(r'archive/rc39/pack-\d{3,}\.bin', name) is not None, 'Unsafe pack name')
        require(isinstance(identity, dict) and set(identity) == {'bytes', 'sha256'}
                and integer(identity['bytes'], 1) and isinstance(identity['sha256'], str)
                and HASH.fullmatch(identity['sha256']), 'Invalid pack identity')
        paths[name] = checked_file(archive, name)
        data = paths[name].read_bytes()
        require(len(data) == identity['bytes'] and digest(data) == identity['sha256'], 'Pack bytes differ: ' + name)
    members = {}
    for route, entry in routes.items():
        require(isinstance(entry, dict) and set(entry) == {'p', 'o', 'c', 'n', 's', 't'}, 'Invalid route fields')
        require(isinstance(entry['p'], str) and entry['p'] in packs
                and integer(entry['o']) and integer(entry['c'], 1) and integer(entry['n']),
                'Invalid member bounds')
        require(isinstance(entry['s'], str) and HASH.fullmatch(entry['s']), 'Invalid decoded member hash')
        require(entry['o'] + entry['c'] <= packs[entry['p']]['bytes'], 'Member range exceeds pack')
        require(entry['n'] == original_files[route]['bytes'] and entry['s'] == original_files[route]['sha256'],
                'Route identity differs from the original file')
        require(isinstance(entry['t'], str) and re.fullmatch(r'[a-z0-9.+-]+/[a-z0-9.+-]+(?:; charset=utf-8)?', entry['t']),
                'Invalid MIME type')
        path = PurePosixPath(route)
        plain = path.suffix.lower() in PLAIN_TEXT or path.name in {'LICENSE', 'NOTICE', 'COPYING', 'README', 'CHANGELOG'} \
            or path.name.endswith(('--LICENSE', '--license', '--LICENSE-MPL', '--src--license_header'))
        expected_mime = 'text/plain; charset=utf-8' if plain else MEDIA.get(path.suffix.lower(), 'application/octet-stream')
        require(entry['t'] == expected_mime, 'Media type changed: ' + route)
        member = (entry['p'], entry['o'], entry['c'], entry['n'], entry['s'])
        require(entry['s'] not in members or members[entry['s']] == member, 'Identical originals were stored inconsistently')
        members[entry['s']] = member
        previous = ranges[entry['p']].get(entry['o'])
        require(previous is None or previous == member, 'Conflicting range ownership')
        ranges[entry['p']][entry['o']] = member
    for name, entries in ranges.items():
        offset = 0
        for start, member in sorted(entries.items()):
            require(start == offset, 'Overlapping members or unused bytes in pack: ' + name)
            offset += member[2]
        require(offset == packs[name]['bytes'], 'Unreferenced trailing bytes in pack: ' + name)
    if source:
        source_names = set()
        for path in source.rglob('*'):
            require(not path.is_symlink(), 'Symlink in original source')
            if path.is_file():
                source_names.add('/' + path.relative_to(source).as_posix())
        require(source_names == set(original_files), 'Source route set changed')
    if restore:
        restore.mkdir(parents=True)
    recovered_bytes = 0
    for route, entry in sorted(routes.items()):
        with paths[entry['p']].open('rb') as stream:
            stream.seek(entry['o'])
            compressed = stream.read(entry['c'])
        decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
        try:
            raw = decoder.decompress(compressed, entry['n'] + 1)
        except zlib.error as error:
            raise ValueError('Invalid gzip member: ' + route) from error
        require(decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail
                and len(raw) == entry['n'] and digest(raw) == entry['s'], 'Decoded bytes differ: ' + route)
        require(sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
                == original_files[route]['gitBlobSHA1'], 'Original Git blob identity differs: ' + route)
        if source:
            require(checked_file(source, route[1:]).read_bytes() == raw, 'Recovered bytes differ from the source: ' + route)
        if restore:
            target = restore / route[1:]
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open('xb') as stream:
                stream.write(raw)
            require(target.read_bytes() == raw, 'Restored file failed readback: ' + route)
        recovered_bytes += len(raw)
    if restore:
        names = {'/' + path.relative_to(restore).as_posix() for path in restore.rglob('*') if path.is_file()}
        require(names == set(original_files), 'Restored tree has an incorrect file set')
    return {'schemaVersion': 1, 'kind': 'site-gzip-pack-restoration', 'passed': True,
            'validatorSHA256': digest(Path(__file__).read_bytes()), 'manifestSHA256': digest(manifest_path.read_bytes()),
            'originalFilesSHA256': digest(original_path.read_bytes()), 'originalHistorySHA256': digest(history_path.read_bytes()),
            'sourceSiteCommit': original['sourceSiteCommit'], 'verifiedRoutes': len(routes),
            'verifiedHistoricalRoutes': len(historical_files), 'uniqueMembers': len(members),
            'decodedBytes': recovered_bytes, 'packCount': len(packs),
            'packedBytes': sum(identity['bytes'] for identity in packs.values()),
            'sourceCompared': bool(source), 'restoredFilesReadBack': len(routes) if restore else 0,
            'routeSetExact': True, 'packSetExact': True, 'packCoverageExact': True,
            'httpVerified': False, 'baseURL': manifest['baseURL']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--restore', type=Path)
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    result = verify(args.archive, args.source, args.restore)
    encoded = json.dumps(result, indent=2) + '\n'
    if args.receipt:
        require(not args.receipt.exists(), 'An existing restoration receipt must never be overwritten')
        args.receipt.write_text(encoded)
    print(encoded, end='')


if __name__ == '__main__':
    main()
