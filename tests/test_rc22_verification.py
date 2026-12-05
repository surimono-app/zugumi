"""Reject invented history, hidden scope changes and ER visibility evidence."""

from contextlib import ExitStack
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import verify_rc22 as release


def hashed(value):
    return sha256(value).hexdigest()


class ReleaseHistoryTests(unittest.TestCase):
    def fixture(self, temporary):
        root = Path(temporary) / 'project'
        core = b'actual-rc21-core'
        files = {
            'dist/zugumi.js': core,
            'scripts/verify_rc20.py': b'older-verifier',
            'scripts/verify_rc21.py': b'previous-verifier',
            'src/index.ts': b'export const version = "0.1.0-rc.21";\n',
            'src/standard-diagram.ts': b'// Original adapter\n',
            'src/native-label-readability.ts': b'unchanged-audit',
            'src/engines/er-reflow.ts': b'previous-er-layout',
        }
        evidence = {'proof.svg': b'<svg><text>historical drawing</text></svg>'}
        for engine in ('chromium', 'webkit'):
            evidence['development-' + engine + '.json'] = json.dumps(
                {'coreSHA256': hashed(core), 'cases': []}).encode()
        record = {'release': '0.1.0-rc.21', 'bundleSHA256': {'dist/zugumi.js': hashed(core)},
                  'evidenceSHA256': {name: hashed(data) for name, data in evidence.items()},
                  'reviewFilesSHA256': {name: hashed(data) for name, data in files.items() if name.startswith('src/')}}
        receipt = json.dumps(record).encode()
        files.update({'evidence/rc21/' + name: data for name, data in evidence.items()})
        files['evidence/rc21/verification.json'] = receipt
        for name, data in files.items():
            destination = root / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
        archive = Path(temporary) / 'previous.zip'
        with ZipFile(archive, 'w') as zipped:
            for name, data in files.items():
                zipped.writestr('zugumi/' + name, data)
        settings = dict(ROOT=root, BASE_CORE=hashed(core), BASE_ARCHIVE=hashed(archive.read_bytes()),
                        BASE_VERIFICATION=hashed(receipt))
        return root, archive, record, settings

    def test_history_binds_every_retained_byte_and_the_exact_inventory(self):
        with TemporaryDirectory() as temporary, ExitStack() as stack:
            root, archive, _, settings = self.fixture(temporary)
            for name, value in settings.items():
                stack.enter_context(patch.object(release, name, value))
            record, catalogues, summary = release.baseline(archive)
            self.assertEqual(record['release'], '0.1.0-rc.21')
            self.assertEqual(set(catalogues), {'chromium', 'webkit'})
            self.assertEqual(summary['preservedEvidenceFiles'], 3)
            target = root / 'evidence/rc21/proof.svg'
            original = target.read_bytes()
            target.write_text('<svg><text>different history</text></svg>')
            with self.assertRaisesRegex(ValueError, 'historical'):
                release.baseline(archive)
            target.write_bytes(original)
            (target.parent / 'invented-receipt.json').write_text('{}')
            with self.assertRaisesRegex(ValueError, 'inventory'):
                release.baseline(archive)

    def test_older_verifiers_and_wrong_source_archives_cannot_be_relabelled(self):
        with TemporaryDirectory() as temporary, ExitStack() as stack:
            root, archive, _, settings = self.fixture(temporary)
            for name, value in settings.items():
                stack.enter_context(patch.object(release, name, value))
            (root / 'scripts/verify_rc20.py').write_text('relaxed historical acceptance')
            with self.assertRaisesRegex(ValueError, 'verifier'):
                release.baseline(archive)
            wrong = Path(temporary) / 'wrong.zip'
            wrong.write_bytes(b'not the previous source')
            with self.assertRaisesRegex(ValueError, 'RC21 source ZIP'):
                release.baseline(wrong)

    def test_omitted_state_or_sequence_reexecution_requires_unchanged_product_sources(self):
        with TemporaryDirectory() as temporary, ExitStack() as stack:
            root, archive, old, settings = self.fixture(temporary)
            for name, value in settings.items():
                stack.enter_context(patch.object(release, name, value))
            (root / 'src/index.ts').write_text('export const version = "0.1.0-rc.22";\n')
            (root / 'src/standard-diagram.ts').write_text(
                release.STANDARD_IMPORT + '// Original adapter\n' + release.STANDARD_HOOK)
            for name in ('native-er-clearance.ts', 'native-er-visibility.ts'):
                (root / 'src' / name).write_text('// new ER-specific implementation\n')
            result = release.check_unchanged_implementation(archive, old)
            self.assertGreater(result['unchangedSourceFiles'], 0)
            target = root / 'src/native-label-readability.ts'
            target.write_text('different state or sequence audit')
            with self.assertRaisesRegex(ValueError, 'non-ER'):
                release.check_unchanged_implementation(archive, old)

    def test_the_er_hook_cannot_affect_fixed_output_or_unrelated_adapter_behavior(self):
        old = '// Original adapter\n'
        current = release.STANDARD_IMPORT + old + release.STANDARD_HOOK
        release.validate_standard_hook(current, old)
        for bad in (current.replace('fit !== "fixed"', 'true'),
                    current.replace('type === "erDiagram"', 'true'),
                    current + '\nchangeOtherDiagram();\n'):
            with self.subTest(change=bad), self.assertRaisesRegex(ValueError, 'adapter'):
                release.validate_standard_hook(bad, old)


