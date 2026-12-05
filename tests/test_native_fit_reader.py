"""The RC18 reader uses exact current sources and keeps author warnings visible."""
import json
from hashlib import sha256
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import make_native_fit_reader as reader

REPORTED=['state-review-lr-preserve','er-audit-lr-preserve','er-fulfillment-lr-preserve','native-twelve-fragments','c4-colour-with-auto-caption','request-path','japanese-review-labels']
FOLDERS=['state-refinement-cases','er-refinement-cases','sequence-refinement-cases','c4-refinement-cases']


def item(id_,type_='stateDiagram-v2'):
    return dict(id=id_,title=id_,type=type_,purpose='紙面上の配置を確認する。',check='原稿と文字を確認する。',anchors=['確認'])


class NativeFitReaderTest(unittest.TestCase):
    def prepare(self,root):
        groups={}
        for id_,folder in [('state-review-lr-preserve','paper-cases'),('er-audit-lr-preserve','paper-cases'),('er-fulfillment-lr-preserve','paper-cases'),('native-twelve-fragments','native-refinement-cases'),('c4-colour-with-auto-caption','c4-refinement-cases'),('request-path','system-design'),('japanese-review-labels','quality-cases')]:groups.setdefault(folder,[]).append(item(id_))
        for i,folder in enumerate(FOLDERS):groups.setdefault(folder,[]).append(item('extra-'+str(i)))
        for folder,cases in groups.items():
            directory=root/'fixtures'/folder;directory.mkdir(parents=True)
            (directory/'manifest.json').write_text(json.dumps({'cases':cases}))
            for case in cases:(directory/(case['id']+'.mmd')).write_text('stateDiagram-v2\nA --> B: 確認\n')

    def test_reported_comparisons_are_the_current_seven(self):
        self.assertEqual(list(reader.REPORTED),REPORTED)
        self.assertEqual(reader.BASELINE_CORE,'fc19a5d282eb6f5f2f2395125bfb35ae6b8ce4b655c8607eadffcf0d3ec99a70')

    def test_manuscripts_keep_order_and_include_the_reported_c4_once(self):
        with TemporaryDirectory() as temp:
            root=Path(temp);self.prepare(root)
            with patch.object(reader,'ROOT',root):rows=reader.manuscripts()
            self.assertEqual([r['id'] for r in rows],REPORTED+['extra-'+str(i) for i in range(4)])
            self.assertTrue(all(r['sourcePath'].is_file() for r in rows))

    def test_missing_sources_and_conflicting_ids_are_rejected(self):
        for mutation in ('missing','conflict'):
            with self.subTest(mutation=mutation),TemporaryDirectory() as temp:
                root=Path(temp);self.prepare(root);folder=root/'fixtures/state-refinement-cases'
                if mutation=='missing':(folder/'extra-0.mmd').unlink()
                else:
                    (folder/'manifest.json').write_text(json.dumps({'cases':[item('request-path')]}));(folder/'request-path.mmd').write_text('stateDiagram-v2\nX --> Y\n')
                with patch.object(reader,'ROOT',root),self.assertRaises((AssertionError,FileNotFoundError)):reader.manuscripts()

    def test_builder_forwards_author_warning_contract(self):
        with TemporaryDirectory() as temp:
            root=Path(temp);dist=root/'dist';dist.mkdir();(dist/'zugumi.js').write_text('current bundle')
            source=root/'warning.mmd';source.write_text('C4Container\n')
            row=item('warning','C4Container');row['sourcePath']=source;row['expectedWarnings']={p:['native-label-geometry'] for p in ['A4','A5']}
            result={'ok':False,'diagnostics':[{'code':'native-label-geometry','message':'指定した接続名が図形に重なる。'}]}
            current=dict(coreSHA256=sha256((dist/'zugumi.js').read_bytes()).hexdigest(),mode='proof',theme='sumikei',version='0.1.0-rc.18',pageErrors=[],externalRequests=[],cases=[dict(id='warning',sourceSHA256=sha256(source.read_bytes()).hexdigest(),papers={p:result for p in ['A4','A5']})])
            baseline=dict(coreSHA256=reader.BASELINE_CORE,mode='view',theme='sumikei',version='0.1.0-rc.17',pageErrors=[],externalRequests=[],cases=[])
            record=root/'current.json';record.write_text(json.dumps(current));old=root/'old.json';old.write_text(json.dumps(baseline));out=root/'reader'
            def capture(id_,rec,expected,artwork,output,expected_warnings=()):
                self.assertEqual(expected_warnings,['native-label-geometry'])
                return dict(state='作者指定の配置を確認',diagnostics=['指定した接続名が図形に重なる。'],image=None)
            with patch.object(reader,'manuscripts',return_value=[row]),patch.object(reader,'paper_record',side_effect=capture) as checked:
                reader.build(record,root,old,root,out,dist)
            self.assertEqual(checked.call_count,2)
            markup=(out/'index.html').read_text()
            self.assertIn('指定した接続名が図形に重なる。',markup)
            self.assertIn('RC18',markup)

    def test_author_contact_is_not_reported_as_zero_label_overlap(self):
        with TemporaryDirectory() as temp:
            root=Path(temp);(root/'figures').mkdir()
            (root/'contact.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg"><text>確認</text></svg>')
            result=dict(ok=True,reportedWidthPt=120,reportedHeightPt=30,minPt=9,
                        svgFile='contact.svg',profile=dict(overlappingLabels=0,
                        c4Geometry=dict(complete=True,captionNodeContacts=1)),
                        diagnostics=[dict(code='native-label-geometry',message='接続名と図形の接触が1件あります。')])
            with patch('make_paper_reader.portable',side_effect=lambda text:text):
                row=reader.paper_record('contact',result,[],root,root,['native-label-geometry'])
            self.assertEqual(row['state'],'作者指定の配置を確認')
            self.assertEqual(row['diagnostics'],['接続名と図形の接触が1件あります。'])
            self.assertTrue(row['ok'])
            self.assertFalse(row['printable'])
            self.assertEqual(row['image'],'figures/contact.svg')

    def test_only_featured_state_and_er_cards_use_wide_comparison_area(self):
        with TemporaryDirectory() as temp:
            root=Path(temp);dist=root/'dist';dist.mkdir();(dist/'zugumi.js').write_text('current bundle')
            specs=[item('state-review-lr-preserve'),item('er-audit-lr-preserve','erDiagram'),
                   item('native-twelve-fragments','sequenceDiagram'),item('additional-state')]
            rows=[]
            for spec in specs:
                id_=spec['id'];source=root/(id_+'.mmd');source.write_text(spec['type']+'\n')
                spec['sourcePath']=source
                papers={}
                for paper in ['A4','A5']:
                    svg=root/(id_+'-'+paper+'.svg')
                    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"><text>確認</text></svg>')
                    papers[paper]=dict(ok=True,diagnostics=[],reportedWidthPt=120,reportedHeightPt=30,
                                      minPt=9,svgFile=svg.name,svgSHA256=sha256(svg.read_bytes()).hexdigest())
                rows.append(dict(id=id_,sourceSHA256=sha256(source.read_bytes()).hexdigest(),papers=papers))
            common=dict(theme='sumikei',pageErrors=[],externalRequests=[],cases=rows)
            current=dict(**common,coreSHA256=sha256((dist/'zugumi.js').read_bytes()).hexdigest(),
                         mode='proof',version='0.1.0-rc.18')
            baseline=dict(**common,coreSHA256=reader.BASELINE_CORE,mode='view',version='0.1.0-rc.17')
            record=root/'current.json';record.write_text(json.dumps(current))
            old=root/'before.json';old.write_text(json.dumps(baseline));output=root/'reader'
            with patch.object(reader,'manuscripts',return_value=specs), \
                 patch.object(reader,'portable',side_effect=lambda text:text), \
                 patch('make_paper_reader.portable',side_effect=lambda text:text):
                reader.build(record,root,old,root,output,dist)
            markup=(output/'index.html').read_text()
            classes={id_:set(value.split()) for value,id_ in re.findall(r'<article class="([^"]+)" id="([^"]+)"',markup)}
            self.assertEqual(classes['state-review-lr-preserve'],{'card','feature','wide'})
            self.assertEqual(classes['er-audit-lr-preserve'],{'card','feature','wide'})
            self.assertEqual(classes['native-twelve-fragments'],{'card','feature'})
            self.assertEqual(classes['additional-state'],{'card'})


if __name__=='__main__':unittest.main()
