# 유튜브 새 영상을 분류해서 두 곳에 반영한다 (.github/workflows/rafa-videos-sync.yml 이 매시간 실행).
#  1) 동기연 영상 → youtube/index.html (한눈에 살펴보는 동기연) 의 D.videos 에 분류(cats)를 붙여 더한다.
#     @rafa0191 에서 제목에 '동기연'·'동탄기독교연합회'가 들어간 영상, 그리고 @dtcu0191(동기연티비) 의 모든 영상.
#  2) @rafa0191 의 최근 영상 → rapa/videos.json. 라파올(rapa/)이 읽어서 '최근 영상' 칸에 라파올 분류와 함께 보여 준다.
import json, re, sys, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

UA = {'User-Agent': 'Mozilla/5.0', 'Accept-Language': 'ko'}
NS = {'a': 'http://www.w3.org/2005/Atom', 'yt': 'http://www.youtube.com/xml/schemas/2015',
      'm': 'http://search.yahoo.com/mrss/'}
KST = timezone(timedelta(hours=9))
DGY_PAGE, DGY_SW = 'youtube/index.html', 'youtube/sw.js'
RAPA_JSON = 'rapa/videos.json'
DGY_WORDS = re.compile('동기연|동탄기독교연합회|동단기독교연합회')

# 동기연 대시보드 분류 (D.cats 의 키). 위에서부터 먼저 맞는 것이 대표 분류.
DGY_ORDER = [('prep', r'준비기도회(?!홍보)'), ('easter', '부활절|성가합창제|합창제'), ('newyear', '신년|하례|송년'),
             ('breakfast', '조찬|조잔'), ('assembly', '총회|임원회|협약|취임|상견례'),
             ('healing', '힐링|세미나|여행|수련회|야유회'), ('etc', '탁구|체육|운동회')]
MUSIC = '특송|특주|축주|찬양단|찬양|찬송|합창|중창|성가대|연주|오케|클라리넷|낭송'

# 라파올 분류 (rapa/index.html 의 GROUPS 와 같은 이름). 위에서부터 먼저 맞는 것.
RAPA_ORDER = [
    ('연합회 동기연, 화기총', 'youtube', '동기연|동탄기독교연합회'),
    ('연합회 동기연, 화기총', 'hwagichong', '화기총|화성시기독교총연합회'),
    ('시찰과 노회', 'namboo', '노회|시찰'),
    ('라파 사업 & 라파엘', 'rafa', '라파멀티|에어바운스|바운스|행사대행|렌탈|놀이기구'),
    ('라파 교회 관련', 'sermons', '설교|예배|찬양|주일|수요|금요|새벽|교회|임직|오케|성가|부흥회|집회'),
    ('라파 개인 & 가정', 'plan', '.'),
]


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read().decode('utf-8')


def channel_id(handle):
    m = re.search(r'"(?:channelId|externalId)":"(UC[\w-]{22})"', get('https://www.youtube.com/@' + handle))
    if not m:
        sys.exit('채널 ID를 찾지 못했습니다: ' + handle)
    return m.group(1)


def feed(handle):
    root = ET.fromstring(get('https://www.youtube.com/feeds/videos.xml?channel_id=' + channel_id(handle)))
    out = []
    for e in root.findall('a:entry', NS):
        st = e.find('m:group/m:community/m:statistics', NS)
        out.append({'id': e.find('yt:videoId', NS).text, 'title': (e.find('a:title', NS).text or '').strip(),
                    'pub': e.find('a:published', NS).text, 'v': int(st.get('views', 0)) if st is not None else 0})
    return out


def date_of(title, pub):
    m = re.match(r'\s*(20\d{2})(\d{2})(\d{2})(?!\d)', title)
    if m:
        try:
            return datetime(int(m[1]), int(m[2]), int(m[3])).date().isoformat()
        except ValueError:
            pass
    return datetime.fromisoformat(pub.replace('Z', '+00:00')).astimezone(KST).date().isoformat()


def duration(vid):
    try:
        m = re.search(r'"lengthSeconds":"(\d+)"', get('https://www.youtube.com/watch?v=' + vid))
        return int(m[1]) if m else 0
    except Exception:
        return 0