class VisibilityReceiptTests(unittest.TestCase):
    def fixture(self):
        paint = dict(fill='none', stroke='rgb(0, 0, 0)', strokeWidth=1,
                     fillOpacity=1, strokeOpacity=1, opacity=1,
                     linecap='butt', linejoin='miter', miterlimit=1)
        definition = '<path d="M0,0 L1,1"></path>'
        markers = []
        for side, x in (('start', 0), ('end', 20)):
            markers.append(dict(edgeId='edge', edgeIndex=0, side=side,
                markerClass='marker onlyOne er', definition=definition,
                units='strokeWidth', refX=0, refY=0, angle=0,
                matrix=[1, 0, 0, 1, x, 0], endpoint={'x': x, 'y': 0},
                parts=[dict(index=0, kind='path', attributes={'d': 'M0,0 L1,1'},
                    paint=deepcopy(paint), localBox=dict(x=0, y=0, width=1, height=1),
                    box=dict(x=x-.5, y=-.5, width=2, height=2),
                    inkSamples=4, fillSamples=0, strokeSamples=4,
                    occlusions={}, strokeOcclusions={}, textContacts={}, firstOccluded=[])]))
        background = dict(edgeId='edge', box=dict(x=4, y=-11, width=6, height=5),
            localBox=dict(x=4, y=-11, width=6, height=5), matrix=[1, 0, 0, 1, 0, 0],
            paint={**paint, 'fill':'rgb(255, 255, 255)', 'stroke':'none'},
            paintedAfterEdges=[{'edgeId':'edge', 'after':True}])
        label = dict(index=0, edgeId='edge', text='uses', rows=['uses'],
            chars=[dict(x=5, y=-10, width=4, height=3)], box=deepcopy(background['box']),
            fonts=[9], clearance='above', transform=None, backgrounds=[background])
        route = dict(edgeId='edge', d='M0,0 L20,0', matrix=[1, 0, 0, 1, 0, 0], paint=paint)
        visibility = dict(coordinateSpace='svg-root', sampleStep=.5,
            idsUnique=True, labelsMapped=True, svgUnchanged=True, unknown=[],
            viewBox=dict(x=-2, y=-15, width=25, height=20), labels=[label],
            markers=markers, nodes=[], routes=[route], captionConflicts=[],
            opaqueBackgroundBoxContacts=[], opaqueOccludedInkSamples=0, markerInkTextContacts=0)
        return dict(edges=[dict(id='edge', start=definition, end=definition)], visibility=visibility)

    def test_required_ink_cannot_be_removed_reassigned_or_claimed_in_different_bounds(self):
        good = self.fixture()
        release.validate_visibility_observation(good, 'fixture', clear=True)
        for mutation in ('missing-marker', 'duplicate-side', 'zero-samples', 'box', 'opacity-total', 'paint-order-owner', 'boolean-count'):
            row = deepcopy(good)
            scene = row['visibility']; part = scene['markers'][0]['parts'][0]
            if mutation == 'missing-marker': scene['markers'].pop()
            elif mutation == 'duplicate-side': scene['markers'][1]['side'] = 'start'
            elif mutation == 'zero-samples': part['inkSamples'] = part['strokeSamples'] = 0
            elif mutation == 'box': part['box']['x'] += 1
            elif mutation == 'opacity-total': part['occlusions']['edge'] = 1
            elif mutation == 'paint-order-owner': scene['labels'][0]['backgrounds'][0]['paintedAfterEdges'][0]['edgeId'] = 'other'
            else: part['strokeSamples'] = True
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                release.validate_visibility_observation(row, 'fixture', clear=True)

    def test_snapshot_requires_the_original_svg_marker_definition_and_background(self):
        row = self.fixture()
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-2 -15 25 20"><defs>'
               '<marker id="start" class="marker onlyOne er" orient="auto" refX="0" refY="0">'
               '<path d="M0,0 L1,1"/></marker><marker id="end" class="marker onlyOne er" orient="auto" refX="0" refY="0">'
               '<path d="M0,0 L1,1"/></marker></defs>'
               '<path class="relationshipLine" data-id="edge" d="M0,0 L20,0" marker-start="url(#start)" marker-end="url(#end)"/>'
               '<g class="edgeLabel" data-zg-er-label-clearance="above"><g class="label" data-id="edge">'
               '<rect class="background" x="4" y="-11" width="6" height="5"/>'
               '<text><tspan class="row">uses</tspan></text></g></g></svg>')
        release.validate_visibility_svg(svg, row, 'fixture')
        for bad in (svg.replace('M0,0 L1,1', 'M0,0 L2,2', 1),
                    svg.replace('width="6"', 'width="7"'),
                    svg.replace('>uses<', '>owns<')):
            with self.subTest(change=bad), self.assertRaises(ValueError):
                release.validate_visibility_svg(bad, row, 'fixture')
        positioned='<text><tspan class="row"><tspan x="1"/>us<tspan x="20"/>es</tspan></text>'
        nested=svg.replace('<text><tspan class="row">uses</tspan></text>',positioned)
        row['visibility']['labels'][0]['textSVG']=[positioned]
        release.validate_visibility_svg(nested,row,'fixture')
        # The same concatenated text and row can be redistributed after two
        # positioned spans; ignoring XML tail text would miss that movement.
        with self.assertRaisesRegex(ValueError,'caption XML'):
            release.validate_visibility_svg(nested.replace('/>us<tspan','/>u<tspan').replace('/>es</tspan>','/>ses</tspan>'),row,'fixture')

    def test_pixel_proof_recounts_real_pixels_and_rejects_forged_roi_or_zero_difference(self):
        from PIL import Image
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            normal = Image.new('RGB', (1200, 10), 'white')
            hidden = normal.copy(); hidden.putpixel((1, 1), (0, 0, 0))
            normal.save(directory / 'normal.png'); hidden.save(directory / 'hidden.png')
            proof = dict(normal='normal.png', normalSHA256=hashed((directory/'normal.png').read_bytes()),
                backgroundHidden='hidden.png', backgroundHiddenSHA256=hashed((directory/'hidden.png').read_bytes()),
                size=[1200, 10], projection=dict(matrix=[1, 0, 0, 1, 0, 0], width=1200, height=10),
                threshold=8, parts=[dict(markerIndex=0, partIndex=0, kind='circle', roi=[1, 1, 2, 2], differentPixels=1)],
                mutation=release.PIXEL_MUTATION)
            row = {'visibility': {'viewBox':dict(x=0, y=0, width=1200, height=10),
                    'markers':[{'parts':[{'kind':'circle', 'box':dict(x=1, y=1, width=1, height=1)}]}]},
                   'pixelProof':proof}
            release.validate_pixel_proof(directory/'receipt.json', row, 'fixture', clear=False)
            with self.assertRaisesRegex(ValueError, 'visible marker'):
                release.validate_pixel_proof(directory/'receipt.json', row, 'fixture', clear=True)
            for mutation in ('pixels', 'roi', 'checksum'):
                bad = deepcopy(row)
                if mutation == 'pixels': bad['pixelProof']['parts'][0]['differentPixels'] = 0
                elif mutation == 'roi': bad['pixelProof']['parts'][0]['roi'] = [2, 1, 3, 2]
                else: bad['pixelProof']['normalSHA256'] = '0'*64
                with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                    release.validate_pixel_proof(directory/'receipt.json', bad, 'fixture', clear=False)

    def test_own_route_exception_requires_a_completely_unchanged_caption_and_route(self):
        old = self.fixture(); old['visibility']['labels'][0]['clearance'] = None
        row = deepcopy(old)
        conflict = {'label':'edge', 'kind':'route', 'other':'edge'}
        row['visibility']['captionConflicts'] = [conflict]
        row['visibility']['retainedOwnRouteConflicts'] = [conflict]
        release.validate_visibility_observation(row, 'fixture', clear=True, previous=old)
        for mutation in ('caption', 'route', 'moved', 'foreign'):
            bad = deepcopy(row)
            if mutation == 'caption': bad['visibility']['labels'][0]['fonts'][0] += .1
            elif mutation == 'route': bad['visibility']['routes'][0]['d'] = 'M0,1 L20,1'
            elif mutation == 'moved': bad['visibility']['labels'][0]['clearance'] = 'above'
            else: bad['visibility']['captionConflicts'][0]['other'] = 'different-edge'
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                release.validate_visibility_observation(bad, 'fixture', clear=True, previous=old)

    def test_targeted_own_route_pixels_cannot_be_relabelled_as_an_unchanged_exception(self):
        from PIL import Image
        with TemporaryDirectory() as temporary:
            directory=Path(temporary)
            normal=Image.new('RGB',(1200,10),'white');hidden=normal.copy()
            normal.putpixel((1,1),(0,0,0))
            normal.save(directory/'normal.png');hidden.save(directory/'route-hidden.png')
            base=dict(normal='normal.png',normalSHA256=hashed((directory/'normal.png').read_bytes()),
                      size=[1200,10],projection=dict(matrix=[1,0,0,1,0,0],width=1200,height=10),threshold=8)
            box=dict(x=1,y=1,width=1,height=1)
            proof={**deepcopy(base),'ownRouteHidden':'route-hidden.png',
                   'ownRouteHiddenSHA256':hashed((directory/'route-hidden.png').read_bytes()),
                   'edgesHidden':['edge'],'backgroundAttributesRestored':True,
                   'mutation':release.OWN_ROUTE_PIXEL_MUTATION,
                   'labels':[dict(edgeId='edge',box=box,roi=[1,1,2,2],differentPixels=1)]}
            row=dict(pixelProof=base,ownRoutePixelProof=proof,
                     visibility=dict(labels=[dict(edgeId='edge',chars=[box])],captionConflicts=[],retainedOwnRouteConflicts=[]))
            release.validate_own_route_pixel_proof(directory/'receipt.json',row,'before',clear=False)
            with self.assertRaisesRegex(ValueError,'visible route remains'):
                release.validate_own_route_pixel_proof(directory/'receipt.json',row,'after',clear=True)
            for mutation in ('zero-pixels','roi','owner','background','normal'):
                bad=deepcopy(row);value=bad['ownRoutePixelProof']
                if mutation=='zero-pixels':value['labels'][0]['differentPixels']=0
                elif mutation=='roi':value['labels'][0]['roi']=[2,1,3,2]
                elif mutation=='owner':value['edgesHidden']=['another-edge']
                elif mutation=='background':value['backgroundAttributesRestored']=False
                else:value['normal']='route-hidden.png'
                with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                    release.validate_own_route_pixel_proof(directory/'receipt.json',bad,'fixture',clear=False)
            hidden.save(directory/'normal.png')
            row['pixelProof']['normalSHA256']=row['ownRoutePixelProof']['normalSHA256']=hashed((directory/'normal.png').read_bytes())
            row['ownRoutePixelProof']['labels'][0]['differentPixels']=0
            row['visibility']['retainedOwnRouteConflicts']=[dict(label='edge',kind='route',other='edge')]
            with self.assertRaisesRegex(ValueError,'unchanged-output exception'):
                release.validate_own_route_pixel_proof(directory/'receipt.json',row,'after',clear=True)


