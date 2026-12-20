#!/usr/bin/env python3
# FF KARAOKE - lê os ficheiros do seu bucket Backblaze e cria o disponiveis.json
# Corra no SEU computador. As chaves ficam só na memória deste programa (nunca são gravadas nem enviadas a ninguém).
import base64, getpass, hashlib, json, os, re, sys, urllib.request, urllib.parse

# Endereço do acelerador Cloudflare (Worker). Deixe vazio para usar o Backblaze directo.
# Exemplo: BASE_CLOUDFLARE = 'https://ffk-musicas.O-SEU-NOME.workers.dev/'
BASE_CLOUDFLARE = 'https://ffk-musicas.ffkaraokee.workers.dev/'

API = os.environ.get('FFK_B2_API', 'https://api.backblazeb2.com')
BUCKET = 'ffkaraoke-musicas-2026'
SAIDA = 'disponiveis.json'
EXT = ('.mp4', '.webm', '.mkv', '.mov', '.m4v')

def pede(url, dados=None, cab=None):
    r = urllib.request.Request(url, data=(json.dumps(dados).encode() if dados is not None else None), headers=cab or {})
    with urllib.request.urlopen(r, timeout=60) as f:
        return json.load(f)

def limpa(nome):
    n = os.path.splitext(nome.split('/')[-1])[0]
    n = re.sub(r'[\(\[]\s*(official|oficial)?[^)\]]*karaok[^)\]]*[\)\]]', ' ', n, flags=re.I)
    n = re.sub(r'[-–—_ ]*\b(karaok[eê]?|instrumental|playback|com letra|lyrics?)\b\.?', ' ', n, flags=re.I)
    return re.sub(r'\s+', ' ', n).strip(' -–—_')

def titulo_cantor(nome):
    n = limpa(nome)
    p = [x.strip() for x in re.split(r'\s+[-–—]\s+', n) if x.strip()]
    if len(p) >= 2:
        return p[1], p[0]          # "Cantor - Título"  ->  título, cantor
    return (p[0] if p else nome), ''

def main():
    print('FF KARAOKE · Actualizar a lista de músicas da nuvem')
    kid = os.environ.get('B2_KEY_ID') or input('keyID do Backblaze: ').strip()
    app = os.environ.get('B2_APP_KEY') or getpass.getpass('applicationKey (não aparece ao escrever): ').strip()
    tok = base64.b64encode((kid + ':' + app).encode()).decode()
    a = pede(API + '/b2api/v2/b2_authorize_account', cab={'Authorization': 'Basic ' + tok})
    perm = a.get('allowed', {})
    bid = perm.get('bucketId')
    nome_b = perm.get('bucketName') or BUCKET
    if not bid:
        lb = pede(a['apiUrl'] + '/b2api/v2/b2_list_buckets', {'accountId': a['accountId'], 'bucketName': BUCKET}, {'Authorization': a['authorizationToken']})
        bid = lb['buckets'][0]['bucketId']
    base = a['downloadUrl'].rstrip('/') + '/file/' + nome_b + '/'
    if BASE_CLOUDFLARE.strip():
        base = BASE_CLOUDFLARE.strip().rstrip('/') + '/'
    antigos, so_u = {}, []
    if os.path.exists(SAIDA):
        try:
            for m in json.load(open(SAIDA, encoding='utf-8')).get('musicas', []):
                if m.get('f'): antigos[m['f']] = m
                elif m.get('u'): so_u.append(m)   # músicas com link próprio (ex.: GitHub): nunca apagar
        except Exception:
            pass
    ficheiros, inicio, fora = [], None, {}
    while True:
        corpo = {'bucketId': bid, 'maxFileCount': 1000}
        if inicio: corpo['startFileName'] = inicio
        r = pede(a['apiUrl'] + '/b2api/v2/b2_list_file_names', corpo, {'Authorization': a['authorizationToken']})
        for f in r['files']:
            n = f['fileName']
            if n.lower().endswith(EXT): ficheiros.append(n)
            else: fora[os.path.splitext(n)[1].lower() or '(sem extensão)'] = fora.get(os.path.splitext(n)[1].lower() or '(sem extensão)', 0) + 1
        inicio = r.get('nextFileName')
        if not inicio: break
    if not ficheiros and antigos:
        print('AVISO: o Backblaze devolveu 0 ficheiros de vídeo. Lista antiga mantida, nada foi apagado.'); sys.exit(1)
    musicas = []
    for f in sorted(ficheiros, key=str.lower):
        if f in antigos:
            musicas.append(antigos[f]); continue
        t, c = titulo_cantor(f)
        musicas.append({'k': 'b' + hashlib.sha1(f.encode('utf-8')).hexdigest()[:8], 'f': f, 't': t, 'a': c})
    vistas = set(m['k'] for m in musicas)
    musicas += [m for m in so_u if m.get('k') not in vistas]
    json.dump({'base': base, 'musicas': musicas}, open(SAIDA, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if fora: print('\nFicheiros NÃO incluídos (não são vídeo): ' + ', '.join('%s=%d' % (k, v) for k, v in sorted(fora.items(), key=lambda x: -x[1])))
    print('\nPronto: %d músicas escritas em %s' % (len(musicas), SAIDA))
    print('Abra o ficheiro e corrija os títulos/cantores que ficaram trocados (campos "t" e "a").')
    print('Depois carregue o %s na raiz do repositório ffk-musicas (Upload files).' % SAIDA)

if __name__ == '__main__':
    try:
        main()
    except urllib.error.HTTPError as e:
        print('Erro do Backblaze:', e.code, e.read().decode()[:300]); sys.exit(1)
