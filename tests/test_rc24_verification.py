"""Negative controls for RC24's independent acceptance and history policy."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import verify_rc24 as release


class DiagnosticHistoryTests(unittest.TestCase):
    def result(self, codes=(), *, overflow=False, splits=0, overlap=0):
        profile = dict(smallestTextPt=8, outsideLabels=0, overlappingLabels=overlap,
                       overfullLabels=0, readability=dict(complete=True, signature='unchanged-source',
                                                       wordSplits=splits, stackedLabels=0))
        row = dict(ok=not overflow, fits=not overflow, diagnostics=[dict(code=x) for x in codes], profile=profile)
        if overflow:
            row['overflowInspection'] = dict(ok=True, fits=False,
                diagnostics=[dict(code=x) for x in codes], profile=deepcopy(profile))
        return row

    def manuscript(self, codes=(), *, overflow=False, splits=0, overlap=0):
        return dict(id='fixture', path='fixtures/unchanged.mmd', type='sequenceDiagram',
                    anchors=['complete'], sourceSHA256='a' * 64, expectedDiagnostics={},
                    allowPaperOverflow=['A5'] if overflow else [],
                    expectedWarnings={'A5': [c for c in codes if c != 'paper.overflow']}
                        if any(c != 'paper.overflow' for c in codes) and not overflow else {},
                    papers={'A4': self.result(), 'A5': self.result(codes,overflow=overflow,splits=splits,overlap=overlap)})

    def check(self, current, before, remove, expose=()):
        policy = {('fixture', 'A5'): dict(remove=set(remove), expose=set(expose))}
        return release.validate_catalogue_history([current], [before], 'fixture', policy=policy)

    def test_clean_warning_recovery_requires_measured_before_and_after(self):
        before = self.manuscript(['native-label-readability'], splits=1)
        current = self.manuscript()
        checked = self.check(current,before,['native-label-readability'])
        self.assertEqual(checked,[dict(id='fixture',paper='A5',removed=['native-label-readability'],exposed=[])])
        for mutation in ('retained-split','incomplete','changed-signature','still-diagnosed','no-before-diagnosis'):
            old, now = deepcopy(before),deepcopy(current)
            if mutation == 'retained-split': now['papers']['A5']['profile']['readability']['wordSplits']=1
            elif mutation == 'incomplete': now['papers']['A5']['profile']['readability']['complete']=False
            elif mutation == 'changed-signature': now['papers']['A5']['profile']['readability']['signature']='changed'
            elif mutation == 'still-diagnosed': now['papers']['A5']['diagnostics']=[dict(code='native-label-readability')]
            else: old['papers']['A5']['diagnostics']=[]
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                self.check(now,old,['native-label-readability'])

    def test_height_recovery_cannot_retain_overflow_or_reduce_text(self):
        before=self.manuscript(['paper.overflow'],overflow=True)
        current=self.manuscript()
        self.assertEqual(self.check(current,before,['paper.overflow'])[0]['removed'],['paper.overflow'])
        del before['papers']['A5']['fits']
        self.assertEqual(self.check(current,before,['paper.overflow'])[0]['removed'],['paper.overflow'])
        for mutation in ('not-fit','failed','small-font','new-contact'):
            now=deepcopy(current)
            if mutation=='not-fit': now['papers']['A5']['fits']=False
            elif mutation=='failed': now['papers']['A5']['ok']=False
            elif mutation=='small-font': now['papers']['A5']['profile']['smallestTextPt']=7.9
            else: now['papers']['A5']['profile']['overlappingLabels']=1
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                self.check(now,before,['paper.overflow'])

    def test_existing_overflow_view_warning_can_be_exposed_without_inventing_one(self):
        before=self.manuscript(['paper.overflow','native-label-readability'],overflow=True,splits=4)
        before['papers']['A5']['diagnostics']=[dict(code='paper.overflow')]
        current=self.manuscript(['native-label-readability'],splits=4)
        checked=self.check(current,before,['paper.overflow'],['native-label-readability'])
        self.assertEqual(checked[0]['exposed'],['native-label-readability'])
        for mutation in ('unmeasured','different-content','more-splits','new-warning'):
            old,now=deepcopy(before),deepcopy(current)
            if mutation=='unmeasured': old['papers']['A5']['overflowInspection']['diagnostics']=[dict(code='paper.overflow')]
            elif mutation=='different-content': old['papers']['A5']['overflowInspection']['profile']['readability']['signature']='other'
            elif mutation=='more-splits': now['papers']['A5']['profile']['readability']['wordSplits']=5
            else:
                now['expectedWarnings']['A5']=['native-label-geometry']
                now['papers']['A5']['diagnostics']=[dict(code='native-label-geometry')]
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                self.check(now,old,['paper.overflow'],['native-label-readability'])

    def test_geometry_diagnosis_requires_actual_geometric_recovery(self):
        before=self.manuscript(['native-label-geometry'],overlap=1)
        current=self.manuscript()
        self.check(current,before,['native-label-geometry'])
        current['papers']['A5']['profile']['overlappingLabels']=1
        with self.assertRaises(ValueError):
            self.check(current,before,['native-label-geometry'])

    def test_undeclared_recovery_and_historical_metadata_drift_are_rejected(self):
        before=self.manuscript(['native-label-readability'],splits=1)
        current=self.manuscript()
        with self.assertRaises(ValueError):
            release.validate_catalogue_history([current],[before],'fixture',policy={})
        for field,value in [('sourceSHA256','b'*64),('path','other.mmd'),('anchors',[]),
                            ('expectedDiagnostics',{'A5':['paper.overflow']})]:
            now=deepcopy(current);now[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):
                self.check(now,before,['native-label-readability'])

    def test_missing_or_duplicate_source_is_rejected(self):
        row=self.manuscript()
        for rows in ([],[row,row]):
            with self.subTest(rows=rows),self.assertRaises(ValueError):
                release.validate_catalogue_history(rows,[row],'fixture')


class CurrentGuideLinkTests(unittest.TestCase):
    def root(self,temporary,link):
        root=Path(temporary)
        for name in ('README.md','THIRD-PARTY-NOTICES.md','AGENTS.md'):
            (root/name).write_text('')
        (root/'.docs').mkdir();(root/'evidence/rc24').mkdir(parents=True)
        (root/'.docs/acceptance.md').write_text(link)
        return root

    def test_only_current_output_may_be_pending(self):
        with TemporaryDirectory() as temporary:
            root=self.root(temporary,'[result](../evidence/rc24/verification.json)')
            self.assertEqual(release.check_current_guide_links(root),1)
            self.assertFalse((root/'evidence/rc24/verification.json').exists())
            for link in ('../evidence/rc24/other.json','../evidence/rc23/verification.json','../../escape'):
                (root/'.docs/acceptance.md').write_text('[bad]('+link+')')
                with self.subTest(link=link),self.assertRaises(ValueError):
                    release.check_current_guide_links(root)


class SequenceMeaningTests(unittest.TestCase):
    def svg(self):
        return '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 150 240">
<defs><marker id="arrow"><path d="M0 0 L10 5 L0 10 Z"/></marker></defs>
<line class="actor-line" name="P0" data-id="P0" x1="20" x2="20" y1="0" y2="240"/>
<line class="actor-line" name="P1" data-id="P1" x1="100" x2="100" y1="0" y2="240"/>
<g data-et="participant" data-id="P0"><text class="actor">Client</text></g>
<g data-et="participant" data-id="P1"><text class="actor">Service</text></g>
<rect class="activation0" x="95" y="80" width="10" height="120"/>
<g data-et="control-structure" data-id="frame">
<line class="loopLine" x1="0" x2="120" y1="90" y2="90"/>
<line class="loopLine" x1="0" x2="120" y1="190" y2="190"/>
<line class="loopLine" x1="0" x2="0" y1="90" y2="190"/>
<line class="loopLine" x1="120" x2="120" y1="90" y2="190"/>
<text class="labelText">critical</text><text class="loopText">[RequestReady]</text></g>
<text class="messageText">request</text>
<line data-et="message" data-id="first" data-from="P0" data-to="P1" class="messageLine0" x1="21" x2="92" y1="120" y2="120" marker-end="url(#arrow)"/>
<text class="messageText">result</text>
<line data-et="message" data-id="second" data-from="P1" data-to="P0" class="messageLine1" x1="95" x2="24" y1="160" y2="160" marker-end="url(#arrow)"/>
</svg>'''

    def mutate(self, change):
        root=ET.fromstring(self.svg());change(root)
        return ET.tostring(root,encoding='unicode')

    def compare(self, after):
        release.compare_sequence_semantics(self.svg(),after,'fixture')

    def test_unmodified_meaning_is_measured_from_svg(self):
        result=release.sequence_semantics(self.svg(),'fixture')
        self.assertEqual(result['actorOrder'],['P0','P1'])
        self.assertEqual(result['frameEvents'],{'frame':['first','second']})
        self.assertEqual(result['activationEvents'],{'P1:0':['first','second']})
        self.compare(self.svg())

    def test_lane_reallocation_preserves_endpoints_relative_to_actors(self):
        def change(root):
            for n in root.iter():
                if n.get('name')=='P1': n.set('x1','130');n.set('x2','130')
                if n.get('class')=='activation0': n.set('x','125')
                if n.get('data-id')=='first': n.set('x2','122')
                if n.get('data-id')=='second': n.set('x1','125')
                if n.get('class')=='loopLine':
                    for key in ('x1','x2'):
                        if n.get(key)=='120': n.set(key,'150')
        self.compare(self.mutate(change))

    def test_monotone_height_change_preserves_event_and_frame_order(self):
        def change(root):
            mapping=lambda y:y if y<=50 else 50+(y-50)*.5
            for n in root.iter():
                if n.get('y') is not None and n.get('height') is not None:
                    y=float(n.get('y'));n.set('height',str(mapping(y+float(n.get('height')))-mapping(y)))
                for key in ('y','y1','y2'):
                    if n.get(key) is not None:n.set(key,str(mapping(float(n.get(key)))))
        self.compare(self.mutate(change))

    def test_rigid_translation_and_stretched_vertical_spans_share_one_clock(self):
        def change(root):
            mapping=lambda y:y if y<=50 else 50+(y-50)*.5
            for n in root.iter():
                if n.tag.endswith('line') and n.get('y1')==n.get('y2'):
                    y=float(n.get('y1'));n.set('transform',f'translate(0,{mapping(y)-y})')
                    continue
                if n.get('y') is not None and n.get('height') is not None:
                    y=float(n.get('y'));n.set('height',str(mapping(y+float(n.get('height')))-mapping(y)))
                for key in ('y','y1','y2'):
                    if n.get(key) is not None:n.set(key,str(mapping(float(n.get(key)))))
        self.compare(self.mutate(change))

    def test_unmeasured_rotation_and_nonuniform_geometry_are_rejected(self):
        for transform in ('rotate(90)','scale(2,1)','matrix(1,1,0,1,0,0)'):
            def change(root):
                next(n for n in root.iter() if n.get('data-id')=='first').set('transform',transform)
            with self.subTest(transform=transform),self.assertRaises(ValueError):self.compare(self.mutate(change))

    def test_wrong_physical_endpoint_cannot_keep_a_correct_data_to_label(self):
        def change(root):
            next(n for n in root.iter() if n.get('data-id')=='first').set('x2','22')
        with self.assertRaises(ValueError):self.compare(self.mutate(change))

    def test_swapped_message_time_is_rejected(self):
        def change(root):
            for n in root.iter():
                if n.get('data-id')=='first': n.set('y1','170');n.set('y2','170')
        with self.assertRaises(ValueError):self.compare(self.mutate(change))

    def test_shortened_activation_cannot_drop_its_final_event(self):
        def change(root):
            next(n for n in root.iter() if n.get('class')=='activation0').set('height','65')
        with self.assertRaises(ValueError):self.compare(self.mutate(change))

    def test_frame_participants_and_caption_content_are_preserved(self):
        for mutation in ('caption','frame'):
            def change(root):
                for n in root.iter():
                    if mutation=='caption' and n.get('class')=='loopText':n.text='[Different]'
                    if mutation=='frame' and n.get('class')=='loopLine':
                        for key in ('x1','x2'):
                            if n.get(key)=='120':n.set(key,'80')
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):self.compare(self.mutate(change))

    def test_arrowhead_or_message_label_changes_are_rejected(self):
        for mutation in ('arrow','label'):
            def change(root):
                for n in root.iter():
                    if mutation=='arrow' and n.tag.endswith('path'):n.set('d','M10 0 L0 5 L10 10 Z')
                    if mutation=='label' and n.get('class')=='messageText' and n.text=='request':n.text='delete'
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):self.compare(self.mutate(change))


class SequenceMessageInkTests(unittest.TestCase):
    def observation(self):
        raw=SequenceMeaningTests().svg().replace('<text class="messageText">request</text>',
            '<text class="messageText">re</text><text class="messageText">quest</text>')
        box=lambda x,y,width,height:dict(x=x,y=y,width=width,height=height)
        row=dict(lifelineBoxes=[dict(id='P0',box=box(19,0,2,240)),dict(id='P1',box=box(99,0,2,240))],
                 messageLabelRows=[dict(id='first',**{'from':'P0','to':'P1'},row=0,text='re',box=box(40,100,10,8)),
                                   dict(id='first',**{'from':'P0','to':'P1'},row=1,text='quest',box=box(40,110,20,8)),
                                   dict(id='second',**{'from':'P1','to':'P0'},row=0,text='result',box=box(40,150,25,8))],
                 messageLabelContacts=[])
        return raw,row

    def test_all_multiline_message_rows_are_bound_to_saved_svg(self):
        raw,row=self.observation()
        self.assertEqual(release.validate_message_ink(row,raw,'fixture'),set())
        row['messageLabelRows'].pop(0)
        with self.assertRaises(ValueError):release.validate_message_ink(row,raw,'fixture')

    def test_complete_lifeline_inventory_and_numeric_boxes_are_required(self):
        for mutation in ('missing-actor','nonfinite','negative-size','false-contact'):
            raw,row=self.observation()
            if mutation=='missing-actor':row['lifelineBoxes'].pop()
            elif mutation=='nonfinite':row['messageLabelRows'][0]['box']['x']=float('nan')
            elif mutation=='negative-size':row['messageLabelRows'][0]['box']['height']=-1
            else:row['messageLabelContacts']=[dict(message='first',actor='P1')]
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):release.validate_message_ink(row,raw,'fixture')

    def test_non_endpoint_actor_contact_cannot_be_omitted(self):
        raw,row=self.observation()
        raw=raw.replace('</svg>','<line class="actor-line" name="P2" data-id="P2" x1="45" x2="45" y1="0" y2="240"/></svg>')
        row['lifelineBoxes'].append(dict(id='P2',box=dict(x=44,y=0,width=2,height=240)))
        with self.assertRaises(ValueError):release.validate_message_ink(row,raw,'fixture')
        row['messageLabelContacts']=[dict(message='first',actor='P2'),dict(message='first',actor='P2'),dict(message='second',actor='P2')]
        self.assertEqual(release.validate_message_ink(row,raw,'fixture'),{('first','P2'),('second','P2')})


class HeightPlanTests(unittest.TestCase):
    def plan(self):
        return dict(beforeHeight=100,afterHeight=80,requestedHeight=80,limited=False,minimumGap=5,
                    cuts=[dict(start=20,end=50,removed=20)])

    def check(self,plan,after=80):
        return release.validate_height_plan(plan,[0,0,100,100],[0,0,100,after],'fixture')

    def test_monotone_empty_band_mapping_preserves_outside_lengths(self):
        mapping=self.check(self.plan())
        self.assertEqual([mapping(y) for y in (0,20,35,50,100)],[0,20,25,30,80])
        self.assertEqual(mapping(15)-mapping(5),10)

    def test_inconsistent_removed_height_and_invalid_cuts_are_rejected(self):
        for mutation in ('sum','nan','reverse','negative','collapsed','overlap','outside','font-gap','false-limit'):
            plan=self.plan();cut=plan['cuts'][0]
            if mutation=='sum':cut['removed']=19
            elif mutation=='nan':cut['start']=float('nan')
            elif mutation=='reverse':cut['end']=10
            elif mutation=='negative':cut['removed']=-20
            elif mutation=='collapsed':cut['end']=40
            elif mutation=='overlap':plan['cuts'].append(dict(start=40,end=60,removed=1))
            elif mutation=='outside':cut['end']=110
            elif mutation=='font-gap':plan['minimumGap']=11
            else:plan['limited']=True
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):self.check(plan)

    def test_partial_reduction_keeps_unmet_target_explicit(self):
        plan=self.plan();plan.update(limited=True,requestedHeight=60)
        self.check(plan)
        plan['limited']=False
        with self.assertRaises(ValueError):self.check(plan)


class FinalPaintControlTests(unittest.TestCase):
    def drawing(self):
        return '''<svg xmlns="http://www.w3.org/2000/svg">
<line class="actor-line"/><rect class="activation0"/><line class="messageLine0"/>
<line class="loopLine"/><polygon class="labelBox"/><text class="labelText">critical</text>
<rect data-zg-sequence-caption-background="paper"/><text class="loopText">[Ready]</text>
</svg>'''

    def variant(self,mode,omit_frame=False):
        root=ET.fromstring(self.drawing())
        ink={'actor-line','activation0','messageLine0','loopLine','labelBox','labelText'}
        if omit_frame:ink.remove('loopLine')
        for e in root.iter():
            if (mode=='ink' and e.get('class') in ink) or (mode=='caption' and e.get('class')=='loopText'):
                e.set('style','visibility: hidden !important;')
        return ET.tostring(root,encoding='unicode')

    def test_controls_include_frame_and_tab_without_hiding_background(self):
        for mode in ('identity','ink','caption'):
            release.validate_layout_control_svg(self.drawing(),self.variant(mode),mode,'fixture')
        with self.assertRaises(ValueError):
            release.validate_layout_control_svg(self.drawing(),self.variant('ink',True),'ink','fixture')

    def test_control_cannot_move_a_line_change_text_or_hide_caption_background(self):
        for mutation in ('position','text','background'):
            root=ET.fromstring(self.variant('ink'))
            if mutation=='position':next(e for e in root if e.get('class')=='messageLine0').set('y1','20')
            elif mutation=='text':next(e for e in root if e.get('class')=='loopText').text='[Changed]'
            else:next(e for e in root if e.get('data-zg-sequence-caption-background')).set('style','visibility: hidden !important;')
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                release.validate_layout_control_svg(self.drawing(),ET.tostring(root,encoding='unicode'),'ink','fixture')

    def scene(self):
        box=lambda x,y,w,h:dict(x=x,y=y,width=w,height=h)
        return dict(captions=[dict(index=0,text='[Ready]',box=box(30,30,20,10))],
                    activationBoxes=[box(10,10,10,60)],messageBoxes=[box(0,70,100,2)],
                    frameBoxes=[box(0,0,100,2),box(0,0,10,10),box(0,0,10,10)],
                    backgroundBoxes=[box(29,29,22,12)],captionContacts=[],frameContacts=[],backgroundContacts=[])

    def test_frame_and_background_contacts_are_recomputed_from_actual_inventory(self):
        scene=self.scene();release.validate_layout_contacts(scene,self.drawing(),'fixture')
        for mutation in ('missing-frame','caption-contact','background-contact','fake-summary'):
            row=deepcopy(scene)
            if mutation=='missing-frame':row['frameBoxes'].pop()
            elif mutation=='caption-contact':row['frameBoxes'][0]['y']=35
            elif mutation=='background-contact':row['backgroundBoxes'][0]['x']=10
            else:row['captionContacts']=[dict(caption=0,kind='message',index=0)]
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):release.validate_layout_contacts(row,self.drawing(),'fixture')


class FinalPixelBoundaryTests(unittest.TestCase):
    def test_integer_region_matches_explicit_half_open_pixel_centers(self):
        for x,y,w,h in ((2.3,3.8,4.2,2.1),(2.5,3.5,4,2),(-2.2,-1.5,7,6),(8.4,8.5,4,4)):
            with self.subTest(box=(x,y,w,h)):
                region=release.layout_pixel_region(x,y,w,h,(10,10))
                observed={(i,j) for i in range(region[0],region[2]) for j in range(region[1],region[3])}
                expected={(i,j) for i in range(10) for j in range(10) if x<=i+.5<x+w and y<=j+.5<y+h}
                self.assertEqual(observed,expected)

    def test_neighboring_line_is_excluded_but_inside_boundary_is_kept(self):
        region=release.layout_pixel_region(700,270.830389,5,47.368207,(1200,800))
        self.assertEqual(region,[700,271,705,318])
        self.assertNotIn(270,range(region[1],region[3]))
        self.assertIn(271,range(region[1],region[3]))
        self.assertIn(317,range(region[1],region[3]))
        self.assertNotIn(318,range(region[1],region[3]))

    def test_antialias_fringe_detects_shared_text_and_rule_pixels(self):
        from PIL import Image
        normal=Image.new('RGB',(8,8),'white');ink=normal.copy();caption=normal.copy()
        region=[2,2,6,6];outer=[1,1,7,7]
        normal.putpixel((3,1),(0,0,0));caption.putpixel((3,1),(0,0,0))
        self.assertEqual(release.layout_fringe_overlap(normal,ink,caption,region,outer),0)
        caption.putpixel((3,1),(255,255,255))
        self.assertEqual(release.layout_fringe_overlap(normal,ink,caption,region,outer),1)
        normal.putpixel((3,1),(255,255,255));normal.putpixel((3,2),(0,0,0))
        self.assertEqual(release.layout_fringe_overlap(normal,ink,caption,region,outer),0)


class RenderedCaptionTextTests(unittest.TestCase):
    def check(self,text,expected,mode='nowrap',**fields):
        node=ET.Element('text');node.text=text
        row=dict(text=text,renderedText=expected,renderedCharCount=len(expected),whiteSpace=mode,xmlSpace=None,**fields)
        return release.layout_rendered_text(node,row,'fixture')

    def test_ascii_space_collapse_tracks_dom_character_coordinates(self):
        self.assertEqual(self.check('  is\t \nready]  ','is ready]'),'is ready]')
        self.assertEqual(self.check('A\u00a0\u00a0B\u200b','A\u00a0\u00a0B\u200b'),'A\u00a0\u00a0B\u200b')
        self.assertEqual(self.check('A  B','A  B','pre'),'A  B')

    def test_raw_index_inventory_cannot_replace_rendered_characters(self):
        node=ET.Element('text');node.text=' is ready]'
        correct=dict(text=node.text,renderedText='is ready]',renderedCharCount=9,whiteSpace='nowrap',xmlSpace=None)
        self.assertEqual(release.layout_rendered_text(node,correct,'fixture'),'is ready]')
        for mutation in ('raw-text','wrong-count','wrong-space','unknown-mode','xml-space'):
            row=deepcopy(correct)
            if mutation=='raw-text':row['renderedText']=node.text
            elif mutation=='wrong-count':row['renderedCharCount']=len(node.text)
            elif mutation=='wrong-space':row['renderedText']='is  ready]'
            elif mutation=='unknown-mode':row['whiteSpace']='unmeasured'
            else:row['xmlSpace']='preserve'
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):release.layout_rendered_text(node,row,'fixture')

    def test_unmeasured_text_structure_is_rejected(self):
        for mutation in ('tspan','non-bmp','pre-linebreak'):
            node=ET.Element('text');node.text='Ready'
            row=dict(text='Ready',renderedText='Ready',renderedCharCount=5,whiteSpace='nowrap',xmlSpace=None)
            if mutation=='tspan':ET.SubElement(node,'tspan').text='extra'
            elif mutation=='non-bmp':node.text='😀';row.update(text=node.text,renderedText=node.text,renderedCharCount=2)
            else:node.text='A\nB';row.update(text=node.text,renderedText=node.text,renderedCharCount=3,whiteSpace='pre')
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):release.layout_rendered_text(node,row,'fixture')


if __name__=='__main__':
    unittest.main()