class CrossBrowserEvidenceTests(unittest.TestCase):
    def fixture(self):
        body=180*72/25.4
        fit=dict(ok=True,diagnostics=[],sourcePreserved=True,fits=True,minPt=8.016,reportedWidthPt=body)
        overflow=dict(ok=False,diagnostics=[dict(code='paper.overflow')],
                      overflowInspection=dict(ok=True,sourcePreserved=True,fits=False,minPt=8,
                                              reportedWidthPt=body+3.44,diagnostics=[dict(code='paper.overflow')]))
        row=dict(id='er-visible-foreign-branch-lr',sourceSHA256='0'*64,allowPaperOverflow=['A4','A5'],
                 papers=dict(A4=deepcopy(overflow),A5=deepcopy(overflow)))
        chromium=dict(cases=[row]);webkit=deepcopy(chromium);webkit['cases'][0]['papers']['A4']=fit
        return dict(chromium=chromium,webkit=webkit)

    def test_only_the_declared_width_boundary_can_differ_between_browsers(self):
        data=self.fixture();result=release.check_cross_browser_catalogue(data)
        self.assertEqual(result['unexpectedDifferences'],0)
        self.assertEqual(result['matchingConditions'],1)
        self.assertGreater(result['expectedDifferences'][0]['chromium']['overByMm'],0)
        for mutation in ('other-paper','undeclared','below-font-floor','no-overflow','other-diagnostic','different-source','omitted'):
            bad=deepcopy(data);left=bad['chromium']['cases'][0];right=bad['webkit']['cases'][0]
            if mutation=='other-paper':right['papers']['A5']=deepcopy(right['papers']['A4'])
            elif mutation=='undeclared':left['allowPaperOverflow']=[]
            elif mutation=='below-font-floor':right['papers']['A4']['minPt']=7.9
            elif mutation=='no-overflow':left['papers']['A4']['overflowInspection']['reportedWidthPt']=180*72/25.4
            elif mutation=='other-diagnostic':left['papers']['A4']['diagnostics']=[dict(code='native-label-geometry')]
            elif mutation=='different-source':right['sourceSHA256']='1'*64
            else:right['papers']['A4']=deepcopy(left['papers']['A4'])
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                release.check_cross_browser_catalogue(bad)