def dgy_classify(full):
    m = bool(re.search(MUSIC, full))
    c = next((k for k, p in DGY_ORDER if re.search(p, full)), None) or ('music' if m else 'etc')
    return c, [c] + (['music'] if m and c not in ('music', 'easter', 'prep') else [])


def dgy_title(title):
    full = re.sub(r'^(\d{4} \d{2} \d{2}\s+)+', '', title.strip())
    parts = [p.strip() for p in full.split(',')]
    if parts and re.fullmatch(r'\d{8,9}', parts[0]):
        parts = parts[1:]
    parts = [re.sub(r'\)$', '', p) for p in parts if p and p not in ('동기연', '동탄기독교연합회')]
    return ' · '.join(parts) or full


def sync_dgy(videos):
    src = open(DGY_PAGE, encoding='utf-8').read()
    i = src.index('const D=')
    j = src.index('\n', i)
    D = json.loads(src[i + len('const D='):j].rstrip().rstrip(';'))
    have = {v['id'] for v in D['videos'] if v.get('id')}
    added = []
    for x in videos:
        if x['id'] in have:
            continue
        c, tags = dgy_classify(x['title'])
        v = {'id': x['id'], 't': dgy_title(x['title']), 'full': x['title'], 'd': date_of(x['title'], x['pub']),
             'est': False, 'dur': duration(x['id']), 'v': x['v'], 'c': c, 'tags': tags}
        D['videos'].insert(0, v)
        have.add(x['id'])
        added.append(v)
        print('동기연 추가:', v['d'], dict(D['cats'])[c], v['t'])
    if not added:
        return 0
    src = src[:i] + 'const D=' + json.dumps(D, ensure_ascii=False, separators=(',', ':')) + ';' + src[j:]
    today = datetime.now(KST)
    n = sum(1 for v in D['videos'] if v.get('id'))
    src = re.sub(r'동기연티비\(@dtcu0191\) 영상 \d+개 기준 · [^<]*정리',
                 '동기연티비(@dtcu0191)·라파티비(@rafa0191) 영상 %d개 기준 · %d년 %d월 %d일 자동 갱신'
                 % (n, today.year, today.month, today.day), src)
    src = re.sub(r'동기연티비\(@dtcu0191\)·라파티비\(@rafa0191\) 영상 \d+개 기준 · [^<]*자동 갱신',
                 '동기연티비(@dtcu0191)·라파티비(@rafa0191) 영상 %d개 기준 · %d년 %d월 %d일 자동 갱신'
                 % (n, today.year, today.month, today.day), src)
    open(DGY_PAGE, 'w', encoding='utf-8').write(src)
    sw = open(DGY_SW, encoding='utf-8').read()
    sw = re.sub(r"youtube-v(\d+)", lambda m: 'youtube-v%d' % (int(m[1]) + 1), sw, count=1)
    open(DGY_SW, 'w', encoding='utf-8').write(sw)
    return len(added)


def rapa_classify(title):
    return next((g, k) for g, k, p in RAPA_ORDER if re.search(p, title))


def sync_rapa(videos):
    try:
        old = json.load(open(RAPA_JSON, encoding='utf-8'))
    except (OSError, ValueError):
        old = {'videos': []}
    keep = {v['id']: v for v in old.get('videos', [])}
    for x in videos:
        g, k = rapa_classify(x['title'])
        keep[x['id']] = {'id': x['id'], 't': x['title'], 'd': date_of(x['title'], x['pub']), 'pub': x['pub'],
                         'g': g, 'k': k, 'v': x['v']}
    vs = sorted(keep.values(), key=lambda v: v['pub'], reverse=True)[:30]
    new = {'channel': 'rafa0191', 'videos': vs}
    if [v['id'] for v in vs] == [v['id'] for v in old.get('videos', [])] and \
            [v['g'] for v in vs] == [v['g'] for v in old.get('videos', [])]:
        return 0
    json.dump(new, open(RAPA_JSON, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return 1


def main():
    rafa = feed('rafa0191')
    dtcu = feed('dtcu0191')
    dgy = [x for x in reversed(rafa) if DGY_WORDS.search(x['title'])] + list(reversed(dtcu))
    a = sync_dgy(dgy)
    b = sync_rapa(rafa)
    print('동기연 새 영상 %d개, 라파올 %s' % (a, '갱신' if b else '그대로'))


if __name__ == '__main__':
    main()
