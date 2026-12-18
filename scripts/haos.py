#!/usr/bin/env python3
"""HAOS maintenance CLI (Gemini independent workspace). Standard library + system curl; no ESPHome dependency."""
import argparse
import base64
import datetime as dt
import difflib
import hashlib
import json
import os
import socket
import struct
from pathlib import Path, PurePosixPath
import subprocess
import sys
import urllib.parse

ROOT = Path(__file__).resolve().parents[1]

def stamp():
    return dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')

def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not isinstance(data, bytes):
        data = json.dumps(data, ensure_ascii=False, indent=2).encode()
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(data)

class Client:
    def __init__(self):
        self.settings = json.loads((ROOT / '.private/access.json').read_text())
        self.base = self.settings['url'].rstrip('/')
        self.ingress = None

    def request(self, path, method='GET', data=None, headers=None):
        if not path.startswith('/') or path.startswith('//'):
            raise ValueError('Expected a local API path')
        config = ['url = ' + json.dumps(self.base + path),
                  'request = ' + json.dumps(method), 'silent', 'show-error',
                  'connect-timeout = 5', 'max-time = 90', 'noproxy = "*"',
                  'header = ' + json.dumps('Authorization: Bearer ' + self.settings['token'])]
        for key, value in (headers or {}).items():
            config.append('header = ' + json.dumps(key + ': ' + value))
        if data is not None:
            config.append('data-binary = ' + json.dumps(data.decode('utf-8')))
        result = subprocess.run(['/usr/bin/curl', '--config', '-', '--write-out', '\n%{http_code}'],
                                input=('\n'.join(config) + '\n').encode(), capture_output=True)
        if result.returncode:
            raise RuntimeError('Transport error (curl %s)' % result.returncode)
        body, code = result.stdout.rsplit(b'\n', 1)
        if not 200 <= int(code) < 300:
            raise RuntimeError('HA HTTP %s' % code.decode())
        return body

    def api(self, path, method='GET', data=None):
        return json.loads(self.request('/api/' + path, method,
                          None if data is None else json.dumps(data).encode(),
                          {'Content-Type':'application/json'}))

    def supervisor(self, path, method='GET', data=None):
        command = {'type':'supervisor/api', 'endpoint':path, 'method':method.lower()}
        if data:
            command['data'] = data
        return self.ws(command)

    def ws(self, command):
        """One native WS command, using macOS nc for working LAN routing."""
        url = urllib.parse.urlsplit(self.base)
        if url.scheme != 'http' or url.hostname != '192.168.5.37':
            raise ValueError('WebSocket transport configured for local HA endpoint only')
        local, peer = socket.socketpair()
        local.settimeout(90)
        process = subprocess.Popen(['/usr/bin/nc','-G','5',url.hostname,str(url.port or 80)],
                                   stdin=peer, stdout=peer, stderr=subprocess.DEVNULL)
        peer.close()
        stream = local.makefile('rb')
        def exact(size):
            raw = stream.read(size)
            if len(raw) != size:
                raise RuntimeError('WebSocket connection closed')
            return raw
        def send(payload, opcode=1):
            mask = os.urandom(4)
            n = len(payload)
            header = bytes([0x80 | opcode])
            header += bytes([0x80 | n]) if n < 126 else (b'\xfe' + struct.pack('!H',n) if n < 65536 else b'\xff' + struct.pack('!Q',n))
            local.sendall(header + mask + bytes(v ^ mask[k % 4] for k,v in enumerate(payload)))
        def receive():
            chunks = []
            while True:
                first, second = exact(2)
                length = second & 127
                if length == 126: length = struct.unpack('!H',exact(2))[0]
                elif length == 127: length = struct.unpack('!Q',exact(8))[0]
                if length > 32000000:
                    raise RuntimeError('WebSocket frame too large')
                mask = exact(4) if second & 128 else None
                payload = exact(length)
                if mask: payload = bytes(v ^ mask[k % 4] for k,v in enumerate(payload))
                opcode = first & 15
                if opcode == 8: raise RuntimeError('WebSocket server closed connection')
                if opcode == 9:
                    send(payload,10)
                    continue
                if opcode == 10: continue
                chunks.append(payload)
                if sum(map(len,chunks)) > 32000000: raise RuntimeError('WebSocket message too large')
                if first & 128: return json.loads(b''.join(chunks))
        try:
            key = base64.b64encode(os.urandom(16)).decode()
            local.sendall(('GET /api/websocket HTTP/1.1\r\nHost: ' + url.netloc +
                          '\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: ' + key + '\r\n\r\n').encode())
            response = stream.readline(4096)
            if b' 101 ' not in response: raise RuntimeError('WebSocket handshake failed')
            headers = {}
            for _ in range(100):
                line = stream.readline(4096)
                if line == b'\r\n': break
                if not line: raise RuntimeError('WebSocket headers incomplete')
                k,v = line.decode().split(':',1)
                headers[k.lower()] = v.strip()
            expected = base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
            if headers.get('sec-websocket-accept') != expected: raise RuntimeError('WebSocket accept mismatch')
            if receive().get('type') != 'auth_required': raise RuntimeError('Unexpected HA authentication state')
            send(json.dumps({'type':'auth','access_token':self.settings['token']}).encode())
            if receive().get('type') != 'auth_ok': raise RuntimeError('HA authentication failed')
            send(json.dumps(dict(command,id=1)).encode())
            while True:
                value = receive()
                if value.get('id') == 1:
                    if not value.get('success'):
                        code = str((value.get('error') or {}).get('code','unknown'))
                        if not code.replace('_','').isalnum(): code = 'unknown'
                        raise RuntimeError('Native HA command failed (' + code + ')')
                    return value['result']
        finally:
            stream.close()
            local.close()
            if process.poll() is None: process.terminate()
            process.wait(timeout=5)

    def editor(self, path):
        if self.ingress is None:
            info = self.supervisor('/addons/core_configurator/info')
            session = self.supervisor('/ingress/session', 'POST', {})
            self.ingress = (info['ingress_url'].rstrip('/'), session['session'])
        return self.request(self.ingress[0] + '/' + path,
                            headers={'Cookie':'ingress_session=' + self.ingress[1]})

    def read(self, path):
        validate_path(path)
        return self.editor('api/file?' + urllib.parse.urlencode({'filename':path}))