class DeliveryEvidenceTests(unittest.TestCase):
    def svg(self):
        return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 10">'
                '<path class="relationshipLine" data-id="edge" d="M0,5 L20,5"/>'
                '<g class="edgeLabel"><rect class="background" x="1" y="1" width="5" height="5"/>'
                '<text>uses</text></g></svg>')

    def test_image_controls_cannot_change_marker_or_caption_geometry_and_paint(self):
        source=self.svg()
        background=source.replace('class="background"','class="background" style="visibility: hidden;"')
        route=source.replace('class="relationshipLine"','class="relationshipLine" style="visibility: hidden;"')
        for mode,value in (('identity',source),('background',background),('route',route)):
            release.validate_delivery_control_svg(source,value,mode,'fixture')
        for mode,value in (
            ('identity',source.replace('>uses<','>owns<')),
            ('background',background.replace('width="5"','width="6"')),
            ('background',background.replace('visibility: hidden;','visibility: hidden; fill:red;')),
            ('background',background.replace('http://www.w3.org/2000/svg','urn:another-namespace')),
            ('route',route.replace('M0,5 L20,5','M0,6 L20,6')),
        ):
            with self.subTest(mode=mode,value=value),self.assertRaises(ValueError):
                release.validate_delivery_control_svg(source,value,mode,'fixture')

    def test_image_identity_is_exact_while_inline_raster_difference_is_truthfully_measured(self):
        from PIL import Image
        with TemporaryDirectory() as temporary:
            directory=Path(temporary);controls=directory/'delivery-svg';controls.mkdir()
            normal=Image.new('RGB',(1200,10),'white');inline=normal.copy();inline.putpixel((15,5),(0,0,0))
            for name,image in (('normal',normal),('identity',normal),('background',normal),('inline',inline)):
                image.save(directory/(name+'.png'))
            source=self.svg();files={}
            for mode,value in (('identity',source),('background',source.replace('class="background"','class="background" style="visibility: hidden;"'))):
                file=controls/(mode+'.svg');file.write_text(value)
                files[mode]=dict(path=file.relative_to(directory).as_posix(),sha256=release.digest(file))
            image_hash=lambda name:release.digest(directory/(name+'.png'))
            box=dict(x=1,y=1,width=1,height=1)
            proof=dict(normal='normal.png',normalSHA256=image_hash('normal'),
                       backgroundHidden='background.png',backgroundHiddenSHA256=image_hash('background'),
                       size=[1200,10],projection=dict(width=1200,height=10,matrix=[1,0,0,1,0,0]),threshold=8,
                       parts=[dict(markerIndex=0,partIndex=0,kind='circle',roi=[1,1,2,2],differentPixels=0)],
                       controls=files,identity=dict(path='identity.png',sha256=image_hash('identity'),differentPixels=0),
                       mutation=release.IMAGE_PIXEL_MUTATION)
            row=dict(ownRouteMustClear=False,imagePixelProof=proof,
                     pixelProof=dict(normal='inline.png',normalSHA256=image_hash('inline'),size=[1200,10]),
                     visibility=dict(viewBox=dict(x=0,y=0,width=1200,height=10),markers=[dict(parts=[dict(kind='circle',box=box)])]),
                     imageRepaint=dict(path='normal.png',sha256=image_hash('normal'),size=[1200,10],inlineSize=[1200,10],
                                       threshold=8,differentPixels=1,sourceURLKind='file',
                                       role='diagnostic-only: inline and image documents may rasterize at different subpixel origins'))
            self.assertEqual(release.validate_image_repaint(directory/'receipt.json',row,'fixture',source),1)
            bad=deepcopy(row);bad['imageRepaint']['differentPixels']=0
            with self.assertRaisesRegex(ValueError,'diagnostic inline/image'):
                release.validate_image_repaint(directory/'receipt.json',bad,'fixture',source)
            inline.save(directory/'identity.png');row['imagePixelProof']['identity']['sha256']=image_hash('identity')
            with self.assertRaisesRegex(ValueError,'identity serialization'):
                release.validate_image_repaint(directory/'receipt.json',row,'fixture',source)


