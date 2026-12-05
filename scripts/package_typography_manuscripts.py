"""Package the exact 23 manuscripts shown in the RC19 reader."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import zipfile

from browser_env import ROOT
from make_typography_reader import manuscripts, REPORTED


def package(destination):
    sources = manuscripts()
    payload = {}
    rows = []
    for source in sources:
        name = 'manuscripts/' + source['id'] + '.mmd'
        raw = source['sourcePath'].read_bytes()
        payload[name] = raw
        rows.append({
            **{key: source[key] for key in ('id', 'title', 'type', 'purpose', 'check')},
            'file': name,
            'sourcePath': source['sourcePath'].relative_to(ROOT).as_posix(),
            'sourceSHA256': sha256(raw).hexdigest(),
            'comparedWithRC18': source['id'] in REPORTED,
        })
    payload['manifest.json'] = (json.dumps({
        'release': '0.1.0-rc.19',
        'description': '状態名と条件見出しの読みやすさを確認する23原稿。新規18原稿と比較用5原稿を収録する。',
        'cases': rows,
    }, ensure_ascii=False, indent=2) + '\n').encode()
    payload['README.md'] = '''# 図組 RC19 原稿集

状態遷移図の長い識別子、シーケンス図の条件見出し・明示改行・空行、および報告済みの配線を確認する23原稿です。新規18原稿と、既存の比較用5原稿を含みます。6原稿は見本帳でRC18と比較できます。

各 `.mmd` は検証に使った原文です。`manifest.json` に図種、確認する動作、元のパス、SHA-256を記録しています。Zugumiの比較画面へ原稿を貼り付けるか、ホストAPIの `source` へ渡して利用してください。

`%% zugumi:` 行は組版オプションを指定するMermaidコメントです。`orientation=auto` がある場合だけ別の向きも比較します。原稿から削除すると、作者の向きを維持する動作へ変わります。通常のMermaidでもコメントとして扱われます。

基準は墨罫テーマ、予定倍率100%、四辺15mmの余白です。A4の本文は180×267mm、A5の本文は118×180mmです。本文超過や読みやすさの診断が残る原稿も含めています。すべての原稿が両方の判型で診断なしになることを示す原稿集ではありません。

https://zugumi-paper-routing.phyten.chatgpt.site/evidence/rc19/index.html
'''.encode()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, raw in sorted(payload.items()):
            info = zipfile.ZipInfo(name, (2026, 12, 4, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, raw)
    return {'path': str(destination), 'sources': len(rows), 'sha256': sha256(destination.read_bytes()).hexdigest()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, nargs='?', default=ROOT / 'evidence/rc19/manuscripts.zip')
    print(json.dumps(package(parser.parse_args().output), ensure_ascii=False))