def validate_path(path):
    p = PurePosixPath(path)
    if not path.startswith('/homeassistant/') or '..' in p.parts:
        raise ValueError('Expected an absolute /homeassistant/ path without ..')

def json_object(value):
    if value == '-':
        value = sys.stdin.read()
    elif value.startswith('@'):
        value = Path(value[1:]).read_text()
    parsed = json.loads(value)
    if not isinstance(parsed, dict):
        raise ValueError('Expected a JSON object')
    return parsed

def service_command(domain, service, data):
    return {'type':'call_service', 'domain':domain, 'service':service, 'service_data':data}

def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(',',':'))

def lookup(value, path):
    for key in path.split('.') if path else []:
        if isinstance(value, dict):
            value = value.get(key)
        elif isinstance(value, list) and key.isdigit() and int(key) < len(value):
            value = value[int(key)]
        else:
            return None
    return value

def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError('Expected a positive integer')
    return number

def nonnegative(value):
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError('Expected a nonnegative integer')
    return number

def char_budget(value):
    number = int(value)
    if number < 256:
        raise argparse.ArgumentTypeError('Minimum output budget is 256 characters')
    return number

def emit(data, args, target=None, fields=None, rows=None):
    if args.output == 'file':
        print(target if target else compact(data))
        return
    result = {}
    if target:
        result['file'] = str(target.relative_to(ROOT))
    selected = lookup(data, args.select) if args.select else data
    columns = args.fields.split(',') if args.fields else fields
    if args.fields and isinstance(selected, dict):
        selected = {k:lookup(selected,k) for k in columns}
    if rows is not None and not args.select:
        selected = rows
    if args.output == 'full':
        if args.fields and isinstance(selected,list):
            selected = [{k:lookup(row,k) for k in columns} for row in selected]
        print(compact(selected))
        return
    if isinstance(selected, list):
        result.update(n=len(selected), offset=args.offset)
        page = selected[args.offset:args.offset + args.limit]
        if columns:
            result['cols'] = columns
            page = [[lookup(row,k) for k in columns] for row in page]
        result['rows'] = page
        result['more'] = max(0, len(selected) - args.offset - len(page))
    elif isinstance(selected, dict) and not args.fields:
        result['keys'] = list(selected)
    else:
        result['data'] = selected
    clipped = False
    def shorten(value):
        nonlocal clipped
        if isinstance(value, str) and len(value) > 160:
            clipped = True
            return value[:157] + '...'
        if isinstance(value, list):
            if len(value) > 20: clipped = True
            return [shorten(x) for x in value[:20]]
        if isinstance(value, dict):
            if len(value) > 20: clipped = True
            return {k:shorten(v) for k,v in list(value.items())[:20]}
        return value
    if 'rows' in result:
        result['rows'] = [[shorten(cell) for cell in row] if isinstance(row,list)
                          else shorten(row) for row in result['rows']]
    for key in ('keys','data'):
        if key in result: result[key] = shorten(result[key])
    if clipped: result['clipped'] = True
    budget = args.max_chars
    while len(compact(result)) > budget and result.get('rows'):
        result['rows'].pop()
        result['more'] += 1
        result['clipped'] = True
    if len(compact(result)) > budget:
        result = {k:v for k,v in result.items() if k in ('file','n','offset','more')}
        result['clipped'] = True
    print(compact(result))

