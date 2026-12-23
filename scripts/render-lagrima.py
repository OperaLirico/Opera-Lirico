"""Reproduce the reviewed plate at 2x and print the HTML with local Chromium.

Requires Poppler, Playwright, Noto CJK and Chromium on the editor's machine only.
No remote assets or student data. Review a new print before recording its digest.
"""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'study/lagrima'
SOURCE = ROOT / 'data/scores/una-furtiva-lagrima.pdf'
DIGEST = '953e5c0d83b4977175401c4193267a2990ce1cdde6af07a9d72c668031659f73'
# Coordinates in pixels at 36 dpi. The 1874 print labels these pages 2 and 3.
SYSTEMS = [(1,194,420,886,200), (1,194,622,886,192), (1,194,815,886,192),
           (1,194,1008,886,288), (2,206,205,269,88)]


def render():
    item = next(i for i in json.loads((ROOT / 'data/repertoire.json').read_text())['items']
                if i.get('downloadUrl') == SOURCE.relative_to(ROOT).as_posix())
    if (item['score']['rights_status'] != 'public_domain_verified' or
            item['scoreSha256'] != DIGEST or hashlib.sha256(SOURCE.read_bytes()).hexdigest() != DIGEST):
        raise ValueError('Different edition or rights status, review anchors before printing')
    for num, (page, x, y, width, height) in enumerate(SYSTEMS, 1):
        subprocess.run(['pdftoppm', '-gray', '-png', '-singlefile', '-r', '72',
                        '-f', str(page), '-l', str(page), '-x', str(x*2), '-y', str(y*2),
                        '-W', str(width*2), '-H', str(height*2), str(SOURCE), str(OUT / f's{num}')],
                       check=True, timeout=30)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which('chromium'))
        p = browser.new_page(java_script_enabled=False)
        # Fulfil only these local assets in memory. Do not start a server or allow network requests.
        base = 'http://localhost/'
        files = {base + name: OUT / name for name in
                 ('index.html', 'study.css', 's1.png', 's2.png', 's3.png', 's4.png', 's5.png')}
        def asset(route):
            path = files.get(route.request.url)
            if path and not path.is_symlink():
                route.fulfill(path=path)
            else:
                route.abort()
        p.route('**/*', asset)
        p.goto(base+'index.html')
        p.emulate_media(media='print')
        p.evaluate('document.fonts.ready')
        if not p.evaluate('document.images.length===5 && [...document.images].every(i=>i.naturalWidth)'):
            raise ValueError('Missing score crop')
        p.evaluate("document.querySelectorAll('a').forEach(a=>a.removeAttribute('href'))")
        pdf = p.pdf(prefer_css_page_size=True, print_background=True, tagged=True)
        browser.close()
    info = subprocess.run(['pdfinfo', '-'], input=pdf, capture_output=True, check=True).stdout.splitlines()
    if b'1' != next(l.split()[-1] for l in info if l.startswith(b'Pages:')):
        raise ValueError('Print must fit one page')
    (OUT / 'opera-lab-lagrima.pdf').write_bytes(pdf)
    print(hashlib.sha256(pdf).hexdigest())


if __name__ == '__main__':
    render()