class GuardEvidenceTests(unittest.TestCase):
    def fixture(self):
        before = ('<svg viewBox="0 0 100 100"><defs><marker id="m"><path d="M0,0 L1,1"/></marker></defs>'
                  '<path class="relationshipLine" data-id="edge" d="M0,20 L80,20"/>'
                  '<g class="edgeLabel" transform="translate(10,20)"><g class="label" data-id="edge">'
                  '<rect class="background" width="10" height="10"/><text>uses</text></g></g></svg>')
        after = before.replace('class="edgeLabel" transform="translate(10,20)"',
                               'class="edgeLabel" transform="translate(0,-15) translate(10,20)" data-zg-er-label-clearance="above"')
        row = dict(count=1, second=0, stable=True, trips=0, unchanged=False, contentRestored=False,
                   viewportUnchanged=True, moved=[dict(id='edge',text='uses',direction='above',
                       transform='translate(0,-15) translate(10,20)')])
        return before, after, row

    def test_positive_guard_cannot_hide_marker_changes_or_move_other_ink(self):
        before, after, row = self.fixture()
        release.validate_er_guard_output(before, after, row, 'one-caption-blocked', None, 'fixture', expected=1)
        for bad in (after.replace('M0,0 L1,1','M0,0 L2,2'),
                    after.replace('>uses<','>owns<'),
                    after.replace('translate(0,-15)','translate(1,-15)'),
                    after.replace('width="10"','width="9"')):
            with self.subTest(change=bad), self.assertRaises(ValueError):
                release.validate_er_guard_output(before, bad, row, 'one-caption-blocked', None, 'fixture', expected=1)

    def test_vertical_growth_cannot_expand_width_or_exceed_the_paper_budget(self):
        before, after, row = self.fixture()
        after = after.replace('viewBox="0 0 100 100"','viewBox="0 -20 100 120"')
        row['viewportUnchanged'] = False
        request = dict(widthPt=1000,heightPt=90,plannedScale=1)
        release.validate_er_guard_output(before, after, row, 'bounded-height-growth', request, 'fixture', expected=1)
        for bad in (after.replace('0 -20 100 120','0 -20 101 120'), after.replace('0 -20 100 120','0 -21 100 121')):
            with self.subTest(change=bad), self.assertRaises(ValueError):
                release.validate_er_guard_output(before, bad, row, 'bounded-height-growth', request, 'fixture', expected=1)

    def test_negative_guard_requires_actual_byte_for_byte_restoration(self):
        before, after, row = self.fixture()
        row.update(count=0,unchanged=True,contentRestored=True,moved=[])
        release.validate_er_guard_output(before,before,row,'missing-edge-id',None,'fixture',expected=0)
        with self.assertRaises(ValueError):
            release.validate_er_guard_output(before,after,row,'missing-edge-id',None,'fixture',expected=0)

    def test_guard_input_binds_the_declared_mutation_without_hiding_other_changes(self):
        original=('<svg viewBox="0 0 100 100"><defs><marker id="m"><path d="M0,0 L1,1"/></marker></defs>'
                  '<g class="node" id="a"/><g class="node" id="b"/>'
                  '<path class="relationshipLine" data-id="first" d="M0,20 L80,20"/>'
                  '<path class="relationshipLine" data-id="second" d="M0,40 L80,40"/>'
                  '<g class="edgeLabel"><g class="label" data-id="first"><rect class="background"/><text>uses</text></g></g>'
                  '<g class="edgeLabel"><g class="label" data-id="second"><rect class="background"/><text>owns</text></g></g></svg>')
        changed=original.replace('data-id="first" d=', 'data-id="first" transform="scale(1.0005)" d=', 1)
        release.validate_er_guard_input(original,changed,'fractional-scale',None,'fixture')
        for bad in (changed.replace('M0,0 L1,1','M0,0 L2,2'),changed.replace('>uses<','>owns<'),
                    changed.replace('scale(1.0005)','scale(1.001)')):
            with self.subTest(change=bad),self.assertRaises(ValueError):
                release.validate_er_guard_input(original,bad,'fractional-scale',None,'fixture')