def receipt(data,args,path):
    print(path if args.output == 'file' else compact(data))

def status(client):
    config = client.api('config')
    sup = client.supervisor('/supervisor/info')
    addons = client.supervisor('/addons')['addons']
    states = client.api('states')
    return {'at':dt.datetime.now(dt.timezone.utc).isoformat(),
            'version':config['version'], 'state':config['state'],
            'supervisor_healthy':sup['healthy'],
            'running_addons':[a['slug'] for a in addons if a['state']=='started'],
            'unavailable_automations':[s['entity_id'] for s in states
                if s['entity_id'].startswith('automation.') and s['state']=='unavailable']}

def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    output = argparse.ArgumentParser(add_help=False)
    output.add_argument('--output', choices=['compact','file','full'], default='compact')
    output.add_argument('--fields', help='Comma-separated dotted field paths')
    output.add_argument('--select', help='Dotted path into the saved JSON')
    output.add_argument('--limit', type=positive, default=10)
    output.add_argument('--offset', type=nonnegative, default=0)
    output.add_argument('--max-chars', type=char_budget, default=1800)
    sub = parser.add_subparsers(dest='command', required=True)
    add_parser = sub.add_parser
    def command_parser(*a, **kw):
        return add_parser(*a, parents=[output], **kw)
    sub.add_parser = command_parser
    sub.add_parser('status', help='Safe health summary')
    states = sub.add_parser('states', help='Save states privately; optionally filter entity IDs')
    states.add_argument('entity', nargs='?', help='Exact entity ID: one native REST query')
    states.add_argument('--match', default='')
    states.add_argument('--domain', default='', help='Exact entity domain')
    states.add_argument('--search', default='', help='Case-insensitive entity ID or friendly name search')
    services = sub.add_parser('services', help='Save available service descriptions privately')
    services.add_argument('action', nargs='?', default='list', help='list, domain or domain.service')
    services.add_argument('--domain', default='')
    services.add_argument('--search', default='')
    sub.add_parser('dashboards', help='Save registered Lovelace dashboards privately')
    lovelace = sub.add_parser('lovelace', help='Save a Lovelace dashboard configuration privately')
    lovelace.add_argument('url_path', nargs='?', help='Omit for the default dashboard')
    service = sub.add_parser('service', help='Execute a service for an authorized task; may actuate devices')
    service.add_argument('domain')
    service.add_argument('service')
    service.add_argument('data', nargs='?', default='{}', help='JSON object, @file or - for stdin')
    raw = sub.add_parser('raw', help='Execute a native WebSocket command; may mutate HA')
    raw.add_argument('payload', help='JSON object, @file or - for stdin')
    sub.add_parser('logs', help='Save native system log entries privately')
    sub.add_parser('check', help='Native configuration validation; no reload')
    listing = sub.add_parser('list', help='List configuration directory names')
    listing.add_argument('remote')
    read = sub.add_parser('read', help='Save a remote configuration file privately')
    read.add_argument('remote')
    backup = sub.add_parser('backup', help='Snapshot root config, automations, and health')
    plan = sub.add_parser('plan', help='Prepare original/candidate/diff locally; no deployment')
    plan.add_argument('remote')
    plan.add_argument('candidate', type=Path)
    verify = sub.add_parser('verify-plan', help='Detect remote or local changes since a plan was prepared')
    verify.add_argument('directory', type=Path)
    show = sub.add_parser('show', help='Inspect saved JSON locally without querying HA')
    show.add_argument('path', type=Path)
    args = parser.parse_args()
    if args.command == 'show':
        path = args.path.resolve()
        if ROOT not in path.parents:
            raise ValueError('Saved JSON must be inside the HAOS workspace')
        fields = ['entity_id','state'] if path.name == 'states.private.json' else None
        emit(json.loads(path.read_text()), args, path, fields)
        return 0
    client = Client()
    if args.command == 'status':
        data = status(client)
        target = ROOT / 'backups' / stamp() / 'status.private.json'
        save(target, data)
        summary = {k:data[k] for k in ('version','state','supervisor_healthy')}
        summary['running_addons'] = len(data['running_addons'])
        summary['unavailable_automations'] = data['unavailable_automations']
        if args.output == 'compact' and not args.fields and not args.select:
            args.fields = ','.join(summary)
            emit(summary,args,target)
        else:
            emit(data,args,target)
    elif args.command in ('services','dashboards','lovelace','service','raw'):
        if args.command == 'services':
            command = {'type':'get_services'}
        elif args.command == 'dashboards':
            command = {'type':'lovelace/dashboards/list'}
        elif args.command == 'lovelace':
            command = {'type':'lovelace/config'}
            if args.url_path:
                command['url_path'] = args.url_path
        elif args.command == 'service':
            command = service_command(args.domain, args.service, json_object(args.data))
        else:
            command = json_object(args.payload)
            if not isinstance(command.get('type'), str) or not command['type']:
                raise ValueError('WebSocket command requires a type')
        target = ROOT / 'backups' / stamp() / (args.command + '.private.json')
        target.parent.mkdir(parents=True, mode=0o700)
        if args.command in ('service','raw'):
            save(target.parent / 'request.private.json', command)
        data = client.ws(command)
        save(target, data)
        rows = None
        fields = None
        if args.command == 'services':
            rows = []
            for domain, services in data.items():
                for name, metadata in services.items():
                    key = domain + '.' + name
                    if args.action != 'list' and args.action not in (domain,key): continue
                    if args.domain and domain != args.domain: continue
                    if args.search.casefold() not in key.casefold(): continue
                    rows.append({'service':key,'fields':list(metadata.get('fields',{})), 'schema':metadata})
            fields = ['service','fields']
        elif args.command == 'dashboards':
            fields = ['url_path','title','mode']
        emit(data,args,target,fields,rows)
    elif args.command == 'check':
        value = client.api('config/core/check_config', 'POST', {})
        target = ROOT / 'backups' / stamp() / 'config-check.private.json'
        save(target, value)
        if not args.fields and args.output == 'compact': args.fields = 'result'
        emit(value,args,target)
        if value.get('result') != 'valid':
            return 1
    elif args.command == 'list':
        validate_path(args.remote.rstrip('/') + '/')
        value = json.loads(client.editor('api/listdir?' + urllib.parse.urlencode({'path':args.remote})))
        if value.get('error'):
            raise RuntimeError('File editor listing failed')
        target = ROOT / 'backups' / stamp() / 'listing.private.json'
        save(target,value)
        emit(value,args,target,['name','type'],value.get('content',[]))
    elif args.command in ('read', 'states', 'logs'):
        target = ROOT / 'backups' / stamp()
        if args.command == 'read':
            target /= PurePosixPath(args.remote).name
            data = client.read(args.remote)
        elif args.command == 'states':
            target /= 'states.private.json'
            states = [client.api('states/' + urllib.parse.quote(args.entity,safe=''))] if args.entity else client.api('states')
            data = [s for s in states
                    if args.match in s['entity_id']
                    and (not args.domain or s['entity_id'].split('.',1)[0] == args.domain)
                    and (not args.search or args.search.casefold() in
                         (s['entity_id'] + ' ' + str(s.get('attributes',{}).get('friendly_name',''))).casefold())]
        else:
            target /= 'system-log.private.json'
            data = client.ws({'type':'system_log/list'})
        save(target, data)
        if args.command == 'read':
            receipt({'file':str(target.relative_to(ROOT)),'bytes':len(data)},args,target)
        else:
            fields = ['entity_id','state'] if args.command == 'states' else ['level','name','message','count']
            emit(data,args,target,fields)
    elif args.command == 'backup':
        target = ROOT / 'backups' / stamp()
        manifest = []
        for remote in ['/homeassistant/configuration.yaml', '/homeassistant/automations.yaml']:
            try:
                raw = client.read(remote)
                local = target / remote.removeprefix('/homeassistant/')
                save(local, raw)
                manifest.append({'remote':remote,'local':str(local.relative_to(target)),
                                 'sha256':hashlib.sha256(raw).hexdigest()})
            except Exception:
                pass
        save(target / 'health.json', status(client))
        save(target / 'manifest.json', {'kind':'configuration-file-snapshot', 'files':manifest})
        receipt({'file':str(target.relative_to(ROOT)),'files':len(manifest)},args,target)
    elif args.command == 'plan':
        original = client.read(args.remote)
        candidate = args.candidate.read_bytes()
        target = ROOT / 'plans' / stamp()
        save(target / 'original.yaml', original)
        save(target / 'candidate.yaml', candidate)
        diff = ''.join(difflib.unified_diff(original.decode().splitlines(True),
                        candidate.decode().splitlines(True), fromfile=args.remote, tofile='candidate'))
        save(target / 'review.diff', diff.encode())
        save(target / 'plan.json', {'remote':args.remote,'original_sha256':hashlib.sha256(original).hexdigest(),
             'candidate_sha256':hashlib.sha256(candidate).hexdigest(), 'deployed':False})
        receipt({'plan':str(target.relative_to(ROOT)),'changed':original != candidate},args,target)
    elif args.command == 'verify-plan':
        value = json.loads((args.directory / 'plan.json').read_text())
        original = (args.directory / 'original.yaml').read_bytes()
        candidate = (args.directory / 'candidate.yaml').read_bytes()
        if hashlib.sha256(original).hexdigest() != value['original_sha256']:
            raise RuntimeError('Plan original was changed')
        if hashlib.sha256(candidate).hexdigest() != value['candidate_sha256']:
            raise RuntimeError('Plan candidate was changed; prepare a new plan')
        if client.read(value['remote']) != original:
            raise RuntimeError('Live file changed; prepare a new plan')
        receipt({'ok':True,'deployed':False},args,args.directory.resolve())
    return 0

if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        print('HAOS: operation failed (%s): %s' % (type(exc).__name__,
              str(exc) if isinstance(exc, (RuntimeError, ValueError)) and not isinstance(exc, json.JSONDecodeError)
              else 'see local configuration / access'), file=sys.stderr)
        sys.exit(1)
