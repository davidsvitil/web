"""Create transparent product cut-outs + stage colours for the conveyor carousel.

For every product in data/catalog.json:
  * pick the first product image with a (near-)white background,
  * flood-fill the background to transparency,
  * if the photo shows two similar objects side by side (spray can front + back,
    two markers), keep only the left one,
  * derive a stage colour pair from the product's saturated pixels,
  * derive the big "ghost word" from the product name.
Writes assets/img/c/<pid>.webp and adds p.cut / p.tone / p.word to catalog.json.

Usage: python3 tools/montana/build_cutouts.py montana-cans
"""
import colorsys, json, os, re, sys
from concurrent.futures import ProcessPoolExecutor
from PIL import Image, ImageDraw, ImageFilter

SITE = sys.argv[1]
OUT = f'{SITE}/assets/img/c'
CAT = f'{SITE}/data/catalog.json'
MAXH = 560
os.makedirs(OUT, exist_ok=True)

def mask_of(im, thresh=26):
    """Return (L mask 0/255 of foreground, background fraction)."""
    W, H = im.size
    rgb = Image.new('RGB', (W + 2, H + 2), (255, 255, 255))
    rgb.paste(im, (1, 1))
    ImageDraw.floodfill(rgb, (0, 0), (255, 0, 255), thresh=thresh)
    rgb = rgb.crop((1, 1, W + 1, H + 1))
    px = rgb.load()
    m = Image.new('L', (W, H), 255)
    mp = m.load()
    bg = 0
    for y in range(H):
        for x in range(W):
            if px[x, y] == (255, 0, 255):
                mp[x, y] = 0
                bg += 1
    return m, bg / (W * H)

def blobs(mask):
    """Column segments that contain foreground."""
    W, H = mask.size
    mp = mask.load()
    cols = [sum(1 for y in range(0, H, 3) if mp[x, y] > 0) > 2 for x in range(W)]
    segs, start = [], None
    for x, on in enumerate(cols + [False]):
        if on and start is None: start = x
        if not on and start is not None:
            if x - start > W * 0.04: segs.append((start, x))
            start = None
    return segs

def tone(im, mask):
    small = im.copy(); small.thumbnail((120, 120))
    m = mask.resize(small.size)
    hs = []
    for (r, g, b), a in zip(small.get_flattened_data() if hasattr(small, "get_flattened_data") else small.getdata(), m.get_flattened_data() if hasattr(m, "get_flattened_data") else m.getdata()):
        if a < 200: continue
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        if s > .35 and v > .3: hs.append((h, s, v))
    if len(hs) < 25:
        return ['#8a8f96', '#15171a']
    # dominant hue bucket
    buckets = {}
    for h, s, v in hs:
        buckets.setdefault(int(h * 18) % 18, []).append((h, s, v))
    best = max(buckets.values(), key=len)
    h = sorted(x[0] for x in best)[len(best) // 2]
    s = min(.85, sorted(x[1] for x in best)[len(best) // 2])
    c1 = colorsys.hsv_to_rgb(h, max(.45, s), .82)
    c2 = colorsys.hsv_to_rgb(h, min(1, s + .1), .16)
    hx = lambda c: '#' + ''.join(f'{round(v * 255):02x}' for v in c)
    return [hx(c1), hx(c2)]

STOP = {'montana', 'set', 'sada', 'the', 'od', 'by', 'a', 's', 'na', 'pro', 'with'}
def word(name):
    n = re.sub(r'\b\d+([.,]\d+)?\s*(ml|mm|cm|ks|pcs|g)\b', ' ', name, flags=re.I)
    toks = [t for t in re.findall(r"[A-Za-zÀ-ž]+", n) if t.lower() not in STOP and len(t) > 2]
    if not toks: return 'MONTANA'
    w = toks[0].upper()
    if len(w) <= 5 and len(toks) > 1 and len(w + ' ' + toks[1]) <= 11: w = (w + ' ' + toks[1]).upper()
    return w[:12]

def work(p):
    dst = f'{OUT}/{p["pid"]}.webp'
    best = None
    for rel in p['img'][:4]:
        src = f'{SITE}/{rel}'
        if not os.path.exists(src): continue
        im = Image.open(src).convert('RGB')
        m, bgf = mask_of(im)
        if bgf > .18:
            best = (im, m); break
    if best is None:
        return p['pid'], None, None
    im, m = best
    segs = blobs(m)
    W, H = im.size
    if len(segs) == 2:
        (a0, a1), (b0, b1) = segs
        wa, wb = a1 - a0, b1 - b0
        if .6 < wa / wb < 1.65:
            im = im.crop((0, 0, (a1 + b0) // 2, H)); m = m.crop((0, 0, (a1 + b0) // 2, H))
    t = tone(im, m)
    m = m.filter(ImageFilter.GaussianBlur(.7))
    out = im.convert('RGBA'); out.putalpha(m)
    bbox = m.point(lambda v: 255 if v > 24 else 0).getbbox()
    if bbox: out = out.crop(bbox)
    out.thumbnail((MAXH, MAXH))
    out.save(dst, 'WEBP', quality=84, method=5)
    return p['pid'], f'assets/img/c/{p["pid"]}.webp', t

if __name__ == '__main__':
    data = json.load(open(CAT))
    P = data['products']
    with ProcessPoolExecutor() as ex:
        res = {pid: (cut, t) for pid, cut, t in ex.map(work, P, chunksize=4)}
    miss = 0
    for p in P:
        cut, t = res[p['pid']]
        if cut: p['cut'], p['tone'] = cut, t
        else:
            miss += 1; p.pop('cut', None); p['tone'] = ['#8a8f96', '#15171a']
        p['word'] = {'cs': word(p['name']['cs']), 'en': word(p['name']['en'])}
    json.dump(data, open(CAT, 'w'), ensure_ascii=False, separators=(',', ':'))
    print('cutouts', len(P) - miss, 'without white background', miss)