class ParallelCaptionTests(unittest.TestCase):
    def fixture(self, moved=True):
        routes=[dict(edgeId=edge,d=f'M0,{y} L80,{y}',matrix=[1,0,0,1,0,0])
                for edge,y in (('upper',10),('lower',30))]
        labels=[dict(edgeId='upper',box=dict(x=25,y=-5 if moved else 8,width=20,height=4),clearance='above' if moved else None),
                dict(edgeId='lower',box=dict(x=45,y=35 if moved else 28,width=20,height=4),clearance='below' if moved else None)]
        association=dict(captions=[
            dict(edgeId='upper',ownerY=10,otherY=30,captionCenterY=-3 if moved else 10,
                 expectedSide='above',actualSide='above' if moved else None,nearestOwn=True,outerSide=moved),
            dict(edgeId='lower',ownerY=30,otherY=10,captionCenterY=37 if moved else 30,
                 expectedSide='below',actualSide='below' if moved else None,nearestOwn=True,outerSide=moved)],
            verticalGap=36 if moved else 16)
        return dict(visibility=dict(routes=routes,labels=labels,parallelAssociation=association))

    def test_parallel_caption_bands_are_bound_to_actual_route_coordinates(self):
        for moved in (True,False):
            release.validate_parallel_association(self.fixture(moved),'fixture',clear=True)
        for mutation in ('false-summary','wrong-side','curved-route','wrong-owner'):
            row=self.fixture();scene=row['visibility']
            if mutation=='false-summary':scene['parallelAssociation']['captions'][1]['ownerY']=10
            elif mutation=='wrong-side':
                scene['labels'][1]['clearance']='above';scene['parallelAssociation']['captions'][1]['actualSide']='above'
            elif mutation=='curved-route':scene['routes'][1]['d']='M0,30 Q40,20 80,30'
            else:scene['labels'][1]['edgeId']='different-relation'
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                release.validate_parallel_association(row,'fixture',clear=True)

    def test_historic_same_band_is_recordable_but_cannot_pass_current_acceptance(self):
        row=self.fixture();scene=row['visibility'];scene['labels'][1]['box']['y']=-5
        scene['labels'][1]['clearance']='above'
        scene['parallelAssociation']['captions'][1].update(
            captionCenterY=-3,actualSide='above',nearestOwn=False,outerSide=False)
        scene['parallelAssociation']['verticalGap']=-4
        release.validate_parallel_association(row,'historic',clear=False)
        with self.assertRaisesRegex(ValueError,'nearer the other route'):
            release.validate_parallel_association(row,'current',clear=True)


if __name__ == '__main__':
    unittest.main()
