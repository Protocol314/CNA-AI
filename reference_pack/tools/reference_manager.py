#!/usr/bin/env python3
"""CNA-AI reference acquisition helper; stdlib only, optional pdfinfo on PATH."""
from pathlib import Path
import argparse, datetime, hashlib, json, re, shutil, subprocess, sys, tempfile
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / 'manifest' / 'sources.json'
LOCAL = ROOT / '.local'
ORIGINALS = LOCAL / 'originals'
ALLOWED_HOSTS = {'www.spigames.net', 'spigames.net', 'archive.org'}
MAX_BYTES = 512 * 1024 * 1024

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def path_for(source):
    path = (ORIGINALS / source['local_path']).resolve()
    if not path.is_relative_to(ORIGINALS.resolve()) or path.suffix.lower() != '.pdf':
        raise ValueError('Unsafe destination')
    return path

def inspect(path, expected=None):
    if not path.is_file():
        return {'status': 'NOT_ACQUIRED'}
    h = hashlib.sha256()
    size = path.stat().st_size
    with path.open('rb') as f:
        head = f.read(1024)
        f.seek(max(0, size-8192))
        tail = f.read()
        f.seek(0)
        for block in iter(lambda: f.read(1024*1024), b''):
            h.update(block)
    result = {'status': 'FILE_PRESENT', 'size_bytes': size, 'sha256': h.hexdigest(),
              'expected_pages': expected, 'pages': None, 'page_check': 'NOT_CHECKED',
              'content_review': 'PENDING', 'rights_review': 'PENDING'}
    if not head.startswith(b'%PDF-') or b'%%EOF' not in tail:
        result.update(status='INVALID_PDF', page_check='NOT_CHECKED')
        return result
    if shutil.which('pdfinfo'):
        try:
            run = subprocess.run(['pdfinfo', str(path)], capture_output=True, text=True, errors='replace', timeout=30, check=False)
            m = re.search(r'^Pages:\s+(\d+)\s*$', run.stdout, re.M)
            if run.returncode or not m:
                result.update(status='PDFINFO_FAILED', page_check='FAILED')
            else:
                n = int(m.group(1)); result['pages'] = n
                result['page_check'] = 'NO_EXPECTED_COUNT' if expected is None else ('MATCH' if n == expected else 'MISMATCH')
                if expected is not None and n != expected:
                    result['status'] = 'PAGE_COUNT_MISMATCH'
        except (OSError, subprocess.TimeoutExpired) as e:
            result.update(status='PDFINFO_FAILED', page_check='FAILED', error=str(e))
    return result

def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as f:
        json.dump(data, f, ensure_ascii=False, indent=2); f.write('\n'); temp = Path(f.name)
    temp.replace(path)

def fetch(source, timeout):
    path = path_for(source)
    if path.exists():
        return {'status': 'EXISTING_NOT_OVERWRITTEN'}
    url = source['url']; parts = urlsplit(url)
    if parts.scheme != 'https' or parts.hostname not in ALLOWED_HOSTS:
        raise ValueError('Unapproved source URL')
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        request = Request(url, headers={'User-Agent': 'CNA-AI-Reference-Manager/0.1 (local reference collection)'})
        with urlopen(request, timeout=timeout) as response:
            # Internet Archive may redirect to an archive.org download server.
            final = urlsplit(response.geturl())
            if final.scheme != 'https' or not (final.hostname in ALLOWED_HOSTS or (parts.hostname == 'archive.org' and final.hostname and final.hostname.endswith('.archive.org'))):
                raise ValueError('Unexpected redirect; use browser/manual review')
            if response.headers.get('Content-Length') and int(response.headers['Content-Length']) > MAX_BYTES:
                raise ValueError('Download exceeds size limit; review manually')
            total = 0
            with tempfile.NamedTemporaryFile('wb', dir=path.parent, suffix='.part', delete=False) as f:
                temp = Path(f.name)
                while True:
                    block = response.read(1024*1024)
                    if not block: break
                    total += len(block)
                    if total > MAX_BYTES: raise ValueError('Download exceeds size limit')
                    f.write(block)
            declared = response.headers.get('Content-Length')
            if declared and total != int(declared):
                raise ValueError('Incomplete download')
        checked = inspect(temp, source.get('pages_expected'))
        if checked['status'] != 'FILE_PRESENT':
            raise ValueError(f"Rejected: {checked['status']}; verify source manually")
        # Atomic no-overwrite publish; never replace a previously acquired original.
        import os
        os.link(temp, path)
        return {'status': 'DOWNLOADED', 'sha256': checked['sha256'], 'size_bytes': checked['size_bytes'], 'resolved_url': response.geturl()}
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('plan','audit','fetch'))
    parser.add_argument('--group', choices=('core','alternate','history','all'))
    parser.add_argument('--id', action='append', default=[])
    parser.add_argument('--ack-rights', action='store_true', help='Confirm authorized access/use of selected files; does not grant rights.')
    parser.add_argument('--timeout', type=int, default=45)
    args = parser.parse_args()
    sources = json.loads(CATALOG.read_text(encoding='utf-8'))['sources']
    ids = {s['id'] for s in sources}
    if set(args.id)-ids: parser.error('Unknown source ID: '+', '.join(sorted(set(args.id)-ids)))
    if args.group and args.id: parser.error('Choose --group or --id, not both.')
    if args.timeout <= 0: parser.error('--timeout must be positive')
    group = args.group or ('core' if args.command == 'fetch' and not args.id else 'all')
    selected = [s for s in sources if (s['id'] in args.id if args.id else group == 'all' or s['group'] == group)]
    if args.command == 'plan':
        for s in selected:
            print(f"{s['id']:23} {s['web_status']:14} {s['url']} -> {s['local_path']}")
        print(f'{len(selected)} source entries; links are not proof of local acquisition.')
        return 0
    if args.command == 'fetch' and not args.ack_rights:
        parser.error('Fetch requires --ack-rights after verifying authorized access/use. No access controls are bypassed.')
    fetch_results = []
    if args.command == 'fetch':
        for s in selected:
            try: result = fetch(s, args.timeout)
            except Exception as e: result = {'status':'FAILED', 'error': str(e)}
            record = {'id':s['id'], 'url':s['url'], **result}; fetch_results.append(record)
            print(s['id'], result['status'], result.get('error',''), flush=True)
        write_json(LOCAL/'fetch_report.json', {'at':now(), 'results':fetch_results})
    audits = []
    for s in sources:
        result = inspect(path_for(s), s.get('pages_expected'))
        audits.append({'id':s['id'], 'url':s['url'], 'local_path':s['local_path'], **result})
        print(f"{s['id']:23} {result['status']}")
    write_json(LOCAL/'audit.json', {'at':now(), 'records':audits, 'notice':'No document edition or rights review implied by FILE_PRESENT.'})
    print('Audit:', LOCAL/'audit.json')
    chosen = {s['id'] for s in selected}
    bad = [a for a in audits if a['id'] in chosen and a['status'] != 'FILE_PRESENT']
    print(f'{len(bad)} of {len(selected)} selected files missing or failed checks.')
    return int(bool(bad))

if __name__ == '__main__':
    sys.exit(main())
