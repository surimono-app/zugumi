"""Verify the readability and chart reader, its paper links, fonts and narrow layouts."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, write_json
from make_readability_reader import manuscripts


def check(browser, source, output, strict, manifest_path=None):
    rows=[]
    with browser_session(engine=browser, strict=strict) as (ctx,env,network):
        page=ctx.new_page()
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(source.resolve().as_uri())
        data=json.loads(page.locator('#records').text_content())
        page.wait_for_function("""[...document.fonts].some(f =>
            f.family.replace(/^["']|["']$/g, '') === 'Zugumi Engineering Sans' && f.status === 'loaded')""")
        manifest=json.loads(manifest_path.read_text())['cases'] if manifest_path else manuscripts()
        assert list(data)==[row['id'] for row in manifest]
        assert len(data)==len(manifest)
        assert page.locator('article').count()==len(data)
        for width,font_size in [(1440,16),(390,16),(320,32)]:
            page.set_viewport_size({'width':width,'height':900})
            page.evaluate('(size)=>document.documentElement.style.fontSize=size+"px"',font_size)
            for paper in ['A4','A5']:
                page.locator('#paper').select_option(paper)
                expect(page.locator('#count')).to_contain_text(str(len(data))+' 原稿を表示')
                for case_id,record in data.items():
                    card=page.locator('#'+case_id)
                    result=record['papers'][paper]
                    expect(card.locator('.measure')).to_contain_text(result['state'])
                    if result['image']:
                        image=card.locator('img')
                        image.scroll_into_view_if_needed()
                        image.evaluate('(img)=>img.decode()')
                        assert image.evaluate('(img)=>img.naturalWidth>0')
                        expect(card.locator('.art p')).to_be_hidden()
                    else:
                        expect(card.locator('img')).to_be_hidden()
                        expect(card.locator('.art p')).to_be_visible()
                        expect(card.locator('.save')).to_be_hidden()
                    assert 'focusPaper='+paper in card.locator('.compare').get_attribute('href')
                missing_glyphs=page.evaluate("""() => {
                    const available = new Set(ZugumiEngineeringFont.codepoints);
                    return [...new Set(document.body.innerText)].filter(c => c.trim() && !available.has(c.codePointAt(0)));
                }""")
                assert not missing_glyphs, (paper, missing_glyphs)
                overflow=page.evaluate('document.documentElement.scrollWidth-innerWidth')
                assert overflow<=1,(width,font_size,paper,overflow)
                rows.append({'width':width,'fontPx':font_size,'paper':paper,'horizontalOverflow':overflow,'missingGlyphs':missing_glyphs})
        page.locator('#type').select_option('sequenceDiagram')
        assert page.locator('article:visible').count()==sum(r['type']=='sequenceDiagram' for r in data.values())
        sample = next(row for row in data.values() if row['type'] == 'sequenceDiagram')
        term = sample['title'] if 'title' in sample else next(row['title'] for row in manifest if row['id'] in data and data[row['id']] is sample)
        page.locator('#search').fill(term)
        assert page.locator('article:visible').count()==sum(r['type']=='sequenceDiagram' and term in r['search'] for r in data.values())
        assert page.locator('article:visible').count() > 0
        page.locator('#search').fill('該当しない原稿XYZ')
        expect(page.locator('#empty')).to_be_visible()
        assert page.locator('article:visible').count()==0
        page.locator('#search').fill('')
        page.locator('#type').select_option('')
        expect(page.locator('#empty')).to_be_hidden()
        page.set_viewport_size({'width':1440,'height':1050})
        page.evaluate('document.documentElement.style.fontSize="16px"')
        page.evaluate('scrollTo(0,0)')
        page.screenshot(path=output.with_suffix('.png'))
        assert not errors,errors
        assert not network,network
        write_json(output,{'browser':env,'strictEnvironment':strict,'cases':len(data),'layout':rows,'search':True,'pageErrors':errors,'externalRequests':network,
            'pageSHA256':sha256(source.read_bytes()).hexdigest(),
            'fontSHA256':sha256((ROOT/'evidence/rc10/systems/editor-font.js').read_bytes()).hexdigest(),
            'measurementsSHA256':sha256((source.parent/'cases/current-chromium.json').read_bytes()).hexdigest()})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',default='chromium',choices=['chromium','webkit'])
    parser.add_argument('--page',type=Path,default=ROOT/'evidence/rc15/index.html')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--manifest',type=Path)
    parser.add_argument('--strict-environment',action='store_true')
    args=parser.parse_args()
    check(args.browser,args.page,args.output,args.strict_environment,args.manifest)
