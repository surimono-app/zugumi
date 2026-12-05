"""Package every source shown in the RC26 reader with its exact content hash."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import zipfile
from browser_env import ROOT
from make_sequence_refinement_reader import manuscripts, BASELINE_CASES

def package(destination):
    sources=manuscripts(); payload={}; rows=[]
    for item in sources:
        name='manuscripts/'+item['id']+'.mmd';raw=item['sourcePath'].read_bytes()
        payload[name]=raw
        rows.append({**{key:item[key] for key in ('id','title','type','purpose','check')},
            'file':name,'sourcePath':item['sourcePath'].relative_to(ROOT).as_posix(),
            'sourceSHA256':sha256(raw).hexdigest(),'comparedWithRC25':item['id'] in BASELINE_CASES})
    payload['manifest.json']=(json.dumps({'release':'0.1.0-rc.26','cases':rows},ensure_ascii=False,indent=2)+'\n').encode()
    payload['README.md']=f'''# 図組 RC26 原稿集

メッセージの読みやすさ、不要な再描画の抑制、既存の条件名と高さを確認する{len(rows)}原稿です。うち{len(BASELINE_CASES)}原稿は実RC25の図と比較できます。

各 `.mmd` は検証に使用した原文です。`manifest.json` に図種、確認する動作、元のパス、SHA-256を記録しています。比較画面へ原稿を貼り付けるか、ホストAPIの `source` へ渡して利用できます。

`%% zugumi:` は組版オプションを指定するMermaidコメントです。`orientation=auto` がある場合だけ別の向きを比較します。通常のMermaidではコメントとして扱われます。

墨罫テーマ、予定倍率100%、四辺15mmの余白で確認しています。A4本文は180×267mm、A5本文は118×180mmです。本文超過や読みやすさの診断が残る制約対照も含みます。すべての原稿が両方の判型で診断なしになることを示すものではありません。

https://zugumi-paper-routing.phyten.chatgpt.site/evidence/rc26/index.html
'''.encode()
    destination.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(destination,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
        for name,raw in sorted(payload.items()):
            info=zipfile.ZipInfo(name,(2026,12,5,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16
            archive.writestr(info,raw)
    return {'path':str(destination),'sources':len(rows),'sha256':sha256(destination.read_bytes()).hexdigest()}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path,nargs='?',default=ROOT/'evidence/rc26/manuscripts.zip')
    print(json.dumps(package(parser.parse_args().output),ensure_ascii=False))
